import React, { useRef, useState } from "react";
import { apiFetch } from "../api/client";

const reviewId = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

export type LocalDraftReviewCard = { id: string; status: string; reply?: string };

export function localDraftReviewCard(attachments: Array<Record<string, unknown>>): LocalDraftReviewCard | null {
  const card = attachments.find((item) => item?.type === "local_gmail_draft_approval");
  if (!card || typeof card.id !== "string" || !reviewId.test(card.id) || typeof card.status !== "string") return null;
  return { id: card.id, status: card.status, reply: typeof card.reply === "string" ? card.reply : undefined };
}

export function LocalDraftReviewAction({ conversationId, card, ar }: { conversationId: string; card: LocalDraftReviewCard; ar: boolean }) {
  const attempted = useRef(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<string | null>(null);
  const unknown = ar ? "ما تأكدنا من الحفظ. شيّك صندوق الاختبار قبل أي محاولة تانية." : "The save is unverified. Check the test mailbox before trying again.";

  async function approve() {
    if (attempted.current || card.status !== "pending") return;
    attempted.current = true;
    setBusy(true);
    try {
      const response = await apiFetch<{ status: string; reply: string }>(`/conversations/${encodeURIComponent(conversationId)}/local-draft-review/${card.id}`, {
        method: "POST",
        body: JSON.stringify({ confirm: "save_local_unsent_draft" }),
      });
      setResult(response.reply || unknown);
    } catch {
      // Even a network failure may follow a committed attempt. Don't retry here.
      setResult(unknown);
    } finally {
      setBusy(false);
    }
  }

  if (result !== null || card.status !== "pending") return <p role="status">{result ?? card.reply ?? unknown}</p>;
  return <button type="button" className="btn btn-secondary btn-mini" disabled={busy} onClick={() => void approve()}>
    {busy ? (ar ? "عم نحفظ المسودة التجريبية…" : "Saving test draft…") : (ar ? "احفظ مسودة اختبار، بلا إرسال" : "Save test draft, don't send")}
  </button>;
}
