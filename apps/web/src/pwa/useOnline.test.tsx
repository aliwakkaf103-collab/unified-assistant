// @vitest-environment jsdom
import React from "react";
import { act, cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { useOnline } from "./useOnline";

afterEach(() => cleanup());

function Probe({ onValue }: { onValue: (v: boolean) => void }) {
  const online = useOnline();
  onValue(online);
  return null;
}

describe("useOnline", () => {
  it("tracks the browser online/offline events", () => {
    const seen: boolean[] = [];
    render(<Probe onValue={(v) => seen.push(v)} />);
    expect(seen[seen.length - 1]).toBe(true);
    act(() => { window.dispatchEvent(new Event("offline")); });
    expect(seen[seen.length - 1]).toBe(false);
    act(() => { window.dispatchEvent(new Event("online")); });
    expect(seen[seen.length - 1]).toBe(true);
  });
});
