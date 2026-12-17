// @vitest-environment jsdom
import { afterEach, describe, expect, it } from "vitest";
import { dismissRexPasswordSetup, getRexPasswordSetupState, installRexPasswordSetupHandoff, subscribeRexPasswordSetup, takeRexPasswordSetupToken } from "./rexPasswordSetupHandoff";

const FIXTURE = "synthetic-password-handoff-test-fixture-001";
let uninstall: (() => void) | undefined;
let unsubscribe: (() => void) | undefined;

afterEach(() => {
  uninstall?.(); uninstall = undefined;
  unsubscribe?.(); unsubscribe = undefined;
  dismissRexPasswordSetup();
  history.replaceState(null, "", "/");
});

describe("Rex private setup handoff", () => {
  it("captures a fresh link once without changing query or history state", () => {
    history.replaceState({ keep: "value" }, "", `/?keep=query#reset?token=${FIXTURE}`);
    uninstall = installRexPasswordSetupHandoff(window);
    expect(location.search).toBe("?keep=query");
    expect(location.hash).toBe("");
    expect(history.state).toEqual({ keep: "value" });
    expect(takeRexPasswordSetupToken()).toBe(FIXTURE);
    expect(takeRexPasswordSetupToken()).toBe("");
  });

  it("strips a later credential and intercepts its raw event before notifying the form", () => {
    uninstall = installRexPasswordSetupHandoff(window);
    const handoffs: string[] = [];
    const observed: HashChangeEvent[] = [];
    unsubscribe = subscribeRexPasswordSetup(() => {
      expect(location.hash).toBe("");
      handoffs.push(takeRexPasswordSetupToken());
    });
    function observer(e: HashChangeEvent) { observed.push(e); }
    window.addEventListener("hashchange", observer);
    try {
      history.replaceState(null, "", "/#terms");
      window.dispatchEvent(new HashChangeEvent("hashchange"));
      expect(location.hash).toBe("#terms");
      history.replaceState(null, "", `/#reset?token=${FIXTURE}`);
      window.dispatchEvent(new HashChangeEvent("hashchange"));
      expect(handoffs).toEqual([FIXTURE]);
      expect(observed).toHaveLength(1);
    } finally { window.removeEventListener("hashchange", observer); }
  });

  it("scrubs invalid and ambiguous setup fragments without opening the password form", () => {
    uninstall = installRexPasswordSetupHandoff(window);
    const handoffs: string[] = [];
    unsubscribe = subscribeRexPasswordSetup(() => handoffs.push(takeRexPasswordSetupToken()));
    for (const fragment of ["#reset?token=short", `#reset?token=${FIXTURE}&token=${FIXTURE}`]) {
      history.replaceState(null, "", "/" + fragment);
      window.dispatchEvent(new HashChangeEvent("hashchange"));
      expect(location.hash).toBe("");
      expect(takeRexPasswordSetupToken()).toBe("");
    }
    expect(handoffs).toEqual(["", ""]);
    expect(getRexPasswordSetupState().kind).toBe("invalid");
  });

  it("does not expose queued raw events after a fragment has already been scrubbed", () => {
    uninstall = installRexPasswordSetupHandoff(window);
    const observed: HashChangeEvent[] = [];
    const listener = (event: HashChangeEvent) => observed.push(event);
    window.addEventListener("hashchange", listener);
    try {
      const oldURL = `${location.origin}/#reset?token=${FIXTURE}`;
      window.dispatchEvent(new HashChangeEvent("hashchange", { oldURL, newURL: `${location.origin}/` }));
      expect(observed).toEqual([]);
      expect(getRexPasswordSetupState().kind).toBe("none");
    } finally { window.removeEventListener("hashchange", listener); }
  });
});
