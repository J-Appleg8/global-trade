export type PeriodKind = string;
export type Metric = "export_value" | "export_volume" | "top_export" | "top_import";
export type Flow = "X" | "M";
export type Mode = "world" | "bilateral";
export type Layout = "choropleth" | "bars";
export type Amount = number | string | null;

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
  imports: Amount;
  exports: Amount;
  value: Amount;
  display: Amount | string;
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
  partners: { code: number; iso3: string | null; name: string; value: Amount }[];
  total?: number;
  limit?: number;
  offset?: number;
};

export type BalancePartner = {
  code: number;
  iso3: string | null;
  name: string;
  exports: Amount;
  imports: Amount;
  balance: Amount;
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
  exports: Amount;
  imports: Amount;
  total_trade: Amount;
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
  value: Amount;
};

export type CatalogPayload = {
  source: string;
  observation_count: number;
  countries: { code: number; iso3: string | null; name: string }[];
  products: { code: string; name: string; aggr_level: number }[];
  country_total?: number;
  product_total?: number;
  country_limit?: number;
  country_offset?: number;
  product_limit?: number;
  product_offset?: number;
};

export type CountryDetailPayload = {
  source: string;
  observation_count: number;
  period: PeriodInfo;
  country: { code: number; iso3: string | null; name: string };
  missing: boolean;
  imports: Amount;
  exports: Amount;
  partners_available: boolean;
  top_export_partners: NamedValue[];
  top_import_partners: NamedValue[];
  top_export_products: NamedValue[];
  top_import_products: NamedValue[];
  yoy: {
    available: boolean;
    prior_month: { period: PeriodInfo; imports: Amount; exports: Amount } | null;
    prior_year: { period: PeriodInfo; imports: Amount; exports: Amount } | null;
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
  value: Amount;
  reporter_count: number;
};

export type TrendPoint = {
  id: string;
  label: string;
  grain: "month" | "year";
  available: boolean;
  reporter_count?: number;
  value?: Amount;
  missing?: boolean;
  imports?: Amount;
  exports?: Amount;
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
      prior_month: Amount;
      prior_year: Amount;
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

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function requireRecord(value: unknown, label: string): Record<string, unknown> {
  if (!isRecord(value)) {
    throw new Error(`${label} was not an object`);
  }
  return value;
}

function requireArray(value: unknown, label: string): unknown[] {
  if (!Array.isArray(value)) {
    throw new Error(`${label} was not a list`);
  }
  return value;
}

async function readJson(url: string): Promise<unknown> {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`${url} failed with ${response.status}`);
  }
  return response.json();
}

function parseMeta(value: unknown): MetaPayload {
  const body = requireRecord(value, "meta");
  requireArray(body.periods, "meta.periods");
  if (typeof body.observation_count !== "number") {
    throw new Error("meta.observation_count missing");
  }
  return body as MetaPayload;
}

function parseTimeline(value: unknown): TimelinePayload {
  const body = requireRecord(value, "timeline");
  requireArray(body.stops, "timeline.stops");
  return body as TimelinePayload;
}

function parseMap(value: unknown): MapPayload {
  const body = requireRecord(value, "map");
  requireRecord(body.period, "map.period");
  requireArray(body.countries, "map.countries");
  if (typeof body.metric !== "string") {
    throw new Error("map.metric missing");
  }
  return body as MapPayload;
}

function parseTrendMap(value: unknown): TrendMapPayload {
  const body = requireRecord(value, "trends/map");
  requireArray(body.stops, "trends/map.stops");
  requireRecord(body.snapshots, "trends/map.snapshots");
  if (typeof body.metric !== "string") {
    throw new Error("trends/map.metric missing");
  }
  return body as TrendMapPayload;
}

export async function fetchMeta() {
  return parseMeta(await readJson("/api/meta"));
}

export async function fetchTimeline() {
  return parseTimeline(await readJson("/api/timeline"));
}

export async function fetchMap(period: PeriodKind, metric: Metric) {
  const params = new URLSearchParams({ period, metric });
  return parseMap(await readJson(`/api/map?${params}`));
}

export async function fetchBilateral(reporter: number, period: PeriodKind, flow: Flow) {
  const params = new URLSearchParams({
    reporter: String(reporter),
    period,
    flow,
    limit: "500",
    offset: "0",
  });
  const body = requireRecord(await readJson(`/api/bilateral?${params}`), "bilateral");
  requireArray(body.partners, "bilateral.partners");
  return body as BilateralPayload;
}

export async function fetchBalance(reporter: number, period: PeriodKind, limit = 50, offset = 0) {
  const params = new URLSearchParams({
    reporter: String(reporter),
    period,
    limit: String(limit),
    offset: String(offset),
  });
  const body = requireRecord(await readJson(`/api/balance?${params}`), "balance");
  requireArray(body.partners, "balance.partners");
  return body as BalancePayload;
}

export async function fetchTopPartners(period: PeriodKind, limit = 50, offset = 0) {
  const params = new URLSearchParams({
    period,
    limit: String(limit),
    offset: String(offset),
  });
  const body = requireRecord(await readJson(`/api/top-partners?${params}`), "top-partners");
  requireArray(body.reporters, "top-partners.reporters");
  return body as TopPartnersPayload;
}

async function fetchCatalogPage(
  countryLimit: number,
  countryOffset: number,
  productLimit: number,
  productOffset: number,
) {
  const params = new URLSearchParams({
    country_limit: String(countryLimit),
    country_offset: String(countryOffset),
    product_limit: String(productLimit),
    product_offset: String(productOffset),
  });
  const body = requireRecord(await readJson(`/api/catalog?${params}`), "catalog");
  requireArray(body.countries, "catalog.countries");
  requireArray(body.products, "catalog.products");
  return body as CatalogPayload;
}

export async function fetchCatalog() {
  const pageSize = 50;
  const countries: CatalogPayload["countries"] = [];
  const products: CatalogPayload["products"] = [];
  let countryOffset = 0;
  let productOffset = 0;
  let countryTotal = 0;
  let productTotal = 0;
  let observationCount = 0;
  let source = "UN Comtrade";
  do {
    const page = await fetchCatalogPage(pageSize, countryOffset, pageSize, productOffset);
    source = page.source;
    observationCount = page.observation_count;
    countryTotal = page.country_total || 0;
    productTotal = page.product_total || 0;
    countries.push(...page.countries);
    products.push(...page.products);
    countryOffset += page.countries.length;
    productOffset += page.products.length;
    if (page.countries.length === 0 && page.products.length === 0) break;
  } while (countries.length < countryTotal || products.length < productTotal);
  return {
    source,
    observation_count: observationCount,
    countries,
    products,
    country_total: countryTotal,
    product_total: productTotal,
  };
}

export async function fetchCountry(code: number, period: PeriodKind) {
  const params = new URLSearchParams({ period });
  const body = requireRecord(await readJson(`/api/country/${code}?${params}`), "country");
  requireRecord(body.country, "country.country");
  return body as CountryDetailPayload;
}

export async function fetchProduct(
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
  const body = requireRecord(
    await readJson(`/api/products/${encodeURIComponent(cmd)}?${params}`),
    "product",
  );
  requireRecord(body.product, "product.product");
  return body as ProductDetailPayload;
}

export async function fetchProducts() {
  const pageSize = 50;
  const products: ProductsIndexPayload["products"] = [];
  let offset = 0;
  let total = 0;
  let source = "UN Comtrade";
  let limits: ProductsIndexPayload["limits"] | null = null;
  do {
    const params = new URLSearchParams({
      limit: String(pageSize),
      offset: String(offset),
    });
    const body = requireRecord(await readJson(`/api/products?${params}`), "products");
    const page = requireArray(body.products, "products.products") as ProductsIndexPayload["products"];
    source = String(body.source || source);
    total = Number(body.total || 0);
    limits = body.limits as ProductsIndexPayload["limits"];
    products.push(...page);
    offset += page.length;
    if (page.length === 0) break;
  } while (products.length < total);
  if (!limits) {
    throw new Error("products.limits missing");
  }
  return { source, products, total, limits };
}

export async function fetchTrendMap(metric: Metric) {
  const params = new URLSearchParams({ metric });
  return parseTrendMap(await readJson(`/api/trends/map?${params}`));
}

export async function fetchCountryTrend(code: number) {
  const body = requireRecord(await readJson(`/api/trends/country/${code}`), "country trend");
  requireArray(body.points, "country trend.points");
  return body as CountryTrendPayload;
}

export function asNumber(value: Amount | undefined): number | null {
  if (value == null || value === "") return null;
  const number = typeof value === "number" ? value : Number(value);
  return Number.isFinite(number) ? number : null;
}

export function formatUsd(value: Amount | undefined) {
  const number = asNumber(value);
  if (number == null) return "No data";
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(number);
}

export function formatKg(value: Amount | undefined) {
  const number = asNumber(value);
  if (number == null) return "No data";
  return `${new Intl.NumberFormat("en-US", {
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(number)} kg`;
}
