import { useRef } from "react";
import type { TimelineStop } from "./api";

type Props = {
  stops: TimelineStop[];
  value: string;
  onChange: (id: string) => void;
};

export default function TimeScrubber({ stops, value, onChange }: Props) {
  const lastIndex = useRef(0);
  if (!stops.length) return null;
  const found = stops.findIndex((stop) => stop.id === value);
  const matched = found >= 0;
  if (matched) lastIndex.current = found;
  const index = matched ? found : lastIndex.current;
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
      {matched ? (
        <p className={current.available ? "scrubber-label" : "scrubber-label missing"}>
          {current.label}
          {current.grain === "year" ? " · year" : " · month"}
          {current.available ? "" : " · missing from stored preview rows"}
        </p>
      ) : (
        <p className="scrubber-label missing">Selected period is not on this timeline</p>
      )}
    </div>
  );
}
