/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_REX_PRIVATE_PILOT?: string;
  readonly VITE_API_URL?: string;
  readonly VITE_POSTHOG_PROJECT_TOKEN?: string;
  readonly VITE_POSTHOG_HOST?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}

declare module "virtual:i18n-ar" {
  const dictionary: Record<string, string>;
  export default dictionary;
}
declare module "virtual:i18n-en" {
  const dictionary: Record<string, string>;
  export default dictionary;
}
