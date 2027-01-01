import type { TFunction } from 'i18next';

const MESSAGES: Record<string, string> = {
  'auth/popup-blocked': 'auth.googlePopupBlocked',
  'auth/web-storage-unsupported': 'auth.googleBrowser',
  'auth/operation-not-supported-in-this-environment': 'auth.googleBrowser',
  'auth/network-request-failed': 'auth.googleNetwork',
};

/**
 * Why "Continue with Google" failed, in words the person can act on. The Firebase code is kept on the end, so a
 * screenshot of the message is enough to find the cause. Returns '' when the person closed the window themselves.
 */
export function googleSignInError(err: any, t: TFunction): string {
  const code: string = err?.code || '';
  if (code === 'auth/popup-closed-by-user' || code === 'auth/cancelled-popup-request') return '';
  if (err?.response?.data?.error) return err.response.data.error;
  const message = t(MESSAGES[code] ?? 'auth.errorGoogle');
  // Only Firebase codes are shown: a request that never reached the server has its own kind of code.
  return code.startsWith('auth/') ? `${message} (${code})` : message;
}
