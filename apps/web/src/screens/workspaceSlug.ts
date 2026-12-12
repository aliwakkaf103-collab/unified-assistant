export function toWorkspaceSlug(value: string): string {
  return value
    .normalize("NFKD")
    .toLowerCase()
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 64);
}

/** Arabic-only names strip to an empty slug. Fall back to "workspace-NNNN" so sign-up does not need a hand-typed slug. No crypto.randomUUID (Chrome 83). */
export function slugWithFallback(slug: string, name: string, rand: () => number = Math.random): string {
  const s = toWorkspaceSlug(slug || name);
  if (s.length >= 2) return s;
  return `workspace-${String(Math.floor(rand() * 9000) + 1000)}`;
}
