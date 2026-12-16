import { useRef } from "react";
import { IconPaperclip } from "../components/icons";
import { useI18n } from "../i18n/I18nContext";
import { ATTACH_ACCEPT } from "./attachmentsApi";

// Paperclip toggle in the composer. Opens the native picker (camera roll +
// files on mobile) and hands the chosen files up; the parent owns validation
// and upload state.
export function AttachButton({
  disabled,
  onFiles,
}: {
  disabled: boolean;
  onFiles: (files: File[]) => void;
}) {
  const { t } = useI18n();
  const inputRef = useRef<HTMLInputElement | null>(null);

  return (
    <>
      <button
        type="button"
        className="icon-btn attach-btn"
        aria-label={t("attachFile")}
        title={t("attachFile")}
        disabled={disabled}
        onClick={() => inputRef.current?.click()}
      >
        <IconPaperclip width={18} height={18} />
      </button>
      <input
        ref={inputRef}
        type="file"
        multiple
        accept={ATTACH_ACCEPT}
        style={{ display: "none" }}
        aria-hidden="true"
        tabIndex={-1}
        onChange={(e) => {
          const files = Array.from(e.target.files || []);
          e.target.value = "";
          if (files.length) onFiles(files);
        }}
      />
    </>
  );
}
