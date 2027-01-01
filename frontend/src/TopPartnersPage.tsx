import { useEffect, useState } from "react";
import {
  fetchTimeline,
  fetchTopPartners,
  formatUsd,
  type PeriodKind,
  type TimelineStop,
  type TopPartnersPayload,
} from "./api";
import { navigate, queryParam } from "./nav";
import PageFrame from "./PageFrame";
import Pager from "./Pager";
import TimeScrubber from "./TimeScrubber";

function periodFromQuery(): PeriodKind {
  return queryParam("period") || "prior_year";
}

export default function TopPartnersPage() {
  const [period, setPeriod] = useState<PeriodKind>(periodFromQuery);
  const [data, setData] = useState<TopPartnersPayload | null>(null);
  const [stops, setStops] = useState<TimelineStop[]>([]);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchTimeline()
      .then((payload) => setStops(payload.stops))
      .catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    setData(null);
    setError(null);
    fetchTopPartners(period, 50, offset)
      .then((payload) => {
        setData(payload);
        setError(null);
      })
      .catch((err: Error) => {
        setData(null);
        setError(err.message);
      });
  }, [period, offset]);

  function changePeriod(next: PeriodKind) {
    setPeriod(next);
    setOffset(0);
    navigate(`/top-partners?period=${next}`);
  }

  return (
    <PageFrame
      title="Top partners"
      controls={
        <>
      <div className="detail-toolbar">
        <div className="toggle" role="group" aria-label="Period">
          <button
            className={
              period === "prior_month" || (period !== "prior_year" && data?.period.freq === "M")
                ? "active"
                : ""
            }
            onClick={() => changePeriod("prior_month")}
          >
            Prior month
          </button>
          <button
            className={
              period === "prior_year" || (period !== "prior_month" && data?.period.freq === "A")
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
          value={stops.find((stop) => stop.id === period || stop.kind === period)?.id || period}
          onChange={changePeriod}
        />
        <button className="linkish" onClick={() => navigate(`/balance?reporter=842&period=${period}`)}>
          Deficit or surplus by partner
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
            <h1>Top trading partner</h1>
            <p>{data.period.label}</p>
          </header>

          {!data.available ? (
            <p className="missing-slice">{data.message}</p>
          ) : (
            <section className="detail-card ranking-card">
              <h2>Largest total trade partner for each reporter with partner rows</h2>
              <table>
                <thead>
                  <tr>
                    <th>Reporter</th>
                    <th>Top partner</th>
                    <th>Exports</th>
                    <th>Imports</th>
                    <th>Total trade</th>
                  </tr>
                </thead>
                <tbody>
                  {data.reporters.map((row) => (
                    <tr key={row.reporter_code}>
                      <td>
                        <button
                          className="linkish"
                          onClick={() =>
                            navigate(`/country/${row.reporter_code}?period=${period}`)
                          }
                        >
                          {row.reporter_name}
                        </button>
                      </td>
                      <td>
                        <button
                          className="linkish"
                          onClick={() =>
                            navigate(`/country/${row.partner_code}?period=${period}`)
                          }
                        >
                          {row.partner_name}
                        </button>
                      </td>
                      <td>{formatUsd(row.exports)}</td>
                      <td>{formatUsd(row.imports)}</td>
                      <td>{formatUsd(row.total_trade)}</td>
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
