// Digit helpers shared by the app shell and screens. Kept out of CoreScreens so
// the shell does not pull that whole screen module into the first bundle.
export function localizeDigits(n: number, lang: string): string {
  void lang; // Western digits everywhere (product decision).
  return String(n);
}

// Same conversion for strings that are already formatted ("09:41"),
// where round-tripping through Number would drop the zero padding.
export function localizeDigitsText(text: string, lang: string): string {
  void lang;
  return text;
}
