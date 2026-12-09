/**
 * Random per-browser key that scopes the server-side history (D-065). It is not an account
 * and not authentication: it only keeps this browser's saved analyses apart from others.
 * The server stores only its SHA-256. Resetting it detaches this browser from its history.
 */
const KEY = "ppc-history-key";

export function historyClientKey(): string | null {
  try {
    let k = window.localStorage.getItem(KEY);
    if (!k) {
      k = crypto.randomUUID();
      window.localStorage.setItem(KEY, k);
    }
    return k;
  } catch {
    return null;
  }
}

export function resetHistoryClientKey(): void {
  try {
    window.localStorage.removeItem(KEY);
  } catch {
    /* ignore */
  }
}
