import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, resolve } from "node:path";
import ts from "typescript";
import { describe, expect, it } from "vitest";
import { TRANSLATIONS } from "../../src/i18n/translations";

// W13: visible English must come from translations.ts (AR + EN keys). This scan
// parses every non-test .tsx and flags Latin text in JSX text nodes and in
// aria-label / title / placeholder / alt / label attributes.
const ROOT = resolve(__dirname, "../../src");
const ATTRS = new Set(["aria-label", "title", "placeholder", "alt", "label", "aria-description"]);
// Proper nouns, code identifiers and literal examples that are not translated.
const ALLOW = [/^MITRE:?$/, /^(MD|JSON)$/, /^A30_[A-Z_0-9=]+$/, /^\{"field"/];

function files(dir: string, out: string[] = []): string[] {
  for (const f of readdirSync(dir)) {
    const p = join(dir, f);
    if (statSync(p).isDirectory()) files(p, out);
    else if (/\.tsx$/.test(f) && !/\.test\./.test(f)) out.push(p);
  }
  return out;
}

function literals(node: ts.Node, push: (s: string) => void): void {
  if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) push(node.text);
  else if (ts.isTemplateExpression(node)) push(node.head.text + node.templateSpans.map((s) => s.literal.text).join(""));
  else if (ts.isJsxExpression(node) && node.expression) literals(node.expression, push);
  else if (ts.isConditionalExpression(node)) {
    literals(node.whenTrue, push);
    literals(node.whenFalse, push);
  } else if (ts.isParenthesizedExpression(node)) literals(node.expression, push);
}

export function findHardcoded(): string[] {
  const found: string[] = [];
  for (const file of files(ROOT)) {
    const sf = ts.createSourceFile(file, readFileSync(file, "utf8"), ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
    const report = (n: ts.Node, kind: string, text: string) => {
      const t = text.trim();
      if (!/[A-Za-z]{2,}/.test(t) || ALLOW.some((r) => r.test(t))) return;
      found.push(`${file.slice(ROOT.length + 1)}:${sf.getLineAndCharacterOfPosition(n.getStart()).line + 1} ${kind} "${t}"`);
    };
    const visit = (n: ts.Node) => {
      if (ts.isJsxText(n)) report(n, "text", n.text);
      if (ts.isJsxAttribute(n) && ATTRS.has(n.name.getText()) && n.initializer) {
        literals(n.initializer, (s) => report(n, n.name.getText(), s));
      }
      ts.forEachChild(n, visit);
    };
    visit(sf);
  }
  return found;
}

describe("W13 hard-coded strings", () => {
  it("has no untranslated English in JSX text or accessible-name attributes", () => {
    expect(findHardcoded()).toEqual([]);
  });
  it("keeps Arabic and English translation keys in step", () => {
    const ar = Object.keys(TRANSLATIONS.ar).sort();
    const en = Object.keys(TRANSLATIONS.en).sort();
    expect(ar).toEqual(en);
  });
});
