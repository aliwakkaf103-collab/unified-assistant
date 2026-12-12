import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS } from "../i18n/translations";
import { ProjectsScreen } from "./CoreScreens";

function render(projects: Record<string, unknown>[] = []) {
  return renderToStaticMarkup(
    <I18nProvider><ProjectsScreen projects={projects} activeProjectId="" onSelectProject={() => {}} onReload={async () => {}} /></I18nProvider>,
  );
}

describe("ProjectsScreen create form", () => {
  it("keeps the project key input free of phone auto-capitalize/correct/spellcheck", () => {
    const html = render();
    const key = html.match(/<input[^>]*pattern="\[a-zA-Z0-9_-\]\+"[^>]*>/)?.[0] ?? "";
    expect(key).toContain('dir="ltr"');
    expect(key).toContain('autoCapitalize="none"');
    expect(key).toContain('autoCorrect="off"');
    expect(key).toContain('spellcheck="false"');
  });
  it("shows the empty state when there are no projects", () => {
    const html = render([]);
    expect(html).toContain(TRANSLATIONS.ar.noProjects);
    expect(html).not.toContain(TRANSLATIONS.ar.setActiveProject);
  });
  it("renders a row per project with dir=auto names", () => {
    const html = render([{ id: "p1", name: "مشروع", key: "proj", status: "active" }]);
    expect(html).toContain('<strong dir="auto">مشروع</strong>');
  });
});
