import { createContext, useContext } from 'react';

// Gamification shared by pages. Any API response may carry `awards` (XP,
// badges and streaks just earned); notifyAwards() hands them to the
// ProgressProvider, which celebrates them and refreshes the totals.
export const AWARDS_EVENT = 'fitfinder:awards';

// toast: false refreshes the totals without a toast (for screens that
// already show the awards themselves, like the quiz result).
export function notifyAwards(awards, { toast = true } = {}) {
  if (!Array.isArray(awards) || awards.length === 0) return;
  window.dispatchEvent(new CustomEvent(AWARDS_EVENT, { detail: { awards, toast } }));
}

// { progress: null | {...GET /me/progress}, refresh() }
export const ProgressContext = createContext({ progress: null, refresh: () => {} });

export function useProgress() {
  return useContext(ProgressContext);
}

// The user's calendar date (YYYY-MM-DD), so streak days follow their timezone.
export function localDate(date = new Date()) {
  const pad = (n) => String(n).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

// One toast per award, in the order the server sent them.
export function awardToast(award) {
  if (award.type === 'badge') {
    return { text: `Badge unlocked: ${award.label}`, emoji: award.emoji || '🏅' };
  }
  if (award.type === 'streak') {
    return { text: `${award.streak}-day streak! Keep it going.`, emoji: '🔥' };
  }
  // Small gains (an idea like) update the totals quietly.
  if (award.type === 'xp' && award.xp >= 5) {
    return { text: `+${award.xp} XP · ${award.label}`, emoji: '⚡' };
  }
  return null;
}
