import { useEffect, useState } from "react";
import {
  fetchBalance,
  fetchCatalog,
  fetchTimeline,
  formatUsd,
  type BalancePayload,
  type CatalogPayload,
  type PeriodKind,
  type TimelineStop,
} from "./api";
import { navigate, queryParam } from "./nav";
import PageFrame from "./PageFrame";
import Pager from "./Pager";
import TimeScrubber from "./TimeScrubber";

function periodFromQuery(): PeriodKind {
  return queryParam("period") || "prior_year";
}

function reporterFromQuery(): number {
  const raw = queryParam("reporter");
  const code = raw ? Number(raw) : 842;
  return Number.isFinite(code) ? code : 842;
}

export default function BalancePage() {
  const [period, setPeriod] = useState<PeriodKind>(periodFromQuery);
  const [reporter, setReporter] = useState<number>(reporterFromQuery);
  const [catalog, setCatalog] = useState<CatalogPayload | null>(null);
  const [data, setData] = useState<BalancePayload | null>(null);
  const [stops, setStops] = useState<TimelineStop[]>([]);
  const [offset, setOffset] = useState(0);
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
    fetchBalance(reporter, period, 50, offset)
      .then((payload) => {
        setData(payload);
        setError(null);
      })
      .catch((err: Error) => {
        setData(null);
        setError(err.message);
      });
  }, [reporter, period, offset]);

  function open(nextReporter: number, nextPeriod: PeriodKind) {
    setReporter(nextReporter);
    setPeriod(nextPeriod);
    setOffset(0);
    navigate(`/balance?reporter=${nextReporter}&period=${nextPeriod}`);
  }

  return (
    <PageFrame
      title="Balance"
      controls={
        <>
      <div className="detail-toolbar">
        <label>
          Reporter
          <select
            value={reporter}
            onChange={(event) => open(Number(event.target.value), period)}
          >
            {(catalog?.countries || []).some((country) => country.code === reporter) ? null : (
              <option value={reporter}>{reporter}</option>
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
              period === "prior_month" || (period !== "prior_year" && data?.period.freq === "M")
                ? "active"
                : ""
            }
            onClick={() => open(reporter, "prior_month")}
          >
            Prior month
          </button>
          <button
            className={
              period === "prior_year" || (period !== "prior_month" && data?.period.freq === "A")
                ? "active"
                : ""
            }
            onClick={() => open(reporter, "prior_year")}
          >
            Prior year
          </button>
        </div>
        <TimeScrubber
          stops={stops}
          value={stops.find((stop) => stop.id === period || stop.kind === period)?.id || period}
          onChange={(next) => open(reporter, next)}
        />
        <button className="linkish" onClick={() => navigate(`/country/${reporter}?period=${period}`)}>
          Open country page
        </button>
        <button className="linkish" onClick={() => navigate(`/top-partners?period=${period}`)}>
          Top trading partners
        </button>
      </div>
        </>
      }
    >

      {error ? <p className="error">{error}</p> : null}
      {!data && !error ? (
        <p>Loading stored partner rows…</p>
      ) : null}
      {data ? (
        <>
          <header className="detail-header">
            <h1>Deficit or surplus by partner</h1>
            <p>
              {data.reporter.name} · {data.period.label}
            </p>
          </header>

          {!data.available ? (
            <p className="missing-slice">{data.message}</p>
          ) : (
            <section className="detail-card ranking-card">
              <h2>Partners ranked by exports minus imports</h2>
              {data.truncated ? <p>A partner preview hit the 500-row cap.</p> : null}
              <table>
                <thead>
                  <tr>
                    <th>Rank</th>
                    <th>Partner</th>
                    <th>Exports</th>
                    <th>Imports</th>
                    <th>Balance</th>
                  </tr>
                </thead>
                <tbody>
                  {data.partners.map((row, index) => (
                    <tr key={row.code}>
                      <td>{data.offset + index + 1}</td>
                      <td>
                        <button
                          className="linkish"
                          onClick={() => navigate(`/country/${row.code}?period=${period}`)}
                        >
                          {row.name}
                        </button>
                      </td>
                      <td>{formatUsd(row.exports)}</td>
                      <td>{formatUsd(row.imports)}</td>
                      <td className={(Number(row.balance) || 0) >= 0 ? "surplus" : "deficit"}>
                        {formatUsd(row.balance)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <Pager
                total={data.total}
                limit={data.limit}
                offset={data.offset}
                onChange={setOffset}
              />
            </section>
          )}

          <ul className="notes">
            {data.notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        </>
      ) : null}
    </PageFrame>
  );
}
