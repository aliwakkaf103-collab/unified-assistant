import type React from "react";

const inflight = new Set<string>();

/**
 * Wrap a form submit handler so a second submit while the first is still
 * running is ignored, and the form is marked data-busy (CSS dims its submit buttons).
 * Keys must be unique per form.
 */
export function guardedSubmit(key: string, fn: (e: React.FormEvent<HTMLFormElement>) => unknown) {
  return async (e: React.FormEvent<HTMLFormElement>): Promise<void> => {
    if (inflight.has(key)) {
      e.preventDefault();
      return;
    }
    inflight.add(key);
    const form = e.currentTarget;
    form.setAttribute("data-busy", "true");
    try {
      await fn(e);
    } finally {
      inflight.delete(key);
      form.removeAttribute("data-busy");
    }
  };
}

/** Parse a user-typed money amount. Returns null unless a plain decimal, >= 0 and <= max.
 *  Number() alone also accepts hex ("0x10"), exponents ("1e3") and binary/octal literals. */
export function parseBoundedAmount(raw: string, max: number): number | null {
  const text = raw.trim();
  if (!/^\d+(\.\d+)?$/.test(text)) return null;
  const v = Number(text);
  if (!Number.isFinite(v) || v < 0 || v > max) return null;
  return v;
}
