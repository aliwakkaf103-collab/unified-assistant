// Tests render synchronously, so register both dictionaries up front.
import { registerDictionary } from "./i18n/dictionaries";
import { TRANSLATIONS } from "./i18n/translations";

registerDictionary("ar", TRANSLATIONS.ar);
registerDictionary("en", TRANSLATIONS.en);
