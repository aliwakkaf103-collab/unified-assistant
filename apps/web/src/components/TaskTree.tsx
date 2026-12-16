import { formatUsd } from "../formatUsd";
import React, { useEffect, useState } from "react";
import { apiFetch, friendlyError } from "../api/client";
import { useI18n } from "../i18n/I18nContext";
import { whenVisible } from "./polling";
import type { TranslationKey } from "../i18n/translations";

// Ops 8/9 view: children of a plan with cap and budget rollup. Strings are local (AR/EN) to keep
// translations.ts untouched; the Arabic is plain MSA and needs the owner's wording review.
const STR = {
  en: { title: "Child tasks", none: "No child tasks", slots: "Slots left", budget: "Budget", allocated: "Allocated", spent: "Spent", loading: "Loading…", review: "Review", reviewing: "Reviewing…", score: "Score", pass: "Pass", fail: "Fail", retried: "Retry queued", failedFinal: "Review failed", heuristic: "Heuristic", cancelPlan: "Cancel plan", approve: "Approve plan", reject: "Reject plan", awaiting: "Awaiting approval before it can run", failed: "Action failed" },
  ar: { title: "المهام الفرعية", none: "لا توجد مهام فرعية", slots: "الخانات المتبقية", budget: "الميزانية", allocated: "المخصص", spent: "المصروف", loading: "جارٍ التحميل…", review: "مراجعة", reviewing: "جارٍ المراجعة…", score: "الدرجة", pass: "ناجح", fail: "راسب", retried: "تمت جدولة إعادة المحاولة", failedFinal: "فشلت المراجعة", heuristic: "تقدير آلي", cancelPlan: "إلغاء الخطة", approve: "الموافقة على الخطة", reject: "رفض الخطة", awaiting: "بانتظار الموافقة قبل التشغيل", failed: "فشل الإجراء" },
} as const;

const STATUS_KEYS: Record<string, TranslationKey> = {
  queued: "statusQueued", pending: "statusPending", running: "statusRunning", completed: "statusCompleted",
  failed: "statusFailed", cancelled: "statusCancelled", expired: "statusExpired",
};

const TERMINAL = ["completed", "failed", "cancelled", "expired"];

export type TreeData = {
  parent?: { id: string; status: string };
  children: { id: string; title: string; status: string; budget_max_usd: number; cost_usd: number }[];
  rollup: { child_count: number; child_cap: number; slots_left: number; budget_usd: number; allocated_usd: number; spent_usd: number };
};

export type ReviewData = { score: number; verdict: "pass" | "fail"; heuristic: boolean; final_state: "passed" | "retry_queued" | "review_failed" };

const REVIEWABLE = ["completed", "failed"];

export function ReviewBadge({ review, lang }: { review: ReviewData; lang: "ar" | "en" }) {
  const s = STR[lang];
  const state = review.final_state === "retry_queued" ? s.retried : review.final_state === "review_failed" ? s.failedFinal : review.verdict === "pass" ? s.pass : s.fail;
  return (
    <span className={`review-badge review-${review.verdict}`} aria-label={`${s.score}: ${review.score}, ${state}`}>
      {review.score} · {state}{review.heuristic ? ` · ${s.heuristic}` : ""}
    </span>
  );
}

type Act = "cancel-plan" | "approve-plan" | "reject-plan";

export function TaskTreeView({ data, lang, reviews = {}, reviewBusy = null, onReview, onAction, busy, statusLabel }: {
  data: TreeData; statusLabel?: (status: string) => string; lang: "ar" | "en"; reviews?: Record<string, ReviewData>; reviewBusy?: string | null; onReview?: (id: string) => void;
  onAction?: (a: Act) => void; busy?: boolean;
}) {
  const s = STR[lang];
  const r = data.rollup;
  const usd = (n: number) => formatUsd(n);
  return (
    <section aria-label={s.title} className="task-tree">
      <strong>{s.title}</strong>
      {data.children.length === 0 ? (
        <p className="muted-text">{s.none}</p>
      ) : (
        <>
          <p className="muted-text">
            {r.child_count}/{r.child_cap} · {s.slots}: {r.slots_left} · {s.budget}: {usd(r.budget_usd)} · {s.allocated}: {usd(r.allocated_usd)} · {s.spent}: {usd(r.spent_usd)}
          </p>
          <ul>
            {data.children.map((c) => (
              <li key={c.id} dir="auto">
                {c.title} · {statusLabel ? statusLabel(c.status) : c.status} · {usd(c.budget_max_usd)}
                <div className="review-row">
                  {reviews[c.id] ? <ReviewBadge review={reviews[c.id]} lang={lang} /> : null}
                  {onReview && REVIEWABLE.includes(c.status) && reviews[c.id]?.final_state !== "review_failed" ? (
                  <button type="button" className="btn btn-secondary btn-mini review-btn" disabled={reviewBusy === c.id} onClick={() => onReview(c.id)}>
                    {reviewBusy === c.id ? s.reviewing : s.review}
                  </button>
                ) : null}
                </div>
              </li>
            ))}
          </ul>
          {data.parent?.status === "pending_approval" && <p role="status" className="muted-text">{s.awaiting}</p>}
          {onAction && data.parent?.status === "pending_approval" && (
            <>
              <button type="button" className="btn btn-primary btn-mini" disabled={busy} onClick={() => onAction("approve-plan")}>{s.approve}</button>{" "}
              <button type="button" className="btn btn-secondary btn-mini" disabled={busy} onClick={() => onAction("reject-plan")}>{s.reject}</button>{" "}
            </>
          )}
          {onAction && data.children.some((c) => !TERMINAL.includes(c.status)) && (
            <button type="button" className="btn btn-secondary btn-mini" disabled={busy} onClick={() => onAction("cancel-plan")}>{s.cancelPlan}</button>
          )}
        </>
      )}
    </section>
  );
}

export function TaskTree({ taskId }: { taskId: string }) {
  const { lang, t } = useI18n();
  const [data, setData] = useState<TreeData | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [reviews, setReviews] = useState<Record<string, ReviewData>>({});
  const [reviewBusy, setReviewBusy] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [rev, setRev] = useState(0);
  const onReview = (id: string) => {
    setReviewBusy(id);
    apiFetch<ReviewData>(`/tasks/${id}/review`, { method: "POST" })
      .then((r) => { setReviews((m) => ({ ...m, [id]: r })); setRev((n) => n + 1); })
      .catch((e) => setErr(friendlyError(e)))
      .finally(() => setReviewBusy(null));
  };
  useEffect(() => {
    let live = true;
    apiFetch<TreeData>(`/tasks/${taskId}/tree`).then((d) => live && setData(d)).catch((e) => live && setErr(friendlyError(e)));
    return () => { live = false; };
  }, [taskId, rev]);
  // Children change state while the plan runs: refresh the tree every 4s until all are terminal.
  const hasLive = !!data && data.children.some((c) => !TERMINAL.includes(c.status));
  useEffect(() => {
    if (!hasLive) return;
    const timer = setInterval(whenVisible(() => setRev((n) => n + 1)), 4000);
    return () => clearInterval(timer);
  }, [hasLive]);
  const act = (a: Act) => {
    setBusy(true);
    setErr(null);
    apiFetch(
      a === "cancel-plan" ? `/tasks/${taskId}/cancel-plan` : a === "approve-plan" ? `/tasks/${taskId}/approve-plan` : `/tasks/${taskId}/reject-plan`,
      { method: "POST", body: JSON.stringify({}) },
    )
      .then(() => setRev((n) => n + 1))
      .catch((e) => setErr(friendlyError(e)))
      .finally(() => setBusy(false));
  };
  if (err && !data) return <p role="alert" className="muted-text">{err}</p>;
  if (!data) return <p className="muted-text">{STR[lang === "ar" ? "ar" : "en"].loading}</p>;
  // a child's own tree resolves to its parent: only show for tasks that own children
  if (data.children.length === 0) return null;
  return (
    <>
      {err && <p role="alert" className="muted-text">{err}</p>}
      <TaskTreeView data={data} lang={lang === "ar" ? "ar" : "en"} reviews={reviews} reviewBusy={reviewBusy} onReview={onReview} onAction={act} busy={busy} statusLabel={(st) => (STATUS_KEYS[st] ? t(STATUS_KEYS[st]) : st)} />
    </>
  );
}
