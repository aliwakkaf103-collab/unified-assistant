// W28: document upload with real progress + cancel.
//
// uploadDocumentAttachment uses fetch(), which cannot report upload progress
// in current browsers and cannot abort a body already streaming. This helper
// uses XMLHttpRequest for upload.onprogress and abort(). Headers mirror
// apiFetch exactly: Bearer from the stored token (cross-site cookie fallback),
// CSRF header from the cookie, credentials included. Errors map through the
// same localizeApiMessage path as apiFetch, so raw server text is never shown.
import { ApiClientError, getCookie, localizeApiMessage } from "../api/client";
import { fileToBase64 } from "./attachmentsApi";

const API_BASE = (import.meta.env.VITE_API_URL || "/api/v1").replace(/\/+$/, "");

export class UploadCancelledError extends Error {
  constructor() {
    super("upload cancelled");
    this.name = "UploadCancelledError";
  }
}

export interface UploadHandle {
  promise: Promise<{ document_id: string; status: string }>;
  cancel: () => void;
}

export function uploadDocumentWithProgress(
  projectId: string | null,
  file: File,
  mimeType: string,
  onProgress: (percent: number) => void,
): UploadHandle {
  const xhr = new XMLHttpRequest();
  const promise = (async () => {
    const content_base64 = await fileToBase64(file);
    return new Promise<{ document_id: string; status: string }>((resolve, reject) => {
      xhr.open("POST", `${API_BASE}/documents/upload`);
      xhr.withCredentials = true;
      xhr.setRequestHeader("Content-Type", "application/json");
      const csrf = getCookie("ai_csrf_token");
      if (csrf) xhr.setRequestHeader("X-CSRF-Token", csrf);
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable && e.total > 0) onProgress(Math.round((e.loaded / e.total) * 100));
      };
      xhr.onerror = () => reject(new ApiClientError("NETWORK_ERROR", localizeApiMessage("NETWORK_ERROR", "Request failed", 0), 0));
      xhr.onabort = () => reject(new UploadCancelledError());
      xhr.onload = () => {
        let payload: { data?: { document_id: string; status: string }; error?: { code?: string; message?: string } } | null = null;
        try {
          payload = JSON.parse(xhr.responseText);
        } catch {
          payload = null;
        }
        if (xhr.status >= 200 && xhr.status < 300 && payload?.data) {
          resolve(payload.data);
          return;
        }
        const code = payload?.error?.code || "INTERNAL_ERROR";
        const msg = payload?.error?.message || "Request failed";
        reject(new ApiClientError(code, localizeApiMessage(code, msg, xhr.status), xhr.status));
      };
      xhr.send(
        JSON.stringify({
          project_id: projectId,
          filename: file.name,
          mime_type: mimeType,
          content_base64,
        }),
      );
    });
  })();
  return { promise, cancel: () => xhr.abort() };
}
