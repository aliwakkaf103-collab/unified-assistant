import React from "react";
import { useI18n } from "../i18n/I18nContext";
import { Button } from "../components/ui";
import { Soon } from "../components/Soon";
import { FEATURE_SOON } from "../featureAvailability";
import { isAndroidApp } from "../screens/googleNonce";

/** W33: opens the browser print dialog; wave8.css strips the app chrome for print.
 * window.print() is a no-op only inside the Android WebView, so the button is marked
 * "قريبًا / Soon" there and stays active in a regular browser. */
export function PrintButton() {
  const { t } = useI18n();
  const soon = FEATURE_SOON.printPage && isAndroidApp();
  return (
    <div className="w8-print-row w8-noprint">
      {soon ? (
        <Soon>
          <Button variant="secondary" disabled onClick={() => window.print()}>{t("w8Print")}</Button>
        </Soon>
      ) : (
        <Button variant="secondary" onClick={() => window.print()}>{t("w8Print")}</Button>
      )}
    </div>
  );
}
