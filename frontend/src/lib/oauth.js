import { useEffect, useRef, useState } from 'react';
import { apiUrl } from './api';

export const OAUTH_ERRORS = {
  account_conflict: 'This Google account conflicts with an existing FitFinder account. Sign in with your username and password.',
  google_auth_failed: 'Google sign-in could not be completed. Please try again.',
  not_configured: 'Google sign-in is not configured yet.',
  server_error: 'Google sign-in failed. Please try again.',
};

// Reads the #oauth_code / #oauth_error fragment the API redirects back with,
// removes it from the address bar, and exchanges the code for a session.
// `onSession` receives the server's JSON ({ user, token, ... }).
export function useOAuthReturn(onSession) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const handledRef = useRef(false);
  const onSessionRef = useRef(onSession);
  onSessionRef.current = onSession;

  useEffect(() => {
    if (handledRef.current) return;
    const fragment = window.location.hash;
    if (!fragment) return;

    const params = new URLSearchParams(fragment.slice(1));
    const code = params.get('oauth_code');
    const oauthError = params.get('oauth_error');
    if (!code && !oauthError) return;
    handledRef.current = true;

    window.history.replaceState(
      window.history.state,
      '',
      `${window.location.pathname}${window.location.search}`,
    );

    if (oauthError) {
      setError(OAUTH_ERRORS[oauthError] || OAUTH_ERRORS.google_auth_failed);
      return;
    }

    setPending(true);
    fetch(apiUrl('/auth/google/exchange'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ code }),
    })
      .then(async (res) => {
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(data.error || 'Google sign-in failed');
        onSessionRef.current(data);
      })
      .catch(() => {
        setError('Google sign-in failed. Please try again.');
        setPending(false);
      });
  }, []);

  return { pending, error };
}

export function startGoogleSignIn(next) {
  window.location.assign(apiUrl(next === 'signup' ? '/auth/google?next=signup' : '/auth/google'));
}
