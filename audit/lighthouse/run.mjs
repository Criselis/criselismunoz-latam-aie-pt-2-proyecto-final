// Lighthouse audit for the Nexova frontends (production builds only).
//
//   node run.mjs before        -> audit/before/
//   node run.mjs after         -> audit/after/
//   ONLY=website-home-mobile node run.mjs steps/01-favicon   -> re-measure one page after a fix
//
// Prerequisites (see AUDIT.md): website on WEBSITE_URL and backoffice on
// BACKOFFICE_URL served with `next build && next start`, and the API on API_URL.
// Each page is measured RUNS times; the run with the median Performance score
// is kept, so before/after comparisons are not driven by a single noisy run.

import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import lighthouse from "lighthouse";
import desktopConfig from "lighthouse/core/config/desktop-config.js";
import puppeteer from "puppeteer-core";

const WEBSITE_URL = process.env.WEBSITE_URL ?? "http://localhost:3000";
const BACKOFFICE_URL = process.env.BACKOFFICE_URL ?? "http://localhost:3001";
const API_URL = process.env.API_URL ?? "http://localhost:8000";
const CHROME_PATH = process.env.CHROME_PATH ?? "C:/Program Files/Google/Chrome/Application/chrome.exe";
const RUNS = Number(process.env.RUNS ?? 3);
// Local test account created by this script (only for the throwaway audit database).
const AUDIT_USER = { email: "lighthouse.audit@example.com", password: "audit-pass-123", name: "Auditoría Lighthouse" };

const TARGETS = [
  { id: "website-home-desktop", url: `${WEBSITE_URL}/`, form: "desktop" },
  { id: "website-home-mobile", url: `${WEBSITE_URL}/`, form: "mobile" },
  { id: "website-application-desktop", url: `${WEBSITE_URL}/application`, form: "desktop" },
  { id: "website-application-mobile", url: `${WEBSITE_URL}/application`, form: "mobile" },
  { id: "backoffice-tracker-desktop", url: `${BACKOFFICE_URL}/tracker`, form: "desktop", auth: true },
  { id: "backoffice-tracker-mobile", url: `${BACKOFFICE_URL}/tracker`, form: "mobile", auth: true },
  { id: "backoffice-products-desktop", url: `${BACKOFFICE_URL}/backoffice/inventory/products`, form: "desktop", auth: true },
  // Added after the first A/B run (see AUDIT.md §6): views with deterministic accessibility issues.
  { id: "backoffice-incidents-mobile", url: `${BACKOFFICE_URL}/incidents`, form: "mobile", auth: true },
  { id: "backoffice-register-mobile", url: `${BACKOFFICE_URL}/register`, form: "mobile" },
];

const SAMPLE_CANDIDATES = [
  ["Lucía Fernández", "Account Manager B2B", 6],
  ["Diego Martín", "SDR Tecnología", 2],
  ["Sara Gómez", "Head of Customer Support", 9],
  ["Pablo Ruiz", "Consultor de Selección", 4],
  ["Elena Torres", "Formadora de Liderazgo", 11],
  ["Marco Díaz", "Analista de Datos RR. HH.", 3],
  ["Carmen López", "Customer Success Lead", 7],
  ["Javier Navarro", "Agente de Soporte N2", 1],
];

const outDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", process.argv[2] ?? "before");

async function api(pathname, options = {}) {
  const response = await fetch(`${API_URL}${pathname}`, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers ?? {}) },
  });
  return { status: response.status, body: await response.json().catch(() => null) };
}

/** Creates the audit user and a few candidates so the tracker renders real rows. */
async function prepareBackofficeData() {
  await api("/users", { method: "POST", body: JSON.stringify(AUDIT_USER) }); // 201 or already exists
  const login = await api("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email: AUDIT_USER.email, password: AUDIT_USER.password }),
  });
  if (login.status !== 200) throw new Error(`Login failed (${login.status}): ${JSON.stringify(login.body)}`);
  const token = login.body.access_token;
  const auth = { Authorization: `Bearer ${token}` };

  const records = await api("/records", { headers: auth });
  if (Array.isArray(records.body) && records.body.length === 0) {
    for (const [i, [full_name, position, experience_years]] of SAMPLE_CANDIDATES.entries()) {
      await api("/records", {
        method: "POST",
        headers: auth,
        body: JSON.stringify({
          full_name,
          position,
          experience_years,
          email: `candidato${i + 1}@example.com`,
          phone: `+34 600 000 0${i + 1}${i + 1}`,
        }),
      });
    }
  }
  return token;
}

function summarize(lhr) {
  const audit = (id) => lhr.audits[id]?.numericValue ?? null;
  const score = (id) => Math.round((lhr.categories[id]?.score ?? 0) * 100);
  return {
    performance: score("performance"),
    accessibility: score("accessibility"),
    bestPractices: score("best-practices"),
    seo: score("seo"),
    fcpMs: Math.round(audit("first-contentful-paint")),
    lcpMs: Math.round(audit("largest-contentful-paint")),
    tbtMs: Math.round(audit("total-blocking-time")),
    cls: Number((audit("cumulative-layout-shift") ?? 0).toFixed(3)),
    speedIndexMs: Math.round(audit("speed-index")),
    ttfbMs: Math.round(audit("server-response-time")),
    lcpElement: lhr.audits["largest-contentful-paint-element"]?.details?.items?.[0]?.items?.[0]?.node?.snippet ?? null,
  };
}

async function main() {
  await mkdir(outDir, { recursive: true });
  const token = await prepareBackofficeData();
  const browser = await puppeteer.launch({ executablePath: CHROME_PATH, headless: true, args: ["--no-sandbox"] });
  const port = Number(new URL(browser.wsEndpoint()).port);
  const results = {};
  // ONLY=website-home-mobile,backoffice-tracker-mobile re-measures just those pages after a fix.
  // EXTRA='[{"id":"...","path":"/login","app":"backoffice","form":"mobile","auth":false}]' adds pages.
  const extra = JSON.parse(process.env.EXTRA ?? "[]").map((t) => ({
    ...t,
    url: `${t.app === "website" ? WEBSITE_URL : BACKOFFICE_URL}${t.path}`,
  }));
  const only = process.env.ONLY?.split(",").map((id) => id.trim());
  const targets = only ? TARGETS.filter((t) => only.includes(t.id)) : [...TARGETS.filter(() => !extra.length), ...extra];

  for (const target of targets) {
    const runs = [];
    for (let i = 0; i < RUNS; i++) {
      const page = await browser.newPage();
      if (target.auth) {
        // Put the session token in localStorage (the backoffice AuthGuard reads it), then cold cache.
        await page.goto(`${BACKOFFICE_URL}/login`, { waitUntil: "domcontentloaded" });
        await page.evaluate((t) => localStorage.setItem("nexova_access_token", t), token);
        const cdp = await page.createCDPSession();
        await cdp.send("Network.clearBrowserCache");
      }
      const flags = {
        port,
        output: ["html", "json"],
        logLevel: "error",
        disableStorageReset: Boolean(target.auth), // keep the session token for protected pages
      };
      const config = target.form === "desktop" ? desktopConfig : undefined;
      const result = await lighthouse(target.url, flags, config, page);
      runs.push(result);
      await page.close();
    }
    runs.sort((a, b) => a.lhr.categories.performance.score - b.lhr.categories.performance.score);
    const median = runs[Math.floor(runs.length / 2)];
    const [html, json] = median.report;
    await writeFile(path.join(outDir, `${target.id}.html`), html);
    await writeFile(path.join(outDir, `${target.id}.json`), json);
    results[target.id] = {
      url: target.url,
      form: target.form,
      finalUrl: median.lhr.finalDisplayedUrl,
      performanceRuns: runs.map((r) => Math.round(r.lhr.categories.performance.score * 100)),
      ...summarize(median.lhr),
    };
    console.log(target.id, JSON.stringify(results[target.id]));
  }

  await browser.close();
  // Merge with an existing summary so partial re-runs (ONLY=...) keep the other pages.
  const summaryPath = path.join(outDir, "summary.json");
  const previous = await readFile(summaryPath, "utf8").then(JSON.parse).catch(() => ({}));
  await writeFile(summaryPath, JSON.stringify({ ...previous, ...results }, null, 2) + "\n");
  console.log(`\nSaved reports and summary.json in ${outDir}`);
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
