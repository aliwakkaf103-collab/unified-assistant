/** localStorage that never throws: blocked storage (private mode, strict cookie settings) or a full quota is a normal
 *  situation, and an exception there used to white-screen the app. Reads give null, writes report whether they stuck. */
export function safeGet(key: string): string | null {
  try {
    return globalThis.localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function safeSet(key: string, value: string): boolean {
  try {
    globalThis.localStorage.setItem(key, value);
    return true;
  } catch {
    return false;
  }
}

export function safeRemove(key: string): void {
  try {
    globalThis.localStorage.removeItem(key);
  } catch {
    /* storage unavailable */
  }
}
