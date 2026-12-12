import { useEffect, useRef, useState } from "react";
import { apiFetchBlob } from "../api/client";
import { IconClose, IconFile } from "../components/icons";
import { useI18n } from "../i18n/I18nContext";

type AttachmentRow = Record<string, unknown>;

// Renders non-grounding attachments stored on a message. Images are fetched
// authenticated (GET /chat/attachments/{id} -> image bytes) and shown inline;
// documents render as filename chips. Falls back to a chip if the bytes are
// unavailable (e.g. backend not deployed yet).

// Image loads shift the layout; if the user is already near the bottom of the
// message list, keep them pinned there instead of losing their place.
function anchorScrollIfNearBottom(el: HTMLElement | null) {
  const box = el?.closest(".conv-messages");
  if (!box) return;
  if (box.scrollHeight - box.scrollTop - box.clientHeight < 240) box.scrollTop = box.scrollHeight;
}
function ImageAttachment({ att }: { att: AttachmentRow }) {
  const { t } = useI18n();
  const [url, setUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const [lightbox, setLightbox] = useState(false);
  const linkRef = useRef<HTMLButtonElement | null>(null);
  const id = String(att.attachment_id || "");

  // The placeholder -> image swap also shifts the layout; anchor after it paints.
  useEffect(() => {
    if (!url) return;
    requestAnimationFrame(() => anchorScrollIfNearBottom(linkRef.current));
  }, [url]);

  useEffect(() => {
    let objectUrl: string | null = null;
    let cancelled = false;
    if (!id) {
      setFailed(true);
      return;
    }
    apiFetchBlob(`/chat/attachments/${encodeURIComponent(id)}`)
      .then((blob) => {
        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [id]);

  if (failed || !id) {
    return (
      <span className="msg-attach-doc" dir="auto">
        <IconFile width={14} height={14} /> <bdi dir="auto">{String(att.filename || t("attachmentDoc"))}</bdi>
      </span>
    );
  }
  if (!url) return <span className="msg-attach-img msg-attach-loading" aria-hidden="true" />;
  return (
    <>
      <button ref={linkRef} type="button" className="msg-attach-img-link" aria-label={t("viewImage")} onClick={() => setLightbox(true)}>
        <img className="msg-attach-img" src={url} alt={String(att.filename || "")} loading="lazy" decoding="async" onLoad={(e) => anchorScrollIfNearBottom(e.currentTarget)} />
      </button>
      {lightbox && <ImageLightbox url={url} filename={String(att.filename || "")} onClose={() => setLightbox(false)} />}
    </>
  );
}

// Full-screen viewer for an image attachment: backdrop click or Escape closes,
// body scroll is locked while open, focus lands on the close button.
export function ImageLightbox({ url, filename, onClose }: { url: string; filename: string; onClose: () => void }) {
  const { t } = useI18n();
  const closeRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    const prevOverflow = document.body.style.overflow;
    // Remember the thumbnail that opened the viewer so focus can go back to it.
    const opener = document.activeElement as HTMLElement | null;
    document.body.style.overflow = "hidden";
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault(); // handled: the screen-level back-out skips this event
        onClose();
      }
      // The close button is the dialog's only control: keep Tab inside the modal.
      if (e.key === "Tab") {
        e.preventDefault();
        closeRef.current?.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prevOverflow;
      document.removeEventListener("keydown", onKey);
      if (opener && opener !== document.body && document.contains(opener)) opener.focus();
      else document.getElementById("main-content")?.focus();
    };
  }, [onClose]);

  return (
    <div className="lightbox-backdrop" role="dialog" aria-modal="true" aria-label={filename || t("viewImage")} onClick={onClose}>
      <button type="button" ref={closeRef} className="lightbox-close" aria-label={t("closeLightbox")} onClick={onClose}>
        <IconClose width={18} height={18} />
      </button>
      <img className="lightbox-img" src={url} alt={filename} onClick={(e) => e.stopPropagation()} />
      {filename && <span className="lightbox-caption" dir="auto">{filename}</span>}
    </div>
  );
}

// Document chip on a message: downloadable when it carries a chat attachment id.
function DocAttachment({ att }: { att: AttachmentRow }) {
  const { t } = useI18n();
  const [busy, setBusy] = useState(false);
  const id = String(att.attachment_id || "");
  const name = String(att.filename || t("attachmentDoc"));
  if (!id) {
    return (
      <span className="msg-attach-doc" dir="auto">
        <IconFile width={14} height={14} /> <bdi dir="auto">{name}</bdi>
      </span>
    );
  }
  const download = async () => {
    if (busy) return;
    setBusy(true);
    try {
      const blob = await apiFetchBlob(`/chat/attachments/${encodeURIComponent(id)}`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = name;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 5000);
    } catch { /* bytes unavailable: the chip stays put, no error surface for downloads */ }
    finally { setBusy(false); }
  };
  return (
    <button type="button" className="msg-attach-doc msg-attach-doc-btn" dir="auto" onClick={() => void download()} disabled={busy} aria-label={name} title={name}>
      <IconFile width={14} height={14} /> <bdi dir="auto">{name}</bdi>
    </button>
  );
}

export function MessageAttachments({ attachments }: { attachments: AttachmentRow[] }) {
  const items = attachments.filter((a) => a && (a.type === "image" || a.type === "document" || a.type === "file"));
  if (!items.length) return null;
  return (
    <div className="msg-attachments">
      {items.map((a, i) =>
        a.type === "image" ? (
          <ImageAttachment key={String(a.attachment_id || i)} att={a} />
        ) : (
          <DocAttachment key={String(a.document_id || a.attachment_id || i)} att={a} />
        ),
      )}
    </div>
  );
}
