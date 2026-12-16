import type { TranslationKey } from "../i18n/translations";

export const SAFE_TOOLS = ["knowledge_search", "document_reader", "calculator"] as const;

export type FoundryError = { code: string; field: string; message: string; items: string[] };
export type PlanStep = { index: number; tool: string; side_effect: boolean | null; status: string };
export type Plan = {
  ok: boolean;
  executed: boolean;
  steps: PlanStep[];
  errors: FoundryError[];
  egress: { host: string; allowed: boolean };
  budget_max_cost_usd: number | null;
  timeout_s: number | null;
  adapter_ready: boolean;
};

// Server error code -> translation key. Unknown codes fall back to the generic key, never to raw English.
const ERROR_KEYS: Record<string, TranslationKey> = {
  BAD_JSON: "sfErrBAD_JSON",
  NOT_OBJECT: "sfErrNOT_OBJECT",
  MISSING_KEYS: "sfErrMISSING_KEYS",
  PERMISSIONS_TYPE: "sfErrPERMISSIONS_TYPE",
  FORBIDDEN_PERMISSIONS: "sfErrFORBIDDEN_PERMISSIONS",
  TOOLS_TYPE: "sfErrTOOLS_TYPE",
  UNKNOWN_TOOLS: "sfErrUNKNOWN_TOOLS",
  BAD_TIMEOUT: "sfErrBAD_TIMEOUT",
  EXEC_POLICY_TYPE: "sfErrEXEC_POLICY_TYPE",
  HOST_FS: "sfErrHOST_FS",
  DOCKER_SOCKET: "sfErrDOCKER_SOCKET",
  BAD_EGRESS: "sfErrBAD_EGRESS",
  BAD_STEPS: "sfErrBAD_STEPS",
  BUDGET_TYPE: "sfErrBUDGET_TYPE",
  BAD_COST: "sfErrBAD_COST",
};

export function errorText(t: (k: TranslationKey) => string, e: FoundryError): string {
  const key = ERROR_KEYS[e.code] || "sfErrUNKNOWN";
  return t(key).replace("{items}", (e.items || []).join(", ")).replace("{field}", e.field);
}

const STEP_KEYS: Record<string, TranslationKey> = {
  ok: "sfStepOk",
  unknown_tool: "sfStepUnknown",
  not_in_allowed_tools: "sfStepNotAllowed",
  side_effect_blocked: "sfStepSideEffect",
};
export const stepStatusKey = (s: string): TranslationKey => STEP_KEYS[s] || "sfStepUnknown";

export function parseManifest(text: string): Record<string, unknown> | null {
  try {
    const v = JSON.parse(text);
    return v && typeof v === "object" && !Array.isArray(v) ? (v as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

/** SHA-256 hex of the manifest text; falls back to a length-padded marker where WebCrypto is missing (API needs 8+ chars). */
export async function sha256Hex(text: string): Promise<string> {
  try {
    const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
    return Array.from(new Uint8Array(buf)).map((b) => b.toString(16).padStart(2, "0")).join("");
  } catch {
    return `len${text.length}`.padEnd(8, "0");
  }
}
