export type PeriodKind = string;
export type Metric = "export_value" | "export_volume" | "top_export" | "top_import";
export type Flow = "X" | "M";
export type Mode = "world" | "bilateral";
export type Layout = "choropleth" | "bars";

export type PeriodInfo = {
  kind: string | null;
  id?: string;
  freq: string;
  period: string;
  label: string;
  reporter_count: number;
  available?: boolean;
};

export type TimelineStop = {
  id: string;
  kind: string | null;
  freq: string;
  period: string;
  label: string;
  grain: "month" | "year";
  available: boolean;
  reporter_count: number;
};

export type TimelinePayload = {
  source: string;
  observation_count: number;
  stops: TimelineStop[];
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
  aliases?: {
    prior_month?: PeriodInfo;
    prior_year?: PeriodInfo;
  };
  volume_products: string[];
  notes: string[];
};

export type LoadStatus = "idle" | "running" | "finished" | "failed";

export type LoadPayload = {
  status: LoadStatus;
  refresh: boolean;
  message: string;
  started_at: string | null;
  finished_at: string | null;
  key_present: boolean;
};

export type PageInfo = {
  total: number;
  limit: number;
  offset: number;
};

export type BilateralPayload = {
  source: string;
  period: PeriodInfo;
  reporter: { code: number; name: string; iso3: string | null };
  flow: Flow;
  truncated: boolean;
  partners: { code: number; iso3: string | null; name: string; value: number | null }[];
  total?: number;
  limit?: number;
  offset?: number;
};

export type BalancePartner = {
  code: number;
  iso3: string | null;
  name: string;
  exports: number;
  imports: number;
  balance: number;
};

export type BalancePayload = {
  source: string;
  period: PeriodInfo;
  reporter: { code: number; name: string; iso3: string | null };
  available: boolean;
  truncated: boolean;
  message: string | null;
  partners: BalancePartner[];
  total: number;
  limit: number;
  offset: number;
  notes: string[];
};

export type TopPartnerRow = {
  reporter_code: number;
  reporter_iso3: string | null;
  reporter_name: string;
  partner_code: number;
  partner_iso3: string | null;
  partner_name: string;
  exports: number;
  imports: number;
  total_trade: number;
};

export type TopPartnersPayload = {
  source: string;
  period: PeriodInfo;
  available: boolean;
  message: string | null;
  reporters: TopPartnerRow[];
  total: number;
  limit: number;
  offset: number;
  notes: string[];
};

export type NamedValue = {
  code: number | string;
  iso3?: string | null;
  name: string;
  value: number | null;
};

export type CatalogPayload = {
  source: string;
  observation_count: number;
  countries: { code: number; iso3: string | null; name: string }[];
  products: { code: string; name: string; aggr_level: number }[];
  country_total?: number;
  product_total?: number;
  limit?: number;
  offset?: number;
};

export type CountryDetailPayload = {
  source: string;
  observation_count: number;
  period: PeriodInfo;
  country: { code: number; iso3: string | null; name: string };
  missing: boolean;
  imports: number | null;
  exports: number | null;
  partners_available: boolean;
  top_export_partners: NamedValue[];
  top_import_partners: NamedValue[];
  top_export_products: NamedValue[];
  top_import_products: NamedValue[];
  yoy: {
    available: boolean;
    prior_month: { period: PeriodInfo; imports: number | null; exports: number | null } | null;
    prior_year: { period: PeriodInfo; imports: number | null; exports: number | null } | null;
    note: string;
  };
  notes: string[];
};

export type CoverageLimits = {
  preview_cap: number;
  observation_count: number;
  stored_periods: number;
  stored_chapter_codes: number;
  stored_hs6_codes: number;
  catalog_hs6_codes: number;
  full_hs6_available: boolean;
  notes: string[];
};

export type ProductBreakdownRow = {
  code: string;
  name: string;
  value: number | null;
  reporter_count: number;
};

export type TrendPoint = {
  id: string;
  label: string;
  grain: "month" | "year";
  available: boolean;
  reporter_count?: number;
  value?: number | null;
  missing?: boolean;
  imports?: number | null;
  exports?: number | null;
};

export type ProductDetailPayload = {
  source: string;
  observation_count: number;
  period: PeriodInfo;
  flow: Flow;
  product: { code: string; name: string; aggr_level: number | null };
  missing: boolean;
  top_reporters: NamedValue[];
  partners_available: boolean;
  partner_scope?: string;
  top_partners: NamedValue[];
  yoy: {
    available: boolean;
    prior_month: PeriodInfo | null;
    prior_year: PeriodInfo | null;
    reporters: {
      code: number;
      iso3: string | null;
      name: string;
      prior_month: number | null;
      prior_year: number | null;
    }[];
    total?: number;
    limit?: number;
    offset?: number;
    note: string;
  };
  notes: string[];
  breakdown?: ProductBreakdownRow[];
  limits?: CoverageLimits;
  trend?: { flow: Flow; points: TrendPoint[] };
};

export type ProductsIndexPayload = {
  source: string;
  products: { code: string; name: string; aggr_level: number; row_count: number }[];
  total?: number;
  limit?: number;
  offset?: number;
  limits: CoverageLimits;
};

export type TrendMapPayload = {
  source: string;
  metric: Metric;
  stops: TimelineStop[];
  snapshots: Record<string, MapPayload>;
  limits: CoverageLimits;
};

export type CountryTrendPayload = {
  source: string;
  country: { code: number; iso3: string | null; name: string };
  points: TrendPoint[];
  limits: CoverageLimits;
};

async function readJson<T>(url: string): Promise<T> {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`${url} failed with ${response.status}`);
  }
  return response.json() as Promise<T>;
}

async function readDetail(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: string };
    if (body.detail) return body.detail;
  } catch {
    return `The data load request failed with ${response.status}.`;
  }
  return `The data load request failed with ${response.status}.`;
}

export function fetchLoad() {
  return readJson<LoadPayload>("/api/load");
}

export async function startLoad(refresh = false): Promise<LoadPayload> {
  const response = await fetch("/api/load", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh }),
  });
  if (!response.ok) {
    throw new Error(await readDetail(response));
  }
  return response.json() as Promise<LoadPayload>;
}

export function fetchMeta() {
  return readJson<MetaPayload>("/api/meta");
}

export function fetchTimeline() {
  return readJson<TimelinePayload>("/api/timeline");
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
    limit: "500",
    offset: "0",
  });
  return readJson<BilateralPayload>(`/api/bilateral?${params}`);
}

export function fetchBalance(reporter: number, period: PeriodKind, limit = 50, offset = 0) {
  const params = new URLSearchParams({
    reporter: String(reporter),
    period,
    limit: String(limit),
    offset: String(offset),
  });
  return readJson<BalancePayload>(`/api/balance?${params}`);
}

export function fetchTopPartners(period: PeriodKind, limit = 50, offset = 0) {
  const params = new URLSearchParams({
    period,
    limit: String(limit),
    offset: String(offset),
  });
  return readJson<TopPartnersPayload>(`/api/top-partners?${params}`);
}

export function fetchCatalog() {
  const params = new URLSearchParams({ limit: "500", offset: "0" });
  return readJson<CatalogPayload>(`/api/catalog?${params}`);
}

export function fetchCountry(code: number, period: PeriodKind) {
  const params = new URLSearchParams({ period });
  return readJson<CountryDetailPayload>(`/api/country/${code}?${params}`);
}

export function fetchProduct(
  cmd: string,
  period: PeriodKind,
  flow: Flow,
  limit = 50,
  offset = 0,
) {
  const params = new URLSearchParams({
    period,
    flow,
    limit: String(limit),
    offset: String(offset),
  });
  return readJson<ProductDetailPayload>(`/api/products/${encodeURIComponent(cmd)}?${params}`);
}

export function fetchProducts(limit = 500, offset = 0) {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  });
  return readJson<ProductsIndexPayload>(`/api/products?${params}`);
}

export function fetchTrendMap(metric: Metric) {
  const params = new URLSearchParams({ metric });
  return readJson<TrendMapPayload>(`/api/trends/map?${params}`);
}

export function fetchCountryTrend(code: number) {
  return readJson<CountryTrendPayload>(`/api/trends/country/${code}`);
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
