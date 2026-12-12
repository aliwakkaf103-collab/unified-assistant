// Build-time helpers (no Node imports) for preloading the active language
// chunk from index.html, so its download runs in parallel with the entry chunk.
export type BundleChunk = { fileName: string; facadeModuleId?: string | null };
export type DictFiles = { ar?: string; en?: string };

export function dictChunkFiles(bundle: Record<string, BundleChunk>): DictFiles {
  const files: DictFiles = {};
  for (const chunk of Object.values(bundle)) {
    if (chunk.facadeModuleId === "\0virtual:i18n-ar") files.ar = `/${chunk.fileName}`;
    if (chunk.facadeModuleId === "\0virtual:i18n-en") files.en = `/${chunk.fileName}`;
  }
  return files;
}

/** Inline script that preloads only the saved language's chunk. */
export function preloadScript(files: DictFiles): string {
  return (
    "(function(){try{var f=" +
    JSON.stringify(files) +
    ';var u=f[localStorage.getItem("ai_pref_lang")==="en"?"en":"ar"];' +
    'if(u){var l=document.createElement("link");l.rel="modulepreload";l.href=u;document.head.appendChild(l);}}catch(e){}})();'
  );
}
