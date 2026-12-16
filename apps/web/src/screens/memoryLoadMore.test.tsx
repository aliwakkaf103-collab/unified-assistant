import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "../i18n/I18nContext";
import { TRANSLATIONS } from "../i18n/translations";
import { MemoryScreen } from "./KnowledgeAndGovernanceScreens";

function render(props: { hasMore?: boolean; withHandler?: boolean }) {
  return renderToStaticMarkup(
    <I18nProvider>
      <MemoryScreen
        projectId="p1"
        memories={[{ id: "m1", subject: "s", content: "c", status: "active", category: "fact" }]}
        loading={false}
        onReload={async () => {}}
        hasMore={props.hasMore}
        onLoadMore={props.withHandler === false ? undefined : async () => {}}
      />
    </I18nProvider>,
  );
}

describe("B041: memory list load more", () => {
  it("shows the load-more button only when the server has another page", () => {
    expect(render({ hasMore: true })).toContain('data-testid="memory-load-more"');
    expect(render({ hasMore: true })).toContain(TRANSLATIONS.ar.auditLoadMore);
    expect(render({ hasMore: false })).not.toContain("memory-load-more");
    expect(render({})).not.toContain("memory-load-more");
    expect(render({ hasMore: true, withHandler: false })).not.toContain("memory-load-more");
  });
});
