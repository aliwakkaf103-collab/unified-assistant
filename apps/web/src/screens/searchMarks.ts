// In-chat search matching that treats Arabic spelling variants as equal:
// diacritics and tatweel are ignored, alef forms (أ إ آ ٱ) match ا, ى matches ي,
// ة matches ه, and Eastern Arabic digits match ASCII digits. Case-insensitive
// for Latin text. Marks are returned as [start, end) offsets into the ORIGINAL
// text so highlighting stays aligned.
const IGNORED = /[\u064B-\u065F\u0670\u0640]/;
const FOLD: Record<string, string> = { "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه" };

function foldChar(ch: string): string {
  if (IGNORED.test(ch)) return "";
  if (FOLD[ch]) return FOLD[ch];
  const code = ch.charCodeAt(0);
  if (code >= 0x0660 && code <= 0x0669) return String(code - 0x0660);
  if (code >= 0x06f0 && code <= 0x06f9) return String(code - 0x06f0);
  return ch.toLowerCase();
}

function fold(text: string): { norm: string; origin: number[] } {
  let norm = "";
  const origin: number[] = [];
  for (let i = 0; i < text.length; i++) {
    const f = foldChar(text[i]);
    for (let k = 0; k < f.length; k++) {
      norm += f[k];
      origin.push(i);
    }
  }
  return { norm, origin };
}

export function findMarks(text: string, query: string): number[][] {
  if (!query) return [];
  const needle = fold(query).norm;
  if (!needle) return [];
  const { norm, origin } = fold(text);
  const marks: number[][] = [];
  let idx = norm.indexOf(needle);
  while (idx !== -1 && marks.length < 100) {
    const start = origin[idx];
    let end = origin[idx + needle.length - 1] + 1;
    // Swallow diacritics that trail the last matched letter so the highlight is whole.
    while (end < text.length && IGNORED.test(text[end])) end++;
    marks.push([start, end]);
    idx = norm.indexOf(needle, idx + needle.length);
  }
  return marks;
}
