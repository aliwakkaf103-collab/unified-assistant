export type FromChatDraft = {
  name: string;
  manifest: Record<string, unknown>;
  validation_errors: { code: string; field: string; message: string; items: string[] }[];
  dropped_tools: string[];
  source?: string;
};

let pending: FromChatDraft | null = null;

/** Hand a server-built draft from the chat screen to the foundry panel. Held in memory only; never saved. */
export function setPendingDraft(d: FromChatDraft | null): void {
  pending = d;
}

export function takePendingDraft(): FromChatDraft | null {
  const d = pending;
  pending = null;
  return d;
}
