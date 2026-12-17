import { apiFetch, apiFetchBlob } from "../api/client";

/**
 * Voice chat client (multimodal plan, part A).
 * - transcribeAudio: voice note -> Arabic text via POST /chat/transcribe.
 * - synthesizeSpeech: reply text -> WAV Blob via POST /chat/tts.
 * The API caps audio at ~10MB (~5 minutes of opus) and text at 4000 chars.
 */

export const MAX_TTS_TEXT = 4000;

export function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("read failed"));
    reader.onload = () => {
      const dataUrl = String(reader.result || "");
      resolve(dataUrl.slice(dataUrl.indexOf(",") + 1));
    };
    reader.readAsDataURL(blob);
  });
}

export async function transcribeAudio(blob: Blob, maySend = () => true): Promise<string> {
  const audio_base64 = await blobToBase64(blob);
  if (!maySend()) return "";
  const res = await apiFetch<{ text?: string }>("/chat/transcribe", {
    method: "POST",
    body: JSON.stringify({ mime_type: blob.type || "audio/webm", audio_base64 }),
  });
  return String(res.text || "").trim();
}

export async function synthesizeSpeech(text: string): Promise<Blob> {
  const clipped = text.length > MAX_TTS_TEXT ? text.slice(0, MAX_TTS_TEXT) : text;
  return apiFetchBlob("/chat/tts", { method: "POST", body: JSON.stringify({ text: clipped }) });
}

export function pickRecorderMime(): string {
  if (typeof MediaRecorder === "undefined") return "";
  for (const mime of ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"]) {
    try {
      if (MediaRecorder.isTypeSupported(mime)) return mime;
    } catch {
      // Keep trying.
    }
  }
  return "";
}

export function voiceInputSupported(): boolean {
  return (
    typeof navigator !== "undefined" &&
    Boolean(navigator.mediaDevices?.getUserMedia) &&
    typeof MediaRecorder !== "undefined" &&
    pickRecorderMime() !== ""
  );
}
