#!/usr/bin/env node
// Bundle budget check. Run after `npm run build`: node scripts/check-bundle-budget.mjs
// Sizes are gzip bytes of the files in dist/. Exit 1 when a budget is exceeded. Free, no dependencies.
import { readdirSync, readFileSync, existsSync } from "node:fs";
import { gzipSync } from "node:zlib";
import { join } from "node:path";

export const BUDGETS_KB = {
  // First load on the login screen: html + css + entry js + the Arabic dictionary.
  initial: 115,
  entryJs: 90,
  css: 12,
  // Any single lazy screen chunk.
  lazyChunk: 25,
};

export function gzipKb(buf) {
  return gzipSync(buf).length / 1024;
}

export function evaluate(files) {
  // files: [{ name, kb }]
  const find = (re) => files.filter((f) => re.test(f.name));
  const entry = find(/^assets\/index-[^/]+\.js$/);
  const css = find(/^assets\/index-[^/]+\.css$/);
  const dictAr = find(/^assets\/_virtual_i18n-ar-[^/]+\.js$/);
  const html = find(/^index\.html$/);
  const sum = (xs) => xs.reduce((a, f) => a + f.kb, 0);
  const problems = [];
  const initial = sum(entry) + sum(css) + sum(dictAr) + sum(html);
  if (initial > BUDGETS_KB.initial) problems.push(`initial load ${initial.toFixed(1)} KB gzip > ${BUDGETS_KB.initial}`);
  if (sum(entry) > BUDGETS_KB.entryJs) problems.push(`entry js ${sum(entry).toFixed(1)} KB gzip > ${BUDGETS_KB.entryJs}`);
  if (sum(css) > BUDGETS_KB.css) problems.push(`css ${sum(css).toFixed(1)} KB gzip > ${BUDGETS_KB.css}`);
  for (const f of files) {
    if (/^assets\/.+\.js$/.test(f.name) && !entry.includes(f) && f.kb > BUDGETS_KB.lazyChunk) {
      problems.push(`${f.name} ${f.kb.toFixed(1)} KB gzip > ${BUDGETS_KB.lazyChunk}`);
    }
  }
  return { initial, entry: sum(entry), css: sum(css), problems };
}

function readDist(dist) {
  const out = [];
  const walk = (dir, prefix) => {
    for (const e of readdirSync(dir, { withFileTypes: true })) {
      if (e.isDirectory()) walk(join(dir, e.name), `${prefix}${e.name}/`);
      else if (/\.(js|css|html)$/.test(e.name)) out.push({ name: `${prefix}${e.name}`, kb: gzipKb(readFileSync(join(dir, e.name))) });
    }
  };
  walk(dist, "");
  return out;
}

if (process.argv[1] && process.argv[1].endsWith("check-bundle-budget.mjs")) {
  const dist = process.argv[2] || "dist";
  if (!existsSync(dist)) {
    console.error(`no ${dist}/ folder: run npm run build first`);
    process.exit(2);
  }
  const r = evaluate(readDist(dist));
  console.log(`initial ${r.initial.toFixed(1)} KB gzip (budget ${BUDGETS_KB.initial}), entry js ${r.entry.toFixed(1)} (${BUDGETS_KB.entryJs}), css ${r.css.toFixed(1)} (${BUDGETS_KB.css})`);
  if (r.problems.length) {
    for (const p of r.problems) console.error("OVER BUDGET:", p);
    process.exit(1);
  }
  console.log("bundle budget ok");
}
