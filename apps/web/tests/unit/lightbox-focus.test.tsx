// @vitest-environment jsdom
import React, { useState } from "react";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { I18nProvider } from "../../src/i18n/I18nContext";
import { ImageLightbox } from "../../src/attachments/MessageAttachments";

function Host() {
  const [open, setOpen] = useState(false);
  return (
    <I18nProvider>
      <button type="button" data-testid="opener" onClick={() => setOpen(true)}>open</button>
      {open && <ImageLightbox url="blob:x" filename="a.png" onClose={() => setOpen(false)} />}
    </I18nProvider>
  );
}

afterEach(() => { cleanup(); document.body.style.overflow = ""; });

describe("ImageLightbox focus handling", () => {
  it("moves focus to close, keeps Tab inside, and returns focus to the opener on Escape", () => {
    render(<Host />);
    const opener = screen.getByTestId("opener");
    opener.focus();
    act(() => { fireEvent.click(opener); });
    const close = document.querySelector<HTMLElement>(".lightbox-close")!;
    expect(document.activeElement).toBe(close);
    expect(document.body.style.overflow).toBe("hidden");
    act(() => { fireEvent.keyDown(document, { key: "Tab" }); });
    expect(document.activeElement).toBe(close);
    act(() => { fireEvent.keyDown(document, { key: "Tab", shiftKey: true }); });
    expect(document.activeElement).toBe(close);
    act(() => { fireEvent.keyDown(document, { key: "Escape" }); });
    expect(document.querySelector(".lightbox-backdrop")).toBeNull();
    expect(document.activeElement).toBe(opener);
    expect(document.body.style.overflow).toBe("");
  });

  it("returns focus to the opener when the close button is clicked", () => {
    render(<Host />);
    const opener = screen.getByTestId("opener");
    opener.focus();
    act(() => { fireEvent.click(opener); });
    act(() => { fireEvent.click(document.querySelector(".lightbox-close")!); });
    expect(document.activeElement).toBe(opener);
  });
});
