/** Account settings once kept the typed password in this browser. Remove it wherever it still is. */
export function purgeStoredPassword(): void {
  try {
    localStorage.removeItem('account_settings');
  } catch {
    /* storage blocked: nothing was stored */
  }
}
