import { apiFetch } from "../api/client";

// Lead's track B/C contract (Dec 3):
// - POST /chat/attachments {filename, mime_type, data_base64} -> {attachment_id, type:"image", mime_type, filename, size}
// - Messages carry references only, never inline base64:
//   image -> {type:"image", attachment_id, filename, mime_type}; doc -> {type:"document", document_id, filename}
// - Caps: png/jpeg/webp, 4 MB each, downscaled to ~1600px longest side client-side, max 4 images per message.
// - Docs keep the existing /documents/upload pipeline (20 MB server cap).

export const MAX_DOC_BYTES = 20 * 1024 * 1024;
export const MAX_IMAGE_BYTES = 4 * 1024 * 1024;
export const MAX_IMAGE_EDGE = 1600;
export const MAX_IMAGES_PER_MESSAGE = 4;

export const DOC_MIME_TYPES = new Set([
  "application/pdf",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  "text/plain",
  "text/markdown",
  "text/csv",
]);
export const IMAGE_MIME_TYPES = new Set(["image/png", "image/jpeg", "image/webp"]);

export const ATTACH_ACCEPT =
  "image/png,image/jpeg,image/webp,.pdf,.docx,.xlsx,.txt,.md,.csv";

export type PendingAttachment = {
  localId: string;
  kind: "image" | "document";
  filename: string;
  mime_type: string;
  size_bytes: number;
  status: "uploading" | "ready" | "error";
  previewUrl?: string;
  // Original File, kept so a failed upload can be retried without re-picking.
  file?: File;
  attachment_id?: string;
  document_id?: string;
};

export type MessageAttachment = Record<string, unknown>;

let seq = 0;
export function nextLocalId(): string {
  seq += 1;
  return `att-${Date.now()}-${seq}`;
}

// Browsers often report an empty or generic type for .md and .csv (Windows
// maps .csv to application/vnd.ms-excel). The picker accepts these extensions,
// so fall back to the extension for documents.
const DOC_EXT_MIME: Record<string, string> = {
  pdf: "application/pdf",
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  txt: "text/plain",
  md: "text/markdown",
  csv: "text/csv",
};

export function resolveDocMime(file: { name?: string; type?: string }): string | null {
  const type = file.type || "";
  if (DOC_MIME_TYPES.has(type)) return type;
  if (IMAGE_MIME_TYPES.has(type)) return null;
  const ext = String(file.name || "").split(".").pop()?.toLowerCase() ?? "";
  return String(file.name || "").includes(".") ? DOC_EXT_MIME[ext] ?? null : null;
}

export function classifyFile(file: File): "image" | "document" | "unsupported" {
  const mime = file.type || "";
  if (IMAGE_MIME_TYPES.has(mime)) return "image";
  if (resolveDocMime(file)) return "document";
  return "unsupported";
}

// Reject files we know the server will refuse before reading them into memory
// as base64. Images are not size-checked here: they are downscaled first.
export function precheckFile(file: { size: number }, kind: "image" | "document"): "empty" | "tooLarge" | null {
  if (file.size === 0) return "empty";
  if (kind === "document" && file.size > MAX_DOC_BYTES) return "tooLarge";
  return null;
}

export async function fileToBase64(file: Blob): Promise<string> {
  const buf = await file.arrayBuffer();
  const bytes = new Uint8Array(buf);
  let bin = "";
  const CHUNK = 0x8000;
  for (let i = 0; i < bytes.length; i += CHUNK) {
    bin += String.fromCharCode(...bytes.subarray(i, i + CHUNK));
  }
  return btoa(bin);
}

// Downscale to ~1600px longest side (lead contract). Returns the original file
// when it already fits; otherwise a canvas-resized blob (jpeg for jpeg/webp,
// png kept png to preserve transparency).
export async function downscaleImage(file: File): Promise<{ blob: Blob; mime_type: string }> {
  const mime = file.type || "image/jpeg";
  const bitmap = await createImageBitmap(file);
  const { width, height } = bitmap;
  const longest = Math.max(width, height);
  if (longest <= MAX_IMAGE_EDGE && file.size <= MAX_IMAGE_BYTES) {
    bitmap.close();
    return { blob: file, mime_type: mime };
  }
  const scale = MAX_IMAGE_EDGE / longest;
  const w = Math.max(1, Math.round(width * scale));
  const h = Math.max(1, Math.round(height * scale));
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");
  if (!ctx) {
    bitmap.close();
    return { blob: file, mime_type: mime };
  }
  ctx.drawImage(bitmap, 0, 0, w, h);
  bitmap.close();
  const outType = mime === "image/png" ? "image/png" : "image/jpeg";
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, outType, 0.85));
  if (!blob) return { blob: file, mime_type: mime };
  return { blob, mime_type: outType };
}

export type UploadedChatImage = {
  attachment_id: string;
  type: "image";
  mime_type: string;
  filename: string;
  size: number;
};

export async function uploadChatImage(file: File, maySend = () => true): Promise<UploadedChatImage> {
  // Downscale is best-effort: if the browser can't decode the image we send
  // the original (the server enforces its own caps either way).
  let blob: Blob = file;
  let mime_type = file.type || "image/jpeg";
  try {
    ({ blob, mime_type } = await downscaleImage(file));
  } catch {
    // undecodable in this browser; send as-is
  }
  if (blob.size > MAX_IMAGE_BYTES) {
    throw new Error("image_too_large");
  }
  const data_base64 = await fileToBase64(blob);
  if (!maySend()) throw new Error("attachment_owner_changed");
  return apiFetch<UploadedChatImage>("/chat/attachments", {
    method: "POST",
    body: JSON.stringify({ filename: file.name, mime_type, data_base64 }),
  });
}

export async function uploadDocumentAttachment(
  projectId: string | null,
  file: File,
  maySend = () => true,
): Promise<{ document_id: string; status: string }> {
  const content_base64 = await fileToBase64(file);
  if (!maySend()) throw new Error("attachment_owner_changed");
  return apiFetch<{ document_id: string; status: string }>("/documents/upload", {
    method: "POST",
    body: JSON.stringify({
      project_id: projectId,
      filename: file.name,
      mime_type: resolveDocMime(file) || file.type || "text/plain",
      content_base64,
    }),
  });
}

// Reference-only shapes the lead's backend resolves tenant-scoped server-side.
export function buildMessageAttachments(pending: PendingAttachment[]): MessageAttachment[] {
  return pending
    .filter((p) => p.status === "ready")
    .map((p) =>
      p.kind === "image"
        ? { type: "image", attachment_id: p.attachment_id, filename: p.filename, mime_type: p.mime_type }
        : { type: "document", document_id: p.document_id, filename: p.filename, mime_type: p.mime_type },
    );
}
