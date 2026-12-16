// Single USD formatter: Western digits, "$" prefix, non-finite input shown as 0.
export function formatUsd(value: number | string | null | undefined, digits = 2): string {
  const n = Number(value);
  return `$${(Number.isFinite(n) ? n : 0).toFixed(digits)}`;
}
