/** "v3" for a real version, "" when the field is missing, so rows never print "vundefined". */
export function versionLabel(version: unknown): string {
  if (version === null || version === undefined || version === "") return "";
  return `v${String(version)}`;
}
