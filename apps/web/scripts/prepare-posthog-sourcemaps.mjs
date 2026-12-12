import { cp, mkdir, readdir, rm, stat } from "node:fs/promises";
import path from "node:path";

const root = process.cwd();
const dist = path.join(root, "dist");
const symbols = path.join(root, ".posthog-sourcemaps");

async function walk(directory) {
  const entries = await readdir(directory, { withFileTypes: true });
  const files = [];
  for (const entry of entries) {
    const fullPath = path.join(directory, entry.name);
    if (entry.isDirectory()) files.push(...await walk(fullPath));
    else if (entry.isFile()) files.push(fullPath);
  }
  return files;
}

const distStat = await stat(dist).catch(() => null);
if (!distStat?.isDirectory()) {
  throw new Error("Vite dist directory is missing; cannot prepare PostHog symbols.");
}

await rm(symbols, { recursive: true, force: true });
await mkdir(symbols, { recursive: true });

const files = await walk(dist);
const assets = files.filter((file) => /\.(?:m?js|cjs|map)$/i.test(file));
const maps = assets.filter((file) => file.endsWith(".map"));
const bundles = assets.filter((file) => /\.(?:m?js|cjs)$/i.test(file));

if (maps.length === 0 || bundles.length === 0) {
  throw new Error(`Expected JavaScript bundles and source maps; found ${bundles.length} bundles and ${maps.length} maps.`);
}

for (const file of assets) {
  const relative = path.relative(dist, file);
  const destination = path.join(symbols, relative);
  await mkdir(path.dirname(destination), { recursive: true });
  await cp(file, destination);
}

for (const map of maps) {
  await rm(map);
}

console.log(`Prepared ${bundles.length} JavaScript bundles and ${maps.length} source maps in .posthog-sourcemaps; removed maps from deploy output.`);
