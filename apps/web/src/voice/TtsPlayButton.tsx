import React, { useCallback, useEffect, useRef, useState } from "react";
import { IconPause, IconSpeaker } from "../components/icons";
import { Soon } from "../components/Soon";
import { useI18n } from "../i18n/I18nContext";
import { synthesizeSpeech } from "./voiceApi";

type Phase = "idle" | "loading" | "playing";

/**
 * Tap-to-play voice button for an assistant reply: fetches WAV from
 * /chat/tts on first use (cached afterwards) and plays it inline. With
 * autoplay=true it fetches and plays as soon as it mounts - the app sets
 * this only for the reply that follows a voice-sent message.
 */
export function TtsPlayButton({ text, autoplay = false, soon = false }: { text: string; autoplay?: boolean; soon?: boolean }) {
  const { t } = useI18n();
  const [phase, setPhase] = useState<Phase>("idle");
  const [error, setError] = useState(false);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const urlRef = useRef<string | null>(null);
  const startedRef = useRef(false);

  const play = useCallback(async () => {
    if (phase === "loading") return;
    if (audioRef.current && phase === "playing") {
      audioRef.current.pause();
      return;
    }
    if (audioRef.current) {
      setPhase("playing");
      try {
        await audioRef.current.play();
      } catch {
        setPhase("idle");
      }
      return;
    }
    setPhase("loading");
    setError(false);
    try {
      const blob = await synthesizeSpeech(text);
      const url = URL.createObjectURL(blob);
      urlRef.current = url;
      const audio = new Audio(url);
      audioRef.current = audio;
      audio.onended = () => setPhase("idle");
      audio.onerror = () => {
        setPhase("idle");
        setError(true);
      };
      setPhase("playing");
      try {
        await audio.play();
      } catch {
        // Autoplay blocked without a user gesture: stay ready for a tap.
        setPhase("idle");
      }
    } catch {
      setPhase("idle");
      setError(true);
    }
  }, [phase, text]);

  useEffect(() => {
    if (soon) return; // marked "قريبًا": never auto-fetch audio
    if (autoplay && !startedRef.current) {
      startedRef.current = true;
      void play();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoplay]);

  useEffect(
    () => () => {
      audioRef.current?.pause();
      if (urlRef.current) URL.revokeObjectURL(urlRef.current);
    },
    [],
  );

  const btn = (
    <button
      type="button"
      className="voice-play-btn"
      aria-label={phase === "loading" ? t("voiceLoading") : phase === "playing" ? t("voicePause") : error ? t("voiceRetry") : t("voicePlay")}
      onClick={() => void play()}
      disabled={soon || phase === "loading"}
      title={error ? t("voiceRetry") : t("voicePlay")}
    >
      {phase === "loading" ? <span className="voice-spinner" aria-hidden>…</span> : phase === "playing" ? <IconPause width={14} height={14} /> : error ? <span aria-hidden>↻</span> : <IconSpeaker width={14} height={14} />}
      <span className="voice-play-label">{phase === "loading" ? t("voiceLoading") : phase === "playing" ? t("voicePauseLabel") : error ? t("voiceRetry") : t("voicePlayLabel")}</span>
    </button>
  );
  return soon ? <Soon>{btn}</Soon> : btn;
}
