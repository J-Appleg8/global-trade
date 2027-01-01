import { formatKg, formatUsd, type Metric } from "./api";

export type BarRow = {
  key: string;
  label: string;
  value: number | null;
  display?: string | null;
};

type Props = {
  rows: BarRow[];
  metric: Metric | "partner";
  empty: string;
  onSelect?: (key: string) => void;
};

function formatBar(metric: Metric | "partner", row: BarRow) {
  if (metric === "export_volume") return formatKg(row.value);
  if (metric === "top_export" || metric === "top_import") {
    return row.display || "No data";
  }
  return formatUsd(row.value);
}

export default function BarChart({ rows, metric, empty, onSelect }: Props) {
  const visible = rows.filter((row) => row.value != null || row.display).slice(0, 15);
  const max = Math.max(0, ...visible.map((row) => Number(row.value) || 0));

  if (!visible.length) {
    return <div className="bar-chart empty">{empty}</div>;
  }

  return (
    <div className="bar-chart" role="img" aria-label="Trade bar chart">
      {visible.map((row) => {
        const width = max > 0 && row.value != null ? Math.max(4, (Number(row.value) / max) * 100) : 8;
        return (
          <button
            key={row.key}
            className="bar-row"
            onClick={() => onSelect?.(row.key)}
            type="button"
          >
            <span className="bar-label">{row.label}</span>
            <span className="bar-track">
              <span className="bar-fill" style={{ width: `${width}%` }} />
            </span>
            <span className="bar-value">{formatBar(metric, row)}</span>
          </button>
        );
      })}
    </div>
  );
}
