// @vitest-environment jsdom
import React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";

const send = vi.hoisted(() => vi.fn());
vi.mock("../api/client", () => ({ apiFetch: send }));
import { LocalDraftReviewAction, localDraftReviewCard } from "./LocalDraftReviewAction";

const id = "5043ab00-771f-4a90-b543-0ebab5490ac1";
afterEach(() => { cleanup(); send.mockReset(); });

describe("local draft review action", () => {
  it("recognizes only well-formed server cards", () => {
    expect(localDraftReviewCard([{ type: "local_gmail_draft_preview", id, status: "pending" }])).toBeNull();
    expect(localDraftReviewCard([{ type: "local_gmail_draft_approval", id: "garbage", status: "pending" }])).toBeNull();
    expect(localDraftReviewCard([{ type: "local_gmail_draft_approval", id, status: "pending" }])?.id).toBe(id);
  });

  it("does not write before the precise Save test draft click, and never double posts", async () => {
    let finish: (v: unknown) => void = () => undefined;
    send.mockImplementation(() => new Promise((r) => { finish = r; }));
    render(<LocalDraftReviewAction conversationId="c1" card={{ id, status: "pending" }} ar />);
    const button = screen.getByRole("button", { name: "احفظ مسودة اختبار، بلا إرسال" });
    expect(send).not.toHaveBeenCalled();
    fireEvent.click(button);
    fireEvent.click(button);
    expect(send).toHaveBeenCalledTimes(1);
    expect(send).toHaveBeenCalledWith(`/conversations/c1/local-draft-review/${id}`, {
      method: "POST", body: '{"confirm":"save_local_unsent_draft"}',
    });
    await act(async () => finish({ status: "saved", reply: "مسودة اختبار واحدة، ما انبعت شي." }));
    expect(screen.getByRole("status").textContent).toContain("ما انبعت شي");
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("shows an uncertain outcome without silently retrying", async () => {
    send.mockRejectedValue(new Error("test transport interruption"));
    render(<LocalDraftReviewAction conversationId="c1" card={{ id, status: "pending" }} ar={false} />);
    fireEvent.click(screen.getByRole("button", { name: "Save test draft, don't send" }));
    expect((await screen.findByRole("status")).textContent).toContain("unverified");
    expect(screen.queryByRole("button")).toBeNull();
    expect(send).toHaveBeenCalledTimes(1);
  });
});
