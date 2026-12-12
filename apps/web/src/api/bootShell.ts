// Free-tier API cold starts take 30-45 s. With no session hint the boot probe
// (/auth/session-state) is only a courtesy check, so the login shell must not
// wait for it: after SHELL_DEADLINE_MS we call onShell() so the login form
// paints (LCP) while the probe keeps running. If the probe later reports an
// authenticated session the caller still proceeds as before.
export const SHELL_DEADLINE_MS = 1200;

export async function probeWithShellDeadline<T>(
  probe: () => Promise<T>,
  onShell: () => void,
  ms: number = SHELL_DEADLINE_MS,
): Promise<T> {
  const timer = setTimeout(onShell, ms);
  try {
    return await probe();
  } finally {
    clearTimeout(timer);
  }
}
