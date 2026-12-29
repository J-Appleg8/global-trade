import type { TimelineStop } from "./api";

type Props = {
  stops: TimelineStop[];
  value: string;
  onChange: (id: string) => void;
};

export default function TimeScrubber({ stops, value, onChange }: Props) {
  if (!stops.length) return null;
  const index = Math.max(
    0,
    stops.findIndex((stop) => stop.id === value),
  );
  const current = stops[index] || stops[0];

  return (
    <div className="scrubber">
      <label>
        Time
        <input
          type="range"
          min={0}
          max={stops.length - 1}
          value={index}
          aria-label="Time scrubber"
          onInput={(event) => onChange(stops[Number(event.currentTarget.value)].id)}
          onChange={(event) => onChange(stops[Number(event.target.value)].id)}
        />
      </label>
      <p className={current.available ? "scrubber-label" : "scrubber-label missing"}>
        {current.label}
        {current.grain === "year" ? " · year" : " · month"}
        {current.available ? "" : " · missing from stored preview rows"}
      </p>
    </div>
  );
}
