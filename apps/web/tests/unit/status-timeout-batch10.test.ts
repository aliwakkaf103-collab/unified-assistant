import { describe, expect, it } from "vitest";
import { fetchStatus } from "../../src/wave8/StatusPage";

describe("batch 10: the status probe always ends", () => {
  it("gives down when the connection hangs past the timeout", async () => {
    const hang = ((_u: string, init?: RequestInit) =>
      new Promise((_res, rej) => init?.signal?.addEventListener("abort", () => rej(new Error("aborted"))))) as unknown as typeof fetch;
    await expect(fetchStatus("/api/v1", hang, 20)).resolves.toEqual({ kind: "down" });
  });
  it("gives down on a network error and on a bad status", async () => {
    await expect(fetchStatus("/x", (() => Promise.reject(new Error("net"))) as unknown as typeof fetch, 50)).resolves.toEqual({ kind: "down" });
    await expect(fetchStatus("/x", (async () => ({ ok: false })) as unknown as typeof fetch, 50)).resolves.toEqual({ kind: "down" });
  });
  it("reads a good payload", async () => {
    const ok = (async () => ({ ok: true, json: async () => ({ data: { frozen: false } }) })) as unknown as typeof fetch;
    const r = await fetchStatus("/x", ok, 50);
    expect(r).toEqual({ kind: "open" });
  });
});
