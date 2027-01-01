import { chromium } from "../frontend/node_modules/playwright/index.mjs";
import fs from "node:fs";
import path from "node:path";

const base = process.env.APP_URL || "http://127.0.0.1:8000";
const outDir =
  process.env.ARTIFACT_DIR ||
  "/cursor/stores/bc-4dc2317f-1cc2-46fc-bede-018ce525cb5b/media";
fs.mkdirSync(outDir, { recursive: true });

function fail(message) {
  throw new Error(message);
}

async function findCountryPath(page, name) {
  const aliases = {
    USA: ["USA", "United States of America"],
    Switzerland: ["Switzerland"],
  }[name] || [name];
  const paths = page.locator("svg.world-map path.country");
  const count = await paths.count();
  for (let i = 0; i < count; i += 1) {
    const title = await paths.nth(i).locator("title").textContent();
    if (title && aliases.includes(title)) return paths.nth(i);
  }
  fail(`country path not found: ${name}`);
}

const browser = await chromium.launch({ channel: "chrome", headless: true });
const page = await browser.newPage({ viewport: { width: 1400, height: 900 } });
page.setDefaultTimeout(20000);

await page.goto(base, { waitUntil: "networkidle" });
await page.waitForSelector("svg.world-map path.country");
const source = await page.locator(".source").first().textContent();
if (!source?.includes("Source: UN Comtrade")) fail(`missing source: ${source}`);
await page.screenshot({
  path: path.join(outDir, "home_choropleth_prior_year.png"),
  fullPage: true,
});

await page.getByRole("button", { name: "Bar chart" }).click();
await page.waitForSelector(".bar-chart .bar-row");
const firstBar = await page.locator(".bar-chart .bar-row").first().innerText();
if (!firstBar) fail("bar chart drew no rows");
await page.screenshot({
  path: path.join(outDir, "home_bar_chart_prior_year.png"),
  fullPage: true,
});

await page.getByRole("button", { name: "Choropleth" }).click();
await page.waitForSelector("svg.world-map path.country");

const slider = page.locator('input[aria-label="Time scrubber"]');
await slider.waitFor();
const max = Number(await slider.getAttribute("max"));
await slider.evaluate((element) => {
  const input = element;
  input.value = "0";
  input.dispatchEvent(new Event("input", { bubbles: true }));
  input.dispatchEvent(new Event("change", { bubbles: true }));
});
await page.waitForFunction(() =>
  document.body.innerText.includes("missing from stored preview rows"),
);
const missingText = await page.locator(".panel").innerText();
if (!missingText.includes("No stored preview rows")) {
  fail(`missing period not labeled: ${missingText}`);
}
if (await page.locator(".error").count()) fail("missing period raised an error");
await page.screenshot({
  path: path.join(outDir, "scrubber_missing_period.png"),
  fullPage: true,
});

const yearIndex = await page.evaluate(() => {
  const input = document.querySelector('input[aria-label="Time scrubber"]');
  return input ? Number(input.max) : 0;
});
await slider.fill(String(Math.min(yearIndex, max)));
await page.getByRole("button", { name: "Prior year" }).click();
await page.waitForFunction(() => document.body.innerText.includes("Year 2025"));
await page.waitForSelector("svg.world-map path.country");

const usa = await findCountryPath(page, "USA");
await usa.click({ force: true });
await page.waitForURL(/\/country\/842/);
await page.waitForFunction(() => document.body.innerText.includes("Top export partners"));
await page.waitForFunction(() => document.body.innerText.includes("$2.2T") || document.body.innerText.includes("Year 2025"));
await page.waitForFunction(() => {
  const tables = Array.from(document.querySelectorAll(".detail-card"));
  const trend = tables.find((card) => card.textContent?.includes("Stored trend"));
  return Boolean(trend && trend.querySelector("tbody tr"));
});
const usaText = await page.locator(".detail-page").innerText();
if (!usaText.includes("USA") && !usaText.includes("United States")) {
  fail(`USA country page missing name: ${usaText.slice(0, 200)}`);
}
if (!usaText.includes("Mexico") && !usaText.includes("Canada")) {
  fail(`USA partners missing: ${usaText.slice(0, 400)}`);
}
if (!usaText.includes("Top export products")) fail("USA products missing");
await page.screenshot({
  path: path.join(outDir, "country_usa_prior_year.png"),
  fullPage: true,
});

await page.goto(`${base}/country/757?period=prior_month`, { waitUntil: "networkidle" });
await page.waitForFunction(() => document.body.innerText.includes("Switzerland"));
const swissText = await page.locator(".detail-page").innerText();
if (!swissText.includes("Stored period comparison")) fail("Switzerland YoY heading missing");
if (!swissText.includes("September 2025") || !swissText.includes("Year 2025")) {
  fail(`Switzerland YoY periods missing: ${swissText.slice(0, 400)}`);
}
if (swissText.includes("Year-over-year comparison needs reporter totals")) {
  fail("Switzerland should have both stored periods");
}
await page.screenshot({
  path: path.join(outDir, "country_switzerland_yoy.png"),
  fullPage: true,
});

await page.goto(`${base}/product/27?period=prior_year&flow=X`, { waitUntil: "networkidle" });
await page.waitForFunction(() => document.body.innerText.includes("Top reporters"));
const productText = await page.locator(".detail-page").innerText();
if (!productText.includes("USA") && !productText.includes("United States")) {
  fail(`product 27 missing USA reporter: ${productText.slice(0, 400)}`);
}
if (!productText.includes("Partner rows in this store are TOTAL trade")) {
  fail(`product partners limitation missing: ${productText.slice(0, 400)}`);
}
if (!productText.includes("Switzerland")) fail("product YoY missing Switzerland");
if (!productText.includes("Stored HS breakdown")) fail("product breakdown missing");
if (!productText.includes("270900") && !productText.includes("Petroleum")) {
  fail(`product 27 missing stored HS6 child: ${productText.slice(0, 500)}`);
}
if (!productText.includes("Preview cap: 500")) fail("preview cap limit missing on product page");
await page.screenshot({
  path: path.join(outDir, "product_27_reporters_yoy.png"),
  fullPage: true,
});

await page.goto(`${base}/country/842?period=prior_month`, { waitUntil: "networkidle" });
await page.waitForFunction(() => document.body.innerText.includes("USA") || document.body.innerText.includes("United States"));
const usaMonth = await page.locator(".detail-page").innerText();
if (!usaMonth.includes("September 2025")) {
  fail(`USA prior month should be September 2025: ${usaMonth.slice(0, 300)}`);
}
if (usaMonth.includes("No published reporter totals")) {
  fail(`USA September 2025 should have reporter totals: ${usaMonth.slice(0, 300)}`);
}

console.log(
  JSON.stringify(
    {
      ok: true,
      firstBar,
      missingText,
      usaHasPartners: usaText.includes("Canada") || usaText.includes("Mexico"),
      swissYoy: swissText.includes("Year 2025") && swissText.includes("September 2025"),
      productHasUsa: productText.includes("USA") || productText.includes("United States"),
    },
    null,
    2,
  ),
);

await browser.close();
