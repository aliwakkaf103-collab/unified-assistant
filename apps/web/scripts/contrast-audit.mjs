// WCAG 2.x AA contrast audit for src/styles/tokens.css (day + night).
// Usage: node scripts/contrast-audit.mjs  (exits 1 on any failure)
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

export const PAIRS = [
  // [foreground, background, min ratio]
  ["text", "bg", 4.5], ["text", "surface", 4.5], ["text", "surface-2", 4.5],
  ["text-secondary", "bg", 4.5], ["text-secondary", "surface", 4.5], ["text-secondary", "surface-2", 4.5],
  ["text-muted", "bg", 4.5], ["text-muted", "surface", 4.5], ["text-muted", "surface-2", 4.5],
  ["on-accent", "accent", 4.5], ["on-accent", "accent-hover", 4.5],
  ["accent", "bg", 4.5], ["accent", "surface", 4.5],
  ["link", "bg", 4.5], ["link", "surface", 4.5],
  ["banner-text", "banner-bg", 4.5],
  ["success", "surface", 4.5], ["warning", "surface", 4.5], ["danger", "surface", 4.5],
  ["success", "bg", 4.5], ["warning", "bg", 4.5], ["danger", "bg", 4.5],
  ["focus-ring-color", "bg", 3], ["border-strong", "surface", 1],
];

export function parseThemes(css) {
  const themes = { day: {}, night: {} };
  css = css.replace(/\/\*[\s\S]*?\*\//g, "");
  for (const m of css.matchAll(/([^{}]+)\{([^}]*)\}/g)) {
    const sel = m[1];
    const t = sel.includes('"night"') ? "night" : sel.includes('"day"') || sel.includes(":root") ? "day" : null;
    if (!t) continue;
    for (const d of m[2].matchAll(/--([\w-]+):\s*(#[0-9a-fA-F]{6})\s*;/g)) themes[t][d[1]] = d[2];
  }
  return themes;
}

const lin = (c) => { c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
export function luminance(hex) {
  const n = parseInt(hex.slice(1), 16);
  return 0.2126 * lin((n >> 16) & 255) + 0.7152 * lin((n >> 8) & 255) + 0.0722 * lin(n & 255);
}
export function ratio(a, b) {
  const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}

export function audit(css) {
  const themes = parseThemes(css);
  const rows = [];
  for (const [theme, vars] of Object.entries(themes))
    for (const [fg, bg, min] of PAIRS) {
      if (!vars[fg] || !vars[bg]) continue;
      const r = ratio(vars[fg], vars[bg]);
      rows.push({ theme, fg, bg, min, ratio: Math.round(r * 100) / 100, pass: r >= min });
    }
  return rows;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const rows = audit(readFileSync(new URL("../src/styles/tokens.css", import.meta.url), "utf8"));
  for (const r of rows) console.log(`${r.pass ? "ok  " : "FAIL"} ${r.theme} ${r.fg} on ${r.bg}: ${r.ratio} (min ${r.min})`);
  process.exit(rows.some((r) => !r.pass) ? 1 : 0);
}
