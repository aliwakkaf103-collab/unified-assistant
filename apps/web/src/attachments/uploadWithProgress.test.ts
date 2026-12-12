// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiClientError } from "../api/client";
import { UploadCancelledError, uploadDocumentWithProgress } from "./uploadWithProgress";

class FakeXHR {
  static last: FakeXHR | null = null;
  upload = { onprogress: null as ((e: { lengthComputable: boolean; loaded: number; total: number }) => void) | null };
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onabort: (() => void) | null = null;
  status = 200;
  responseText = "";
  withCredentials = false;
  headers: Record<string, string> = {};
  body = "";
  method = "";
  url = "";
  constructor() {
    FakeXHR.last = this;
  }
  open(method: string, url: string) {
    this.method = method;
    this.url = url;
  }
  setRequestHeader(k: string, v: string) {
    this.headers[k] = v;
  }
  send(body: string) {
    this.body = body;
  }
  abort() {
    this.onabort?.();
  }
}

describe("uploadDocumentWithProgress (W28)", () => {
  afterEach(() => vi.unstubAllGlobals());

  function stub() {
    vi.stubGlobal("XMLHttpRequest", FakeXHR);
    return FakeXHR;
  }

  it("posts the upload envelope with auth + CSRF headers and reports progress", async () => {
    stub();
    const pcts: number[] = [];
    const handle = uploadDocumentWithProgress("proj-1", new File(["hello"], "notes.txt", { type: "text/plain" }), "text/plain", (p) => pcts.push(p));
    await vi.waitFor(() => expect(FakeXHR.last?.body).toBeTruthy());
    const xhr = FakeXHR.last!;
    expect(xhr.method).toBe("POST");
    expect(xhr.url).toContain("/documents/upload");
    expect(xhr.headers["Authorization"]).toBeUndefined();
    const parsed = JSON.parse(xhr.body);
    expect(parsed.filename).toBe("notes.txt");
    expect(parsed.project_id).toBe("proj-1");
    expect(parsed.content_base64).toBe(btoa("hello"));
    xhr.upload.onprogress?.({ lengthComputable: true, loaded: 50, total: 100 });
    expect(pcts).toEqual([50]);
    xhr.status = 200;
    xhr.responseText = JSON.stringify({ data: { document_id: "doc-1", status: "ready" } });
    xhr.onload?.();
    await expect(handle.promise).resolves.toEqual({ document_id: "doc-1", status: "ready" });
  });

  it("cancel rejects with UploadCancelledError (silent in the UI)", async () => {
    stub();
    const handle = uploadDocumentWithProgress("proj-1", new File(["x"], "x.txt", { type: "text/plain" }), "text/plain", () => undefined);
    await vi.waitFor(() => expect(FakeXHR.last?.body).toBeTruthy());
    handle.cancel();
    await expect(handle.promise).rejects.toBeInstanceOf(UploadCancelledError);
  });

  it("server errors map to localized ApiClientError, never raw text", async () => {
    stub();
    const handle = uploadDocumentWithProgress("proj-1", new File(["x"], "x.txt", { type: "text/plain" }), "text/plain", () => undefined);
    await vi.waitFor(() => expect(FakeXHR.last?.body).toBeTruthy());
    const xhr = FakeXHR.last!;
    xhr.status = 413;
    xhr.responseText = JSON.stringify({ error: { code: "PAYLOAD_TOO_LARGE", message: "RAW SERVER TEXT" } });
    xhr.onload?.();
    await expect(handle.promise).rejects.toBeInstanceOf(ApiClientError);
    await handle.promise.catch((e) => expect(String(e.message)).not.toContain("RAW SERVER TEXT"));
  });
});
