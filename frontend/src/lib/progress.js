// Gamification hooks shared by pages. Filled in by the progress feature:
// any API response may carry `awards` (XP and badges just earned), and
// notifyAwards() hands them to whoever listens (the ProgressProvider).
export const AWARDS_EVENT = 'fitfinder:awards';

export function notifyAwards(awards) {
  if (!Array.isArray(awards) || awards.length === 0) return;
  window.dispatchEvent(new CustomEvent(AWARDS_EVENT, { detail: awards }));
}
