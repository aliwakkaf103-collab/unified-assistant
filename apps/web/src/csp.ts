// Content-Security-Policy for the static web app (no Node imports; used by
// vite-csp.ts at build time and by tests). It ships as a <meta> tag generated
// at build time so inline scripts can be allowed by SHA-256 hash: the static
// host can only send fixed header values, and one inline script contains
// hashed file names that change every build. frame-ancestors is not allowed
// in a meta tag, so it is sent as a header from render.yaml.
export interface CspInput {
  /** Origin of the API when the build points at an absolute VITE_API_URL. */
  apiOrigin?: string;
  /** Base64 sha256 digests of every inline <script> in index.html. */
  scriptHashes: string[];
}

export function originOf(url: string | undefined): string | undefined {
  if (!url || !/^https?:\/\//i.test(url)) return undefined;
  try {
    return new URL(url).origin;
  } catch {
    return undefined;
  }
}

export function buildCsp({ apiOrigin, scriptHashes }: CspInput): string {
  const hashes = scriptHashes.map((h) => `'sha256-${h}'`);
  const connect = ["'self'", ...(apiOrigin ? [apiOrigin] : []), "https://*.i.posthog.com"];
  const directives: Record<string, string[]> = {
    "default-src": ["'self'"],
    "script-src": ["'self'", ...hashes, "https://*.i.posthog.com"],
    "connect-src": connect,
    // React style={{...}} attributes need inline styles; scripts stay strict.
    "style-src": ["'self'", "'unsafe-inline'", "https://fonts.googleapis.com"],
    "font-src": ["'self'", "https://fonts.gstatic.com"],
    "img-src": ["'self'", "data:", "blob:"],
    "media-src": ["'self'", "blob:", "data:"],
    "worker-src": ["'self'", "blob:"],
    "manifest-src": ["'self'"],
    "object-src": ["'none'"],
    "base-uri": ["'self'"],
    "form-action": ["'self'"],
  };
  return Object.entries(directives).map(([k, v]) => `${k} ${v.join(" ")}`).join("; ");
}

/**
 * Policy for the Content-Security-Policy-Report-Only header in render.yaml.
 * Render static headers are fixed values, so they cannot carry the per-build
 * sha256 hashes the enforced <meta> uses for the two inline bootstrap
 * scripts; 'unsafe-inline' stands in for them here. The header never blocks:
 * it watches for drift (a new third-party call, an unexpected inline handler)
 * while the <meta> keeps enforcing the strict policy.
 */
export function buildReportOnlyCsp({ apiOrigin }: { apiOrigin?: string }): string {
  const connect = ["'self'", ...(apiOrigin ? [apiOrigin] : []), "https://*.i.posthog.com"];
  const directives: Record<string, string[]> = {
    "default-src": ["'self'"],
    "script-src": ["'self'", "'unsafe-inline'", "https://*.i.posthog.com"],
    "connect-src": connect,
    "style-src": ["'self'", "'unsafe-inline'", "https://fonts.googleapis.com"],
    "font-src": ["'self'", "https://fonts.gstatic.com"],
    "img-src": ["'self'", "data:", "blob:"],
    "media-src": ["'self'", "blob:", "data:"],
    "worker-src": ["'self'", "blob:"],
    "manifest-src": ["'self'"],
    "object-src": ["'none'"],
    "base-uri": ["'self'"],
    "form-action": ["'self'"],
  };
  return Object.entries(directives).map(([k, v]) => `${k} ${v.join(" ")}`).join("; ");
}

/** Contents of every attribute-less inline <script> block, exactly as the browser will hash them. */
export function inlineScripts(html: string): string[] {
  return [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]);
}
