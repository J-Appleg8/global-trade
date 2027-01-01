import { useEffect, useMemo, useRef, useState } from "react";
import {
  fetchBilateral,
  fetchMap,
  fetchMeta,
  fetchTimeline,
  fetchTrendMap,
  formatKg,
  formatUsd,
  type BilateralPayload,
  type CountryRow,
  type Flow,
  type Layout,
  type MapPayload,
  type MetaPayload,
  type Metric,
  type Mode,
  type PeriodKind,
  type TimelineStop,
  type TrendMapPayload,
} from "./api";
import BarChart from "./BarChart";
import LoadControl from "./LoadControl";
import { navigate } from "./nav";
import TimeScrubber from "./TimeScrubber";
import WorldMap from "./WorldMap";

const METRICS: { id: Metric; label: string }[] = [
  { id: "export_value", label: "Export amount" },
  { id: "export_volume", label: "Export volume" },
  { id: "top_export", label: "Top export product" },
  { id: "top_import", label: "Top import product" },
];

const CHAPTER_COLORS = [
  "#2dd4bf",
  "#f59e0b",
  "#60a5fa",
  "#fb7185",
  "#a3e635",
  "#c084fc",
  "#22d3ee",
  "#fbbf24",
  "#94a3b8",
  "#f472b6",
];

const MISSING_FILL = "#4b4b4b";
const EMPTY_FILL = "#3a3a3a";
const SELECTED_FILL = "#f5f5f5";

function sequentialColor(value: number | null, max: number) {
  if (value == null || max <= 0) return EMPTY_FILL;
  const t = Math.max(0, Math.min(1, Math.log1p(value) / Math.log1p(max)));
  const r = Math.round(56 + t * 158);
  const g = Math.round(97 + t * 90);
  const b = Math.round(140 - t * 92);
  return `rgb(${r}, ${g}, ${b})`;
}

export default function App() {
  const [meta, setMeta] = useState<MetaPayload | null>(null);
  const [period, setPeriod] = useState<PeriodKind>("prior_year");
  const [stops, setStops] = useState<TimelineStop[]>([]);
  const [mode, setMode] = useState<Mode>("world");
  const [layout, setLayout] = useState<Layout>("choropleth");
  const [metric, setMetric] = useState<Metric>("export_value");
  const [flow, setFlow] = useState<Flow>("X");
  const [mapData, setMapData] = useState<MapPayload | null>(null);
  const [trendMap, setTrendMap] = useState<TrendMapPayload | null>(null);
  const lastGoodMap = useRef<MapPayload | null>(null);
  const [bilateral, setBilateral] = useState<BilateralPayload | null>(null);
  const [selected, setSelected] = useState<CountryRow | null>(null);
  const [hover, setHover] = useState<{ iso3: string; name: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [dataEpoch, setDataEpoch] = useState(0);

  useEffect(() => {
    fetchMeta()
      .then(setMeta)
      .catch((err: Error) => setError(err.message));
    fetchTimeline()
      .then((payload) => setStops(payload.stops))
      .catch((err: Error) => setError(err.message));
  }, [dataEpoch]);

  useEffect(() => {
    setLoading(true);
    setTrendMap(null);
    fetchTrendMap(metric)
      .then(setTrendMap)
      .catch((err: Error) => setError(err.message));
  }, [metric, dataEpoch]);

  useEffect(() => {
    const stop = stops.find((item) => item.id === period || item.kind === period);
    const snapshotId = stop?.id;
    if (trendMap && trendMap.metric === metric && snapshotId && trendMap.snapshots[snapshotId]) {
      lastGoodMap.current = trendMap.snapshots[snapshotId];
      setMapData(trendMap.snapshots[snapshotId]);
      setError(null);
      setLoading(false);
      return;
    }
    const base = lastGoodMap.current;
    if (stop && !stop.available && base) {
      setMapData({
        ...base,
        period: {
          kind: stop.kind,
          id: stop.id,
          freq: stop.freq,
          period: stop.period,
          label: stop.label,
          reporter_count: 0,
          available: false,
        },
        present_count: 0,
        missing_count: base.countries.length,
        countries: base.countries.map((row) => ({
          ...row,
          missing: true,
          imports: null,
          exports: null,
          value: null,
          display: null,
          product_code: null,
          product_name: null,
        })),
      });
      setError(null);
      setLoading(false);
      return;
    }
    setLoading(true);
    fetchMap(period, metric)
      .then((payload) => {
        if (payload.period.available !== false) lastGoodMap.current = payload;
        setMapData(payload);
        setError(null);
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, [period, metric, stops, trendMap, dataEpoch]);

  useEffect(() => {
    if (mode !== "bilateral" || !selected) {
      setBilateral(null);
      return;
    }
    fetchBilateral(selected.code, period, flow)
      .then(setBilateral)
      .catch((err: Error) => setError(err.message));
  }, [mode, selected, period, flow]);

  const partnerByIso = useMemo(() => {
    const map = new Map<string, number | null>();
    for (const partner of bilateral?.partners || []) {
      if (partner.iso3) map.set(partner.iso3, partner.value);
    }
    return map;
  }, [bilateral]);

  const maxValue = useMemo(() => {
    if (mode === "bilateral") {
      return Math.max(0, ...(bilateral?.partners.map((row) => row.value || 0) || [0]));
    }
    if (!mapData || metric === "top_export" || metric === "top_import") return 0;
    return Math.max(0, ...mapData.countries.map((row) => row.value || 0));
  }, [mode, bilateral, mapData, metric]);

  const chapterColor = useMemo(() => {
    const codes = Array.from(
      new Set(
        (mapData?.countries || [])
          .map((row) => row.product_code)
          .filter((code): code is string => Boolean(code)),
      ),
    ).sort();
    const map = new Map<string, string>();
    codes.forEach((code, index) => {
      map.set(code, CHAPTER_COLORS[index % CHAPTER_COLORS.length]);
    });
    return map;
  }, [mapData]);

  function fillFor(country: CountryRow | undefined, iso3: string) {
    if (mode === "bilateral") {
      if (!selected) return country?.missing ? MISSING_FILL : "#6b7280";
      if (country && selected.iso3 === iso3) return SELECTED_FILL;
      const value = iso3 ? partnerByIso.get(iso3) : undefined;
      if (value == null) return MISSING_FILL;
      return sequentialColor(value, maxValue);
    }
    if (!country || country.missing) return MISSING_FILL;
    if (metric === "top_export" || metric === "top_import") {
      return country.product_code ? chapterColor.get(country.product_code) || EMPTY_FILL : EMPTY_FILL;
    }
    return sequentialColor(country.value, maxValue);
  }

  const hoverCountry =
    hover && mapData
      ? mapData.countries.find((row) => row.iso3 === hover.iso3) || null
      : null;
  const hoverPartnerValue =
    mode === "bilateral" && hover?.iso3 ? partnerByIso.get(hover.iso3) : undefined;

  const scrubberValue =
    stops.find((stop) => stop.id === period || stop.kind === period)?.id || period;

  const barRows = useMemo(() => {
    if (mode === "bilateral") {
      if (!selected) {
        const rows = [...(mapData?.countries || [])].filter((row) => !row.missing);
        rows.sort((a, b) => (b.exports || 0) - (a.exports || 0));
        return rows.map((row) => ({
          key: String(row.code),
          label: row.name,
          value: row.exports,
        }));
      }
      return (bilateral?.partners || []).map((row) => ({
        key: String(row.code),
        label: row.name,
        value: row.value,
      }));
    }
    const rows = [...(mapData?.countries || [])].filter((row) => !row.missing);
    if (metric === "top_export" || metric === "top_import") {
      rows.sort((a, b) => (b.value || 0) - (a.value || 0));
      return rows.map((row) => ({
        key: String(row.code),
        label: row.name,
        value: row.value,
        display: row.product_name,
      }));
    }
    rows.sort((a, b) => (b.value || 0) - (a.value || 0));
    return rows.map((row) => ({
      key: String(row.code),
      label: row.name,
      value: row.value,
    }));
  }, [mode, bilateral, mapData, metric]);

  const periodMissing = mapData?.period.available === false;

  return (
    <div className="page">
      <header className="topbar">
        <div>
          <h1>World trade map</h1>
          <p className="source">Source: UN Comtrade</p>
        </div>
        <div className="controls">
          <div className="toggle" role="group" aria-label="Period">
            <button
              className={
                period === "prior_month" || scrubberValue === meta?.aliases?.prior_month?.id
                  ? "active"
                  : ""
              }
              onClick={() => setPeriod("prior_month")}
            >
              Prior month
            </button>
            <button
              className={
                period === "prior_year" || scrubberValue === meta?.aliases?.prior_year?.id
                  ? "active"
                  : ""
              }
              onClick={() => setPeriod("prior_year")}
            >
              Prior year
            </button>
          </div>
          <TimeScrubber stops={stops} value={scrubberValue} onChange={setPeriod} />
          <div className="toggle" role="group" aria-label="Map mode">
            <button className={mode === "world" ? "active" : ""} onClick={() => setMode("world")}>
              World heatmap
            </button>
            <button
              className={mode === "bilateral" ? "active" : ""}
              onClick={() => setMode("bilateral")}
            >
              Country to country
            </button>
          </div>
          <div className="toggle" role="group" aria-label="View layout">
            <button
              className={layout === "choropleth" ? "active" : ""}
              onClick={() => setLayout("choropleth")}
            >
              Choropleth
            </button>
            <button className={layout === "bars" ? "active" : ""} onClick={() => setLayout("bars")}>
              Bar chart
            </button>
          </div>
          {mode === "world" ? (
            <label className="metric">
              Heatmap
              <select value={metric} onChange={(event) => setMetric(event.target.value as Metric)}>
                {METRICS.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.label}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <div className="toggle" role="group" aria-label="Flow">
              <button className={flow === "X" ? "active" : ""} onClick={() => setFlow("X")}>
                Exports
              </button>
              <button className={flow === "M" ? "active" : ""} onClick={() => setFlow("M")}>
                Imports
              </button>
            </div>
          )}
        </div>
      </header>

      <main className="stage">
        {layout === "choropleth" ? (
          <WorldMap
            countries={mapData?.countries || []}
            fillFor={fillFor}
            onHover={(country, iso3, name) =>
              setHover(name ? { iso3: country?.iso3 || iso3, name } : null)
            }
            onSelect={(country) => {
              if (!country) return;
              if (mode === "bilateral") setSelected(country);
              else navigate(`/country/${country.code}?period=${period}`);
            }}
          />
        ) : (
          <BarChart
            rows={barRows}
            metric={mode === "bilateral" ? "partner" : metric}
            empty={
              periodMissing
                ? `No stored preview rows for ${mapData?.period.label || "this period"}.`
                : "No stored values for this view and period."
            }
            onSelect={(key) => {
              const code = Number(key);
              if (mode === "bilateral" && !selected) {
                const reporter = mapData?.countries.find((row) => row.code === code);
                if (reporter) setSelected(reporter);
                return;
              }
              navigate(`/country/${code}?period=${period}`);
            }}
          />
        )}
        <aside className="panel">
          <p className="period-label">{mapData?.period.label || "Loading period"}</p>
          {periodMissing ? (
            <p>No stored preview rows for this period. The map stays empty and does not treat that as an error.</p>
          ) : (
            <p>
              Reporters with totals: {mapData?.present_count ?? "…"}. Countries drawn as
              missing: {mapData?.missing_count ?? "…"}.
            </p>
          )}
          {mode === "bilateral" ? (
            <p>
              {selected
                ? `Selected reporter: ${selected.name}. Click another country to change it.`
                : "Click a country to load its partner totals."}
            </p>
          ) : (
            <p>Hover a country for import and export totals. Click a country to open its detail page.</p>
          )}
          {metric === "export_volume" && mode === "world" ? (
            <p>Volume is net weight of a stored HS6 bulk-product basket.</p>
          ) : null}
          {trendMap ? (
            <p>
              Trend cache holds {Object.keys(trendMap.snapshots).length} stored periods. HS6 coverage:{" "}
              {trendMap.limits.stored_hs6_codes} of {trendMap.limits.catalog_hs6_codes} codes.
            </p>
          ) : null}
          {bilateral?.truncated ? <p>Partner preview hit the 500-row cap.</p> : null}
          {loading ? <p>Loading stored slices…</p> : null}
          {error ? <p className="error">{error}</p> : null}
          <LoadControl onFinished={() => setDataEpoch((value) => value + 1)} />
          <p className="page-links">
            <button
              className="linkish"
              onClick={() =>
                navigate(
                  `/balance?reporter=${selected?.code || 842}&period=${period}`,
                )
              }
            >
              Deficit or surplus by partner
            </button>
            <button
              className="linkish"
              onClick={() => navigate(`/top-partners?period=${period}`)}
            >
              Top trading partners
            </button>
          </p>
          <ul className="notes">
            {(meta?.notes || []).map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        </aside>
        <div className="map-legend">
          <strong>Legend</strong>
          {mode === "world" && (metric === "top_export" || metric === "top_import") ? (
            <ul>
              {Array.from(chapterColor.entries())
                .slice(0, 8)
                .map(([code, color]) => (
                  <li key={code}>
                    <span className="legend-swatch" style={{ background: color }} />
                    HS {code}
                  </li>
                ))}
              <li>
                <span className="legend-swatch" style={{ background: MISSING_FILL }} />
                Missing reporter
              </li>
            </ul>
          ) : (
            <ul>
              <li>
                <span
                  className="legend-swatch"
                  style={{ background: "linear-gradient(90deg, var(--gold-low), var(--gold-high))" }}
                />
                {mode === "bilateral" ? "Lower to higher partner trade" : "Lower to higher value"}
              </li>
              <li>
                <span className="legend-swatch" style={{ background: MISSING_FILL }} />
                Missing reporter
              </li>
            </ul>
          )}
        </div>
        {hover ? (
          <div className="hover-card">
            <strong>{hoverCountry?.name || hover.name}</strong>
            {hoverCountry?.missing || !hoverCountry ? (
              <p>No published reporter totals for this period.</p>
            ) : (
              <>
                <p>Imports: {formatUsd(hoverCountry.imports)}</p>
                <p>Exports: {formatUsd(hoverCountry.exports)}</p>
                {mode === "world" && (metric === "top_export" || metric === "top_import") ? (
                  <p>
                    {metric === "top_export" ? "Top export" : "Top import"}:{" "}
                    {hoverCountry.product_name || "No data"}
                  </p>
                ) : null}
                {mode === "world" && metric === "export_volume" ? (
                  <p>Basket volume: {formatKg(hoverCountry.value)}</p>
                ) : null}
                {mode === "bilateral" && selected ? (
                  <p>
                    {flow === "X" ? "Exports" : "Imports"} with {selected.name}:{" "}
                    {formatUsd(hoverPartnerValue ?? null)}
                  </p>
                ) : null}
              </>
            )}
          </div>
        ) : null}
      </main>
    </div>
  );
}
