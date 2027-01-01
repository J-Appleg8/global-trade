import { useEffect, useState } from "react";
import {
  fetchProduct,
  fetchProducts,
  fetchTimeline,
  formatUsd,
  type Flow,
  type NamedValue,
  type PeriodKind,
  type ProductDetailPayload,
  type ProductsIndexPayload,
  type TimelineStop,
} from "./api";
import { navigate, queryParam } from "./nav";
import PageFrame from "./PageFrame";
import Pager from "./Pager";
import TimeScrubber from "./TimeScrubber";

function periodFromQuery(): PeriodKind {
  return queryParam("period") || "prior_year";
}

function flowFromQuery(): Flow {
  return queryParam("flow") === "M" ? "M" : "X";
}

function RankTable({
  title,
  rows,
  empty,
  onOpen,
}: {
  title: string;
  rows: NamedValue[];
  empty: string;
  onOpen?: (row: NamedValue) => void;
}) {
  return (
    <section className="detail-card">
      <h2>{title}</h2>
      {rows.length === 0 ? (
        <p>{empty}</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Value</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={String(row.code)}>
                <td>
                  {onOpen ? (
                    <button className="linkish" onClick={() => onOpen(row)}>
                      {row.name}
                    </button>
                  ) : (
                    row.name
                  )}
                </td>
                <td>{formatUsd(row.value)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

export default function ProductPage({ code }: { code: string }) {
  const [period, setPeriod] = useState<PeriodKind>(periodFromQuery);
  const [flow, setFlow] = useState<Flow>(flowFromQuery);
  const [catalog, setCatalog] = useState<ProductsIndexPayload | null>(null);
  const [data, setData] = useState<ProductDetailPayload | null>(null);
  const [stops, setStops] = useState<TimelineStop[]>([]);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchProducts()
      .then(setCatalog)
      .catch((err: Error) => setError(err.message));
    fetchTimeline()
      .then((payload) => setStops(payload.stops))
      .catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    setData(null);
    setError(null);
    fetchProduct(code, period, flow, 50, offset)
      .then((payload) => {
        setData(payload);
        setError(null);
      })
      .catch((err: Error) => {
        setData(null);
        setError(err.message);
      });
  }, [code, period, flow, offset]);

  function go(nextPeriod: PeriodKind, nextFlow: Flow) {
    setPeriod(nextPeriod);
    setFlow(nextFlow);
    setOffset(0);
    navigate(`/product/${code}?period=${nextPeriod}&flow=${nextFlow}`);
  }

  return (
    <PageFrame
      title="Product"
      controls={
        <>
      <div className="detail-toolbar">
        <label>
          HS code
          <select
            value={code}
            onChange={(event) =>
              navigate(`/product/${event.target.value}?period=${period}&flow=${flow}`)
            }
          >
            {(catalog?.products || []).some((product) => product.code === code) ? null : (
              <option value={code}>{code}</option>
            )}
            {(catalog?.products || []).map((product) => (
              <option key={product.code} value={product.code}>
                {product.code} {product.name}
              </option>
            ))}
          </select>
        </label>
        <div className="toggle" role="group" aria-label="Period">
          <button
            className={
              period === "prior_month" || period === data?.yoy.prior_month?.id ? "active" : ""
            }
            onClick={() => go("prior_month", flow)}
          >
            Prior month
          </button>
          <button
            className={
              period === "prior_year" || period === data?.yoy.prior_year?.id ? "active" : ""
            }
            onClick={() => go("prior_year", flow)}
          >
            Prior year
          </button>
        </div>
        <TimeScrubber
          stops={stops}
          value={
            stops.find((stop) => stop.id === period || stop.kind === period)?.id || period
          }
          onChange={(next) => go(next, flow)}
        />
        <div className="toggle" role="group" aria-label="Flow">
          <button className={flow === "X" ? "active" : ""} onClick={() => go(period, "X")}>
            Exports
          </button>
          <button className={flow === "M" ? "active" : ""} onClick={() => go(period, "M")}>
            Imports
          </button>
        </div>
      </div>
        </>
      }
    >

      {error ? <p className="error">{error}</p> : null}
      {!data && !error ? (
        <p>Loading stored product rows…</p>
      ) : null}
      {data ? (
        <>
          <header className="detail-header">
            <h1>
              {data.product.code} {data.product.name}
            </h1>
            <p>
              {data.period.label}. {data.flow === "X" ? "Exports" : "Imports"}.
            </p>
          </header>

          {data.period.available === false ? (
            <p>No stored preview rows for {data.period.label}.</p>
          ) : null}
          {data.missing ? (
            <p>No stored reporter rows for this HS code, flow, and period.</p>
          ) : null}

          <div className="detail-grid">
            <RankTable
              title="Top reporters"
              rows={data.top_reporters}
              empty="No stored reporter rows for this HS code, flow, and period."
              onOpen={(row) => navigate(`/country/${row.code}?period=${period}`)}
            />
            <RankTable
              title={
                data.partner_scope === "TOTAL" && data.product.code !== "TOTAL"
                  ? "Top partners (TOTAL trade)"
                  : "Top partners"
              }
              rows={data.top_partners}
              empty="No stored partner rows for this HS code or for TOTAL trade in this period."
            />
            <RankTable
              title="Stored HS breakdown"
              rows={(data.breakdown || []).map((row) => ({
                code: row.code,
                name: `${row.code} ${row.name}`,
                value: row.value,
              }))}
              empty="No finer stored HS rows under this code. Full HS6 detail is not in the preview store."
              onOpen={(row) => navigate(`/product/${row.code}?period=${period}&flow=${flow}`)}
            />
          </div>

          <section className="detail-card yoy-card money-card">
            <h2>Stored trend</h2>
            <table>
              <thead>
                <tr>
                  <th>Period</th>
                  <th>Reporters</th>
                  <th>Value</th>
                </tr>
              </thead>
              <tbody>
                {(data.trend?.points || [])
                  .filter((point) => point.available || point.grain === "year" || point.id === data.period.id)
                  .map((point) => (
                    <tr key={point.id}>
                      <td>{point.label}</td>
                      <td>{point.available ? point.reporter_count : "Missing"}</td>
                      <td>{point.available ? formatUsd(point.value ?? null) : "No stored rows"}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </section>

          <section className="detail-card yoy-card money-card">
            <h2>Stored period comparison</h2>
            <p>{data.yoy.note}</p>
            {data.yoy.available ? (
              <table>
                <thead>
                  <tr>
                    <th>Reporter</th>
                    <th>{data.yoy.prior_month?.label}</th>
                    <th>{data.yoy.prior_year?.label}</th>
                  </tr>
                </thead>
                <tbody>
                  {data.yoy.reporters.map((row) => (
                    <tr key={row.code}>
                      <td>
                        <button
                          className="linkish"
                          onClick={() => navigate(`/country/${row.code}?period=${period}`)}
                        >
                          {row.name}
                        </button>
                      </td>
                      <td>{formatUsd(row.prior_month)}</td>
                      <td>{formatUsd(row.prior_year)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : null}
            {data.yoy.available ? (
              <Pager
                total={data.yoy.total || data.yoy.reporters.length}
                limit={data.yoy.limit || 50}
                offset={data.yoy.offset || 0}
                onChange={setOffset}
              />
            ) : null}
          </section>

          <ul className="notes">
            {data.notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
            {(data.limits?.notes || []).map((note) => (
              <li key={note}>{note}</li>
            ))}
            <li>
              Stored HS6 codes: {data.limits?.stored_hs6_codes ?? "…"} of{" "}
              {data.limits?.catalog_hs6_codes ?? "…"} catalog HS6 codes. Preview cap:{" "}
              {data.limits?.preview_cap ?? 500} rows per call.
            </li>
            <li>Stored observation count: {data.observation_count}.</li>
          </ul>
        </>
      ) : null}
    </PageFrame>
  );
}
