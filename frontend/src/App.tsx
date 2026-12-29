import { useEffect, useMemo, useState } from "react";
import {
  fetchBilateral,
  fetchMap,
  fetchMeta,
  formatKg,
  formatUsd,
  type BilateralPayload,
  type CountryRow,
  type Flow,
  type MapPayload,
  type MetaPayload,
  type Metric,
  type Mode,
  type PeriodKind,
} from "./api";
import WorldMap from "./WorldMap";

const METRICS: { id: Metric; label: string }[] = [
  { id: "export_value", label: "Export amount" },
  { id: "export_volume", label: "Export volume" },
  { id: "top_export", label: "Top export product" },
  { id: "top_import", label: "Top import product" },
];

const CHAPTER_COLORS = [
  "#0f766e",
  "#b45309",
  "#1d4ed8",
  "#be123c",
  "#365314",
  "#7c3aed",
  "#0e7490",
  "#a16207",
  "#334155",
  "#9f1239",
];

function sequentialColor(value: number | null, max: number) {
  if (value == null || max <= 0) return "#c5ced6";
  const t = Math.max(0, Math.min(1, Math.log1p(value) / Math.log1p(max)));
  const r = Math.round(232 - t * 170);
  const g = Math.round(196 - t * 90);
  const b = Math.round(122 - t * 70);
  return `rgb(${r}, ${g}, ${b})`;
}

export default function App() {
  const [meta, setMeta] = useState<MetaPayload | null>(null);
  const [period, setPeriod] = useState<PeriodKind>("prior_year");
  const [mode, setMode] = useState<Mode>("world");
  const [metric, setMetric] = useState<Metric>("export_value");
  const [flow, setFlow] = useState<Flow>("X");
  const [mapData, setMapData] = useState<MapPayload | null>(null);
  const [bilateral, setBilateral] = useState<BilateralPayload | null>(null);
  const [selected, setSelected] = useState<CountryRow | null>(null);
  const [hover, setHover] = useState<{ iso3: string; name: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchMeta()
      .then(setMeta)
      .catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    setLoading(true);
    fetchMap(period, metric)
      .then((payload) => {
        setMapData(payload);
        setError(null);
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, [period, metric]);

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
      if (!selected) return country?.missing ? "#d5dbe1" : "#9fb3c8";
      if (country && selected.iso3 === iso3) return "#1f2933";
      const value = iso3 ? partnerByIso.get(iso3) : undefined;
      if (value == null) return "#d5dbe1";
      return sequentialColor(value, maxValue);
    }
    if (!country || country.missing) return "#d5dbe1";
    if (metric === "top_export" || metric === "top_import") {
      return country.product_code ? chapterColor.get(country.product_code) || "#c5ced6" : "#c5ced6";
    }
    return sequentialColor(country.value, maxValue);
  }

  const hoverCountry =
    hover && mapData
      ? mapData.countries.find((row) => row.iso3 === hover.iso3) || null
      : null;
  const hoverPartnerValue =
    mode === "bilateral" && hover?.iso3 ? partnerByIso.get(hover.iso3) : undefined;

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
              className={period === "prior_month" ? "active" : ""}
              onClick={() => setPeriod("prior_month")}
            >
              Prior month
            </button>
            <button
              className={period === "prior_year" ? "active" : ""}
              onClick={() => setPeriod("prior_year")}
            >
              Prior year
            </button>
          </div>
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
        <WorldMap
          countries={mapData?.countries || []}
          fillFor={fillFor}
          onHover={(country, iso3, name) =>
            setHover(name ? { iso3: country?.iso3 || iso3, name } : null)
          }
          onSelect={(country) => {
            if (mode === "bilateral" && country) setSelected(country);
          }}
        />
        <aside className="panel">
          <p className="period-label">{mapData?.period.label || "Loading period"}</p>
          <p>
            Reporters with totals: {mapData?.period.reporter_count ?? "…"}. Countries drawn as
            missing: {mapData?.missing_count ?? "…"}.
          </p>
          {mode === "bilateral" ? (
            <p>
              {selected
                ? `Selected reporter: ${selected.name}. Click another country to change it.`
                : "Click a country to load its partner totals."}
            </p>
          ) : (
            <p>Hover a country for import and export totals in the selected period.</p>
          )}
          {metric === "export_volume" && mode === "world" ? (
            <p>Volume is net weight of a stored HS6 bulk-product basket.</p>
          ) : null}
          {bilateral?.truncated ? <p>Partner preview hit the 500-row cap.</p> : null}
          {loading ? <p>Loading stored slices…</p> : null}
          {error ? <p className="error">{error}</p> : null}
          <ul className="notes">
            {(meta?.notes || []).map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        </aside>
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
