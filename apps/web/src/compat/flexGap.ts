/**
 * Flexbox `gap` fallback for Chrome < 84 (Android WebView 83 on the emulator).
 *
 * Those engines accept `gap` on a flex container and keep it in the computed style, but ignore it when laying out,
 * so rows and columns that rely on it collapse. When (and only when) a real layout test shows flex gap is ignored,
 * this adds the same spacing as logical margins on the children. Modern browsers never run any of it.
 * Margins are only set on a child whose own margin on that side is 0, so `margin-inline-start: auto` layouts survive.
 */
export type GapPlan = { side: "inline-start" | "inline-end" | "block-start" | "block-end"; value: number; skipFirst: boolean }[];

/** Pure: which margins a flex container with these computed values needs. */
export function gapPlan(flexDirection: string, flexWrap: string, columnGapPx: number, rowGapPx: number): GapPlan {
  const column = flexDirection.startsWith("column");
  const reverse = flexDirection.endsWith("reverse");
  const wrap = flexWrap !== "nowrap" && flexWrap !== "";
  const mainGap = column ? rowGapPx : columnGapPx;
  const crossGap = column ? columnGapPx : rowGapPx;
  const plan: GapPlan = [];
  if (wrap) {
    // Wrapping: every child gets trailing space on both axes (a little extra at the edges, never overlap).
    if (columnGapPx > 0 && !column) plan.push({ side: "inline-end", value: columnGapPx, skipFirst: false });
    if (rowGapPx > 0 && !column) plan.push({ side: "block-end", value: rowGapPx, skipFirst: false });
    if (column) {
      if (rowGapPx > 0) plan.push({ side: "block-end", value: rowGapPx, skipFirst: false });
      if (columnGapPx > 0) plan.push({ side: "inline-end", value: columnGapPx, skipFirst: false });
    }
    return plan;
  }
  void crossGap;
  if (mainGap > 0) {
    if (column) plan.push({ side: reverse ? "block-end" : "block-start", value: mainGap, skipFirst: true });
    else plan.push({ side: reverse ? "inline-end" : "inline-start", value: mainGap, skipFirst: true });
  }
  return plan;
}

export function flexGapSupported(doc: Document = document): boolean {
  const host = doc.createElement("div");
  host.style.cssText = "position:absolute;visibility:hidden;display:flex;flex-direction:column;row-gap:1px;width:1px;";
  for (let i = 0; i < 2; i++) {
    const kid = doc.createElement("div");
    kid.style.cssText = "height:1px;width:1px;";
    host.appendChild(kid);
  }
  doc.body.appendChild(host);
  const supported = host.offsetHeight === 3;
  doc.body.removeChild(host);
  return supported;
}

const PROP: Record<string, string> = {
  "inline-start": "marginInlineStart",
  "inline-end": "marginInlineEnd",
  "block-start": "marginBlockStart",
  "block-end": "marginBlockEnd",
};
const DONE = "data-fg-done";

function px(v: string): number {
  const n = parseFloat(v);
  return Number.isFinite(n) ? n : 0;
}

function applyTo(el: Element): void {
  const cs = getComputedStyle(el);
  if (!/flex/.test(cs.display)) return;
  const plan = gapPlan(cs.flexDirection, cs.flexWrap, px(cs.columnGap), px(cs.rowGap));
  if (!plan.length) return;
  const kids = Array.from(el.children) as HTMLElement[];
  kids.forEach((kid, index) => {
    for (const step of plan) {
      if (step.skipFirst && index === 0) continue;
      const prop = PROP[step.side];
      const key = `${DONE}-${step.side}`;
      if (kid.hasAttribute(key)) continue;
      const own = px(getComputedStyle(kid).getPropertyValue(prop.replace(/[A-Z]/g, (m) => "-" + m.toLowerCase())));
      const raw = getComputedStyle(kid).getPropertyValue(prop.replace(/[A-Z]/g, (m) => "-" + m.toLowerCase()));
      if (raw === "auto" || own !== 0) continue;
      (kid.style as unknown as Record<string, string>)[prop] = `${step.value}px`;
      kid.setAttribute(key, "1");
    }
  });
}

function sweep(root: Element | Document): void {
  if (root instanceof Element) applyTo(root);
  root.querySelectorAll("*").forEach(applyTo);
}

/** Install once at startup. No-op where flex gap works. Returns true when the fallback was installed. */
export function installFlexGapFallback(): boolean {
  if (typeof document === "undefined" || !document.body || flexGapSupported()) return false;
  const pending = new Set<Element>();
  let timer = 0;
  const flush = () => {
    timer = 0;
    pending.forEach((n) => { if (n.isConnected) sweep(n); });
    pending.clear();
  };
  const queue = (n: Node | null) => {
    if (n && n.nodeType === 1) pending.add(n as Element);
    if (!timer) timer = window.setTimeout(flush, 60);
  };
  sweep(document.body);
  new MutationObserver((records) => {
    for (const r of records) {
      if (r.type === "childList") r.addedNodes.forEach((n) => queue(n));
      else queue(r.target);
    }
  }).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["class", "style"] });
  return true;
}
