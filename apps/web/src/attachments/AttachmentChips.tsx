import { IconClose, IconFile } from "../components/icons";
import { useI18n } from "../i18n/I18nContext";
import type { PendingAttachment } from "./attachmentsApi";

// Preview chips above the composer: thumb for images, file icon for docs,
// upload progress state, per-chip remove.
export function AttachmentChips({
  items,
  onRemove,
  onRetry,
}: {
  items: PendingAttachment[];
  onRemove: (localId: string) => void;
  onRetry?: (localId: string) => void;
}) {
  const { t } = useI18n();
  if (!items.length) return null;
  return (
    <div className="attach-chips" role="list">
      {items.map((a) => (
        <div key={a.localId} role="listitem" className={`attach-chip ${a.status === "error" ? "attach-chip-error" : ""}`}>
          {a.kind === "image" && a.previewUrl ? (
            <img className="attach-thumb" src={a.previewUrl} alt="" />
          ) : (
            <IconFile width={16} height={16} />
          )}
          <span className="attach-name" dir="auto" title={a.filename}>
            {a.filename}
          </span>
          {a.status === "uploading" && <span className="attach-status" role="status">{t("attachmentUploading")}</span>}
          {a.status === "error" && (
            <>
              <span className="attach-status attach-status-error" role="alert">{t("attachmentFailed")}</span>
              {onRetry && (
                <button type="button" className="attach-retry" onClick={() => onRetry(a.localId)}>
                  {t("retry")}
                </button>
              )}
            </>
          )}
          <button
            type="button"
            className="attach-remove"
            aria-label={t("removeAttachment")}
            title={t("removeAttachment")}
            onClick={() => onRemove(a.localId)}
          >
            <IconClose width={12} height={12} />
          </button>
        </div>
      ))}
    </div>
  );
}
