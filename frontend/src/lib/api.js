import { localDate } from './progress';
export const API_BASE_URL = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '');

const TOKEN_KEY = 'token';
// The username is kept for display only. The server takes identity from the token.
const DISPLAY_NAME_KEY = 'user';
// The signed-in user's style-quiz state: 'pending' | 'skipped' | 'completed'.
// The server is the source of truth; this copy lets the app route at once.
const ONBOARDING_KEY = 'fitfinder_onboarding_status';
const ONBOARDING_STATES = ['pending', 'skipped', 'completed'];

export const UNAUTHORIZED_EVENT = 'fitfinder:unauthorized';
// Set when the server rejects our token, so the login page can say why.
const SESSION_EXPIRED_KEY = 'fitfinder_session_expired';
// Per-user data cached in the browser. All of it is removed on logout.
const PER_USER_PREFIXES = ['fitfinder_chat_history_', 'fitfinder_usage_', 'fitfinder_quiz_draft_'];

export function apiUrl(path) {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  return `${API_BASE_URL}${normalizedPath}`;
}

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function getDisplayName() {
  return localStorage.getItem(DISPLAY_NAME_KEY);
}

export function saveSession({ token, user }) {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(DISPLAY_NAME_KEY, user);
}

export function getOnboardingStatus() {
  const saved = localStorage.getItem(ONBOARDING_KEY);
  return ONBOARDING_STATES.includes(saved) ? saved : 'completed';
}

export function setOnboardingStatus(status) {
  if (ONBOARDING_STATES.includes(status)) localStorage.setItem(ONBOARDING_KEY, status);
}

// Older API responses only said whether onboarding was required.
export function onboardingStatusFrom(data) {
  if (ONBOARDING_STATES.includes(data?.onboarding_status)) return data.onboarding_status;
  return data?.onboarding_required === true ? 'pending' : 'completed';
}

export function clearSession() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(DISPLAY_NAME_KEY);
  localStorage.removeItem(ONBOARDING_KEY);
  // Weather location choice and cached weather belong to the signed-in user too.
  localStorage.removeItem('fitfinder_use_location');
  try {
    sessionStorage.removeItem('fitfinder_weather');
  } catch {
    // ignore
  }
  try {
    const keys = [];
    for (let i = 0; i < localStorage.length; i += 1) keys.push(localStorage.key(i));
    keys
      .filter((key) => key && PER_USER_PREFIXES.some((prefix) => key.startsWith(prefix)))
      .forEach((key) => localStorage.removeItem(key));
  } catch {
    // Storage blocked: nothing cached to remove.
  }
}

export function markSessionExpired() {
  try {
    sessionStorage.setItem(SESSION_EXPIRED_KEY, '1');
  } catch {
    // Not critical: the login page just won't explain the redirect.
  }
}

// True once after the session expired; reading it clears the flag.
export function consumeSessionExpired() {
  try {
    const expired = sessionStorage.getItem(SESSION_EXPIRED_KEY) === '1';
    sessionStorage.removeItem(SESSION_EXPIRED_KEY);
    return expired;
  } catch {
    return false;
  }
}

// Milliseconds until the stored token expires (0 if none or already expired).
export function sessionTimeLeft() {
  const token = getToken();
  return token ? Math.max(0, tokenExpiresAt(token) - Date.now()) : 0;
}

// Reads the expiry from the token payload. This is only a UX shortcut to skip
// requests that would fail anyway; the server is what verifies the token.
function tokenExpiresAt(token) {
  try {
    const payload = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    const { exp } = JSON.parse(atob(payload));
    return typeof exp === 'number' ? exp * 1000 : 0;
  } catch {
    return 0;
  }
}

export function hasValidSession() {
  const token = getToken();
  return Boolean(token) && tokenExpiresAt(token) > Date.now();
}

// fetch() for API routes: adds the bearer token and, on 401, clears the
// session and tells the app to send the user to the login page.
export async function apiFetch(path, options = {}) {
  const headers = new Headers(options.headers || {});
  const token = getToken();
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
    // Streak days follow the user's calendar, not the server's.
    headers.set('X-Client-Date', localDate());
  }

  const response = await fetch(apiUrl(path), { ...options, headers });

  if (response.status === 401 && token) {
    clearSession();
    markSessionExpired();
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
  }
  return response;
}
