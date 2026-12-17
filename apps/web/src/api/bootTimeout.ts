// The boot /me check gets a generous cap so a hung free-tier cold start ends
// in the BootRetry screen instead of "Verifying session..." forever. Only the
// boot and fresh-identity revalidation use it; ordinary data loads are unchanged.
export const BOOT_ME_TIMEOUT_MS = 30000;

export function bootTimeoutSignal(ms: number = BOOT_ME_TIMEOUT_MS): { signal: AbortSignal; clear: () => void } {
  const controller = new AbortController();
  const id = setTimeout(() => controller.abort(), ms);
  return { signal: controller.signal, clear: () => clearTimeout(id) };
}

export function isAbortError(err: unknown): boolean {
  return (err as { name?: string } | null)?.name === "AbortError";
}
