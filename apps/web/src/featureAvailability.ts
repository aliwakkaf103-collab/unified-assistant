/**
 * Features that stay visible in the UI but are not functional end to end yet, marked
 * "قريبًا / Soon" and disabled (the owner's ask, 2026-12-05: honest labels instead of dead
 * buttons). Evidence per flag lives in docs/release/V0_1_KNOWN_LIMITS.md; flip the
 * flag to false when the feature really works and the UI becomes active again.
 */
export const FEATURE_SOON = {
  /** TTS "استمع/Listen": live-probed OK on 2026-12-06 (chat/tts 200, WAV, round-tripped through
   *  chat/transcribe with exact Arabic text). Free-tier quota can still return 429; the button
   *  then shows its retry state. */
  ttsListen: false,
  /** "طباعة هذه الصفحة/Print this page": window.print() is a no-op inside the Android
   *  WebView, so the button shows "قريبًا" in the app (wave8/PrintButton gates on
   *  isAndroidApp); it is active in a regular browser. */
  printPage: true,
  /** Device commands (admin): live-probed on a real phone 2026-12-07 (notify, vibrate, clipboard,
   *  ring, torch acked done; open_url needs the manifest <queries> fix in the next APK). */
  deviceCommands: false,
  /** Skill run (Skill Foundry gallery): skill execution is switched off in production
   *  on purpose (known-limits: "تنفيذ المهارات مطفأ في الإنتاج"). */
  skillRun: true,
} as const;
