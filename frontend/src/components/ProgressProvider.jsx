import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { apiFetch } from '../lib/api';
import { AWARDS_EVENT, ProgressContext, awardToast } from '../lib/progress';
import { useToast } from '../lib/toast';

// XP, streak and badges for the signed-in user. Mount it with key={user}.
export default function ProgressProvider({ user, children }) {
  const [progress, setProgress] = useState(null);
  const { showToast } = useToast();

  const refresh = useCallback(async () => {
    if (!user) return;
    try {
      const response = await apiFetch('/me/progress');
      if (response.ok) setProgress(await response.json());
    } catch {
      // Progress is a nice-to-have: keep the last value if it can't load.
    }
  }, [user]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  // A new day may start while the tab is open; refresh when it comes back.
  useEffect(() => {
    const onVisible = () => {
      if (document.visibilityState === 'visible') refresh();
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => document.removeEventListener('visibilitychange', onVisible);
  }, [refresh]);

  useEffect(() => {
    const onAwards = (event) => {
      const { awards = [], toast = true } = event.detail || {};
      if (toast) {
        awards.forEach((award, index) => {
          const content = awardToast(award);
          if (!content) return;
          window.setTimeout(() => showToast(content.text, { kind: 'award', emoji: content.emoji }), index * 400);
        });
      }
      refresh();
    };
    window.addEventListener(AWARDS_EVENT, onAwards);
    return () => window.removeEventListener(AWARDS_EVENT, onAwards);
  }, [refresh, showToast]);

  const value = useMemo(() => ({ progress, refresh }), [progress, refresh]);
  return <ProgressContext.Provider value={value}>{children}</ProgressContext.Provider>;
}
