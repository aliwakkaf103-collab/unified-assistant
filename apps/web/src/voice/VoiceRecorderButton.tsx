import React, { useCallback, useEffect, useRef, useState } from "react";
import { friendlyError } from "../api/client";
import { IconClose, IconMic, IconStop } from "../components/icons";
import { useI18n } from "../i18n/I18nContext";
import { pickRecorderMime, transcribeAudio, voiceInputSupported } from "./voiceApi";

type Phase = "idle" | "recording" | "transcribing";

/**
 * Mic button for the chat composer. Press to start recording, press again to
 * stop; the clip goes to /chat/transcribe and the Arabic text lands in the
 * composer for review before sending (the app's established pattern). Escape
 * or the inline x cancels a recording: the clip is discarded, nothing is
 * transcribed and the composer stays untouched. Renders nothing when voice
 * input is unsupported (no mic, insecure context).
 */
export function VoiceRecorderButton({
  disabled,
  onText,
  onError,
  captureOwner,
}: {
  disabled?: boolean;
  onText: (text: string) => void;
  onError?: (message: string) => void;
  captureOwner?: () => () => boolean;
}) {
  const { t, lang } = useI18n();
  const [supported] = useState(() => voiceInputSupported());
  const [phase, setPhase] = useState<Phase>("idle");
  const [elapsed, setElapsed] = useState(0);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<BlobPart[]>([]);
  const streamRef = useRef<MediaStream | null>(null);
  const mountedRef = useRef(false);

  const stopTracks = useCallback(() => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    return () => { mountedRef.current = false; stopTracks(); };
  }, [stopTracks]);

  // Elapsed-time feedback while recording (resets the moment recording stops).
  useEffect(() => {
    if (phase !== "recording") {
      setElapsed(0);
      return undefined;
    }
    const started = Date.now();
    const id = window.setInterval(() => setElapsed(Math.floor((Date.now() - started) / 1000)), 500);
    return () => window.clearInterval(id);
  }, [phase]);

  const stop = useCallback(() => {
    const recorder = recorderRef.current;
    if (recorder && recorder.state !== "inactive") recorder.stop();
  }, []);

  // Cancel discards the clip: onstop checks the flag and skips transcription.
  const cancelRequestedRef = useRef(false);
  const cancel = useCallback(() => {
    cancelRequestedRef.current = true;
    const recorder = recorderRef.current;
    if (recorder && recorder.state !== "inactive") recorder.stop();
  }, []);

  // Escape cancels the recording. preventDefault marks it handled so a
  // screen-level Escape (back-out) does not also fire.
  useEffect(() => {
    if (phase !== "recording") return undefined;
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.preventDefault();
      cancel();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [phase, cancel]);

  const start = useCallback(async () => {
    const ownsResult = captureOwner?.() ?? (() => true);
    const current = () => mountedRef.current && ownsResult();
    const mime = pickRecorderMime();
    if (!mime) return;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!current()) { stream.getTracks().forEach((track) => track.stop()); return; }
      streamRef.current = stream;
      chunksRef.current = [];
      const recorder = new MediaRecorder(stream, { mimeType: mime });
      recorderRef.current = recorder;
      recorder.ondataavailable = (e) => {
        if (e.data && e.data.size > 0) chunksRef.current.push(e.data);
      };
      recorder.onstop = async () => {
        stopTracks();
        const blob = new Blob(chunksRef.current, { type: mime });
        chunksRef.current = [];
        if (cancelRequestedRef.current || !current()) {
          cancelRequestedRef.current = false;
          setPhase("idle");
          return;
        }
        if (blob.size === 0) {
          setPhase("idle");
          return;
        }
        setPhase("transcribing");
        try {
          const text = await transcribeAudio(blob, current);
          if (text && current()) onText(text);
        } catch (err) {
          if (current()) onError?.(friendlyError(err));
        } finally {
          setPhase("idle");
        }
      };
      // A 250ms timeslice guarantees dataavailable events even on engines
      // that otherwise emit nothing until long after stop().
      recorder.start(250);
      setPhase("recording");
    } catch (err) {
      stopTracks();
      setPhase("idle");
      if (current()) onError?.(friendlyError(err));
    }
  }, [captureOwner, onError, onText, stopTracks]);

  if (!supported) return null;

  const busy = phase !== "idle";
  return (
    <>
      {phase === "recording" && (
        <button
          type="button"
          className="voice-mic-cancel icon-btn"
          aria-label={t("voiceCancel")}
          title={t("voiceCancel")}
          onClick={cancel}
        >
          <IconClose width={16} height={16} />
        </button>
      )}
      <button
      type="button"
      className={`voice-mic-btn${phase === "recording" ? " voice-mic-recording" : ""}`}
      aria-label={phase === "recording" ? t("voiceStop") : phase === "transcribing" ? t("voiceTranscribing") : t("voiceRecord")}
      aria-pressed={phase === "recording"}
      disabled={disabled || phase === "transcribing"}
      onClick={() => (phase === "recording" ? stop() : void start())}
      title={phase === "recording" ? t("voiceStop") : t("voiceRecord")}
    >
      {phase === "transcribing" ? <span className="voice-spinner" aria-hidden>…</span> : phase === "recording" ? <IconStop width={18} height={18} /> : <IconMic width={18} height={18} />}
      {phase === "recording" && (
        <span className="voice-mic-timer" dir="ltr" aria-hidden>
          {`${Math.floor(elapsed / 60)}:${String(elapsed % 60).padStart(2, "0")}`}
        </span>
      )}
      {busy && <span className="sr-only">{phase === "recording" ? t("voiceStop") : t("voiceTranscribing")}</span>}
      </button>
    </>
  );
}
