import React, { useCallback, useState } from "react";
import type { ScreenId } from "../components/chrome";
import { CommandPalette } from "./CommandPalette";
import { QuickCapture } from "./QuickCapture";
import { Onboarding } from "./Onboarding";
import { ContactsImport } from "./ContactsImport";
import { DocsReindex } from "./DocsReindex";
import { Citations } from "./Citations";
import { PrintButton } from "./PrintButton";

/** Always mounted once: command palette (P30) and quick capture (P29). */
export function Wave8Global({ screen, projectId, onSelect, onNewChat, onSaved }: { screen: ScreenId; projectId: string; onSelect: (id: ScreenId) => void; onNewChat: () => void; onSaved: () => void }) {
  const [captureOpen, setCaptureOpen] = useState(false);
  const openCapture = useCallback(() => setCaptureOpen(true), []);
  return (
    <>
      <CommandPalette screen={screen} onSelect={onSelect} onNewChat={onNewChat} onRemember={openCapture} />
      <QuickCapture raised={screen === "conversations"} projectId={projectId} open={captureOpen} onOpenChange={setCaptureOpen} onSaved={onSaved} />
    </>
  );
}

/** Top of the page: the onboarding checklist (P28) on the dashboard only. */
export function Wave8Top({ screen, userId, onSelect }: { screen: ScreenId; userId: string; onSelect: (id: ScreenId) => void }) {
  return screen === "dashboard" ? <Onboarding userId={userId} onGo={onSelect} /> : null;
}

/** Bottom of the page: per-screen add-ons that live in their own files. */
export function Wave8Extras({ screen, projectId, documents, onReload }: { screen: ScreenId; projectId: string; documents: Record<string, unknown>[]; onReload: () => Promise<void> }) {
  return (
    <>
      {screen === "knowledge" && (
        <div className="w8-stack">
          <Citations projectId={projectId} />
          <DocsReindex documents={documents} onReload={onReload} />
        </div>
      )}
      {screen === "mySpace" && (
        <div className="w8-stack">
          <ContactsImport />
        </div>
      )}
      {(screen === "audit" || screen === "memory") && <PrintButton />}
    </>
  );
}
