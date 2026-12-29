export type PeriodKind = "prior_month" | "prior_year";
export type Metric = "export_value" | "export_volume" | "top_export" | "top_import";
export type Flow = "X" | "M";
export type Mode = "world" | "bilateral";

export type PeriodInfo = {
  kind: PeriodKind;
  freq: string;
  period: string;
  label: string;
  reporter_count: number;
};

export type CountryRow = {
  code: number;
  iso2: string | null;
  iso3: string | null;
  name: string;
  missing: boolean;
  imports: number | null;
  exports: number | null;
  value: number | null;
  display: number | string | null;
  product_code: string | null;
  product_name: string | null;
};

export type MapPayload = {
  source: string;
  period: PeriodInfo;
  metric: Metric;
  present_count: number;
  missing_count: number;
  countries: CountryRow[];
};

export type MetaPayload = {
  source: string;
  preview_cap: number;
  observation_count: number;
  truncated_slices: number;
  periods: PeriodInfo[];
  volume_products: string[];
  notes: string[];
};

export type BilateralPayload = {
  source: string;
  period: PeriodInfo;
  reporter: { code: number; name: string; iso3: string | null };
  flow: Flow;
  truncated: boolean;
  partners: { code: number; iso3: string | null; name: string; value: number | null }[];
};

async function readJson<T>(url: string): Promise<T> {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`${url} failed with ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export function fetchMeta() {
  return readJson<MetaPayload>("/api/meta");
}

export function fetchMap(period: PeriodKind, metric: Metric) {
  const params = new URLSearchParams({ period, metric });
  return readJson<MapPayload>(`/api/map?${params}`);
}

export function fetchBilateral(reporter: number, period: PeriodKind, flow: Flow) {
  const params = new URLSearchParams({
    reporter: String(reporter),
    period,
    flow,
  });
  return readJson<BilateralPayload>(`/api/bilateral?${params}`);
}

export function formatUsd(value: number | null | undefined) {
  if (value == null) return "No data";
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(value);
}

export function formatKg(value: number | null | undefined) {
  if (value == null) return "No data";
  return `${new Intl.NumberFormat("en-US", {
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(value)} kg`;
}
