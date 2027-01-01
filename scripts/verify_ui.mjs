import { chromium } from "../frontend/node_modules/playwright/index.mjs";
import fs from "node:fs";
import path from "node:path";

const base = process.env.APP_URL || "http://127.0.0.1:8000";
const outDir = process.env.ARTIFACT_DIR || "/opt/cursor/artifacts";
fs.mkdirSync(outDir, { recursive: true });

function fail(message) {
  throw new Error(message);
}

const TITLE_ALIASES = {
  USA: ["USA", "United States of America"],
  Canada: ["Canada"],
  Switzerland: ["Switzerland"],
};

async function findCountryPath(page, name) {
  const aliases = TITLE_ALIASES[name] || [name];
  const paths = page.locator("svg.world-map path.country");
  const count = await paths.count();
  for (let i = 0; i < count; i += 1) {
    const title = await paths.nth(i).locator("title").textContent();
    if (title && aliases.includes(title)) {
      return paths.nth(i);
    }
  }
  fail(`country path not found: ${name}`);
}

async function hoverCountry(page, name) {
  const path = await findCountryPath(page, name);
  await path.hover({ force: true });
}

async function clickCountry(page, name) {
  const path = await findCountryPath(page, name);
  await path.click({ force: true });
}

const browser = await chromium.launch({
  channel: "chrome",
  headless: true,
});
const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });
page.setDefaultTimeout(20000);

await page.goto(base, { waitUntil: "networkidle" });
await page.waitForSelector("svg.world-map path.country");
const countryCount = await page.locator("svg.world-map path.country").count();
if (countryCount < 100) fail(`map drew only ${countryCount} countries`);

const source = await page.locator(".source").textContent();
if (!source?.includes("Source: UN Comtrade")) fail(`missing source line: ${source}`);

await page.screenshot({ path: path.join(outDir, "map_prior_year_export_amount.png"), fullPage: true });

await hoverCountry(page, "USA");
await page.waitForSelector(".hover-card");
const hoverText = await page.locator(".hover-card").innerText();
if (!hoverText.includes("USA") && !hoverText.includes("United States")) {
  fail(`hover card missing USA: ${hoverText}`);
}
if (!hoverText.includes("Imports:")) fail(`hover card missing imports: ${hoverText}`);
if (!hoverText.includes("Exports:")) fail(`hover card missing exports: ${hoverText}`);
if (hoverText.includes("No published reporter totals")) fail(`USA should have totals: ${hoverText}`);
await page.screenshot({ path: path.join(outDir, "hover_usa_totals.png"), fullPage: true });

const yearMap = await fetch(`${base}/api/map?period=prior_year&metric=export_value`).then((res) => res.json());
const monthMap = await fetch(`${base}/api/map?period=prior_month&metric=export_value`).then((res) => res.json());
if (yearMap.period?.label !== "Year 2025") fail(`expected Year 2025, got ${yearMap.period?.label}`);
if (monthMap.period?.label !== "September 2025") fail(`expected September 2025, got ${monthMap.period?.label}`);

await page.getByRole("button", { name: "Prior month" }).click();
await page.waitForFunction(() => document.body.innerText.includes("September 2025"));
await page.waitForFunction(
  (count) => document.body.innerText.includes(`Reporters with totals: ${count}`),
  monthMap.present_count,
);
await hoverCountry(page, "Switzerland");
const swiss = await page.locator(".hover-card").innerText();
if (!swiss.includes("Switzerland")) fail(`expected Switzerland hover, got ${swiss}`);
if (!swiss.includes("Exports:")) fail(`Switzerland hover missing exports: ${swiss}`);
await hoverCountry(page, "USA");
const usaMonth = await page.locator(".hover-card").innerText();
if (!usaMonth.includes("Imports:") || !usaMonth.includes("Exports:")) {
  fail(`USA September 2025 hover missing totals: ${usaMonth}`);
}
await page.screenshot({ path: path.join(outDir, "period_prior_month_missing.png"), fullPage: true });

await page.getByRole("button", { name: "Prior year" }).click();
await page.waitForFunction(() => document.body.innerText.includes("Year 2025"));
await page.waitForFunction(
  (count) => document.body.innerText.includes(`Reporters with totals: ${count}`),
  yearMap.present_count,
);

await page.locator("select").selectOption("export_volume");
await page.waitForFunction(() => document.body.innerText.includes("stored HS6 bulk-product basket"));
await page.waitForFunction(() => !document.body.innerText.includes("Loading stored slices"));
await hoverCountry(page, "USA");
const volumeHover = await page.locator(".hover-card").innerText();
if (!volumeHover.includes("Basket volume:")) fail(`volume hover missing: ${volumeHover}`);
await page.screenshot({ path: path.join(outDir, "heatmap_export_volume.png"), fullPage: true });

await page.locator("select").selectOption("top_export");
await page.waitForFunction(() => !document.body.innerText.includes("Loading stored slices"));
await hoverCountry(page, "USA");
await page.waitForFunction(() => {
  const text = document.querySelector(".hover-card")?.textContent || "";
  return text.includes("Top export:") && !text.includes("Top export: No data");
});
const topExport = await page.locator(".hover-card").innerText();
if (!topExport.includes("Top export:") || topExport.includes("Top export: No data")) {
  fail(`top export hover missing: ${topExport}`);
}
await page.screenshot({ path: path.join(outDir, "heatmap_top_export.png"), fullPage: true });

await page.locator("select").selectOption("top_import");
await page.waitForFunction(() => !document.body.innerText.includes("Loading stored slices"));
await hoverCountry(page, "USA");
await page.waitForFunction(() => {
  const text = document.querySelector(".hover-card")?.textContent || "";
  return text.includes("Top import:") && text.includes("84") && !text.includes("Top import: No data");
});
const topImport = await page.locator(".hover-card").innerText();
if (!topImport.includes("Top import:") || topImport.includes("Top import: No data")) {
  fail(`top import hover missing: ${topImport}`);
}

await page.getByRole("button", { name: "Country to country" }).click();
await page.waitForFunction(() => document.body.innerText.includes("Click a country to load its partner totals."));
await clickCountry(page, "USA");
await page.waitForFunction(() => document.body.innerText.includes("Selected reporter: USA"));
await hoverCountry(page, "Canada");
const bilateralHover = await page.locator(".hover-card").innerText();
if (!bilateralHover.includes("Exports with USA:")) fail(`bilateral hover missing: ${bilateralHover}`);
if (bilateralHover.includes("No data") && !bilateralHover.includes("$")) {
  fail(`Canada should have a USA export value: ${bilateralHover}`);
}
await page.screenshot({ path: path.join(outDir, "bilateral_usa_canada.png"), fullPage: true });

await page.getByRole("button", { name: "Imports" }).click();
await hoverCountry(page, "Canada");
const importHover = await page.locator(".hover-card").innerText();
if (!importHover.includes("Imports with USA:")) fail(`bilateral import hover missing: ${importHover}`);

console.log(
  JSON.stringify(
    {
      ok: true,
      countryCount,
      hoverText,
      swiss,
      usaMonth,
      volumeHover,
      topExport,
      topImport,
      bilateralHover,
      importHover,
    },
    null,
    2,
  ),
);

await browser.close();
