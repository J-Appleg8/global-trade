import { geoNaturalEarth1, geoPath } from "d3-geo";
import { useEffect, useMemo, useState } from "react";
import type { CountryRow } from "./api";

type GeoFeature = {
  type: string;
  properties: {
    NAME?: string;
    ISO_A3_EH?: string;
    ADM0_A3?: string;
    ISO_A3?: string;
  };
  geometry: unknown;
};

type GeoCollection = {
  type: string;
  features: GeoFeature[];
};

type Props = {
  countries: CountryRow[];
  fillFor: (country: CountryRow | undefined, iso3: string) => string;
  onHover: (country: CountryRow | null, iso3: string, name: string) => void;
  onSelect: (country: CountryRow | null, iso3: string) => void;
};

function isoOf(feature: GeoFeature) {
  const props = feature.properties || {};
  const candidates = [props.ISO_A3_EH, props.ADM0_A3, props.ISO_A3];
  return candidates.find((value) => value && value !== "-99") || "";
}

export default function WorldMap({ countries, fillFor, onHover, onSelect }: Props) {
  const [geo, setGeo] = useState<GeoCollection | null>(null);
  const byIso = useMemo(() => {
    const map = new Map<string, CountryRow>();
    for (const country of countries) {
      if (!country.iso3) continue;
      const current = map.get(country.iso3);
      if (!current || (current.missing && !country.missing)) {
        map.set(country.iso3, country);
      }
    }
    return map;
  }, [countries]);

  useEffect(() => {
    fetch("/countries.geojson")
      .then((response) => response.json())
      .then(setGeo)
      .catch(() => setGeo(null));
  }, []);

  const width = 960;
  const height = 500;
  const path = useMemo(() => {
    if (!geo) return null;
    const projection = geoNaturalEarth1().fitSize([width, height], geo as never);
    return geoPath(projection);
  }, [geo]);

  if (!geo || !path) {
    return <div className="map-loading">Loading map…</div>;
  }

  return (
    <svg className="world-map" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="World trade map">
      <rect width={width} height={height} className="ocean" />
      {geo.features.map((feature, index) => {
        const iso3 = isoOf(feature);
        const country = iso3 ? byIso.get(iso3) : undefined;
        const name = country?.name || feature.properties.NAME || iso3 || "Unknown";
        return (
          <path
            key={`${iso3}-${index}`}
            d={path(feature as never) || ""}
            fill={fillFor(country, iso3)}
            className="country"
            onMouseEnter={() => onHover(country || null, iso3, name)}
            onMouseLeave={() => onHover(null, "", "")}
            onClick={() => onSelect(country || null, iso3)}
          >
            <title>{name}</title>
          </path>
        );
      })}
    </svg>
  );
}
