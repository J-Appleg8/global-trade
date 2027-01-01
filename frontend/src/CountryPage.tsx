import { useEffect, useState } from "react";
import {
  fetchCatalog,
  fetchCountry,
  fetchCountryTrend,
  fetchTimeline,
  formatUsd,
  type CatalogPayload,
  type CountryDetailPayload,
  type CountryTrendPayload,
  type NamedValue,
  type PeriodKind,
  type TimelineStop,
} from "./api";
import { navigate, queryParam } from "./nav";
import PageFrame from "./PageFrame";
import TimeScrubber from "./TimeScrubber";

function periodFromQuery(): PeriodKind {
  return queryParam("period") || "prior_year";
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

export default function CountryPage({ code }: { code: number }) {
  const [period, setPeriod] = useState<PeriodKind>(periodFromQuery);
  const [catalog, setCatalog] = useState<CatalogPayload | null>(null);
  const [data, setData] = useState<CountryDetailPayload | null>(null);
  const [stops, setStops] = useState<TimelineStop[]>([]);
  const [trend, setTrend] = useState<CountryTrendPayload | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchCatalog()
      .then(setCatalog)
      .catch((err: Error) => setError(err.message));
    fetchTimeline()
      .then((payload) => setStops(payload.stops))
      .catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    setData(null);
    setError(null);
    fetchCountry(code, period)
      .then((payload) => {
        setData(payload);
        setError(null);
      })
      .catch((err: Error) => {
        setData(null);
        setError(err.message);
      });
  }, [code, period]);

  useEffect(() => {
    fetchCountryTrend(code)
      .then(setTrend)
      .catch((err: Error) => {
        setError((current) => current ?? err.message);
      });
  }, [code]);

  function changePeriod(next: PeriodKind) {
    setPeriod(next);
    navigate(`/country/${code}?period=${next}`);
  }

  return (
    <PageFrame
      title="Country"
      controls={
        <>
      <div className="detail-toolbar">
        <label>
          Country
          <select
            value={code}
            onChange={(event) => navigate(`/country/${event.target.value}?period=${period}`)}
          >
            {(catalog?.countries || []).some((country) => country.code === code) ? null : (
              <option value={code}>{code}</option>
            )}
            {(catalog?.countries || []).map((country) => (
              <option key={country.code} value={country.code}>
                {country.name}
              </option>
            ))}
          </select>
        </label>
        <div className="toggle" role="group" aria-label="Period">
          <button
            className={
              period === "prior_month" || period === data?.yoy.prior_month?.period.id
                ? "active"
                : ""
            }
            onClick={() => changePeriod("prior_month")}
          >
            Prior month
          </button>
          <button
            className={
              period === "prior_year" || period === data?.yoy.prior_year?.period.id
                ? "active"
                : ""
            }
            onClick={() => changePeriod("prior_year")}
          >
            Prior year
          </button>
        </div>
        <TimeScrubber
          stops={stops}
          value={
            stops.find((stop) => stop.id === period || stop.kind === period)?.id || period
          }
          onChange={changePeriod}
        />
      </div>
        </>
      }
    >

      {error ? <p className="error">{error}</p> : null}
      {!data && !error ? (
        <p>Loading stored country rows…</p>
      ) : null}
      {data ? (
        <>
          <header className="detail-header">
            <h1>{data.country.name}</h1>
            <p>{data.period.label}</p>
          </header>

          {data.period.available === false ? (
            <p>No stored preview rows for {data.period.label}.</p>
          ) : null}
          {data.missing ? (
            <p>No published reporter totals for this country in the selected period.</p>
          ) : (
            <section className="totals">
              <div>
                <span>Imports</span>
                <strong>{formatUsd(data.imports)}</strong>
              </div>
              <div>
                <span>Exports</span>
                <strong>{formatUsd(data.exports)}</strong>
              </div>
            </section>
          )}

          <p className="page-links">
            <button
              className="linkish"
              onClick={() => navigate(`/balance?reporter=${code}&period=${period}`)}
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

          <div className="detail-grid">
            <RankTable
              title="Top export partners"
              rows={data.top_export_partners}
              empty="No stored partner export rows for this country and period."
              onOpen={(row) => navigate(`/country/${row.code}?period=${period}`)}
            />
            <RankTable
              title="Top import partners"
              rows={data.top_import_partners}
              empty="No stored partner import rows for this country and period."
              onOpen={(row) => navigate(`/country/${row.code}?period=${period}`)}
            />
            <RankTable
              title="Top export products"
              rows={data.top_export_products}
              empty="No stored HS chapter export rows for this country and period."
              onOpen={(row) => navigate(`/product/${row.code}?period=${period}&flow=X`)}
            />
            <RankTable
              title="Top import products"
              rows={data.top_import_products}
              empty="No stored HS chapter import rows for this country and period."
              onOpen={(row) => navigate(`/product/${row.code}?period=${period}&flow=M`)}
            />
          </div>

          <section className="detail-card yoy-card money-card">
            <h2>Stored trend</h2>
            <table>
              <thead>
                <tr>
                  <th>Period</th>
                  <th>Imports</th>
                  <th>Exports</th>
                </tr>
              </thead>
              <tbody>
                {(trend?.points || [])
                  .filter((point) => !point.missing || point.grain === "year")
                  .map((point) => (
                    <tr key={point.id}>
                      <td>{point.label}</td>
                      <td>{point.missing ? "No stored rows" : formatUsd(point.imports ?? null)}</td>
                      <td>{point.missing ? "No stored rows" : formatUsd(point.exports ?? null)}</td>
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
                    <th>Period</th>
                    <th>Imports</th>
                    <th>Exports</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td>{data.yoy.prior_month?.period.label}</td>
                    <td>{formatUsd(data.yoy.prior_month?.imports ?? null)}</td>
                    <td>{formatUsd(data.yoy.prior_month?.exports ?? null)}</td>
                  </tr>
                  <tr>
                    <td>{data.yoy.prior_year?.period.label}</td>
                    <td>{formatUsd(data.yoy.prior_year?.imports ?? null)}</td>
                    <td>{formatUsd(data.yoy.prior_year?.exports ?? null)}</td>
                  </tr>
                </tbody>
              </table>
            ) : null}
          </section>

          <ul className="notes">
            {data.notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
            <li>Stored observation count: {data.observation_count}.</li>
          </ul>
        </>
      ) : null}
    </PageFrame>
  );
}
