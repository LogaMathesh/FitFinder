import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Helmet } from 'react-helmet-async';
import { LayoutGrid, MessageCircle, Shirt, Sparkles, UploadCloud } from 'lucide-react';
import DailyOutfitCard from '../components/DailyOutfitCard';
import { apiFetch } from '../lib/api';
import { useProgress } from '../lib/progress';
import './Dashboard.css';

const ACTIONS = [
  { to: '/upload', label: 'Upload a piece', hint: 'Grow your closet', icon: UploadCloud },
  { to: '/lookbook', label: 'Build an outfit', hint: 'Mix and match', icon: LayoutGrid },
  { to: '/idea-search', label: 'Find dress ideas', hint: 'Shop by occasion', icon: Sparkles },
  { to: '/idea-search/recreate', label: 'Recreate a look', hint: 'Dress like a character', icon: Shirt },
  { to: '/chatbot', label: 'Ask the stylist', hint: 'Chat about your wardrobe', icon: MessageCircle },
];

function greeting(date = new Date()) {
  const hour = date.getHours();
  if (hour < 12) return 'Good morning';
  if (hour < 17) return 'Good afternoon';
  return 'Good evening';
}

function ProgressCard() {
  const { progress } = useProgress();
  if (!progress) {
    return <div className="dash-card dash-progress-skeleton" aria-hidden="true" />;
  }
  const percent = Math.round((progress.level_xp / progress.xp_per_level) * 100);
  const earned = progress.badges.filter((badge) => badge.earned);
  return (
    <section className="dash-card dash-progress" aria-labelledby="dash-progress-title">
      <h2 id="dash-progress-title" className="visually-hidden">Your progress</h2>
      <div className={`dash-streak${progress.today_done ? ' lit' : ''}`}>
        <span className="dash-flame" aria-hidden="true">🔥</span>
        <div>
          <strong>{progress.streak}-day streak</strong>
          <span>
            {progress.today_done
              ? "Today's done. See you tomorrow!"
              : progress.streak > 0 ? 'Do one stylish thing today to keep it.' : 'Do one stylish thing today to start one.'}
          </span>
        </div>
      </div>
      <div className="dash-level">
        <div className="dash-level-top">
          <strong>Level {progress.level}</strong>
          <span>{progress.level_xp}/{progress.xp_per_level} XP</span>
        </div>
        <div
          className="dash-level-bar"
          role="progressbar"
          aria-label={`Level ${progress.level} progress`}
          aria-valuemin={0}
          aria-valuemax={progress.xp_per_level}
          aria-valuenow={progress.level_xp}
        >
          <span style={{ width: `${percent}%` }} />
        </div>
      </div>
      <div className="dash-badges">
        <span className="dash-badges-emojis" aria-hidden="true">
          {earned.length > 0 ? earned.map((badge) => badge.emoji).join(' ') : '🔒'}
        </span>
        <span>{earned.length} of {progress.badges.length} badges</span>
      </div>
      <Link to="/profile#progress" className="dash-link">See all progress</Link>
    </section>
  );
}

export default function Dashboard({ user, quizSkipped }) {
  const [profile, setProfile] = useState(null);
  const [profileLoaded, setProfileLoaded] = useState(false);

  useEffect(() => {
    let cancelled = false;
    apiFetch('/profile')
      .then((response) => (response.ok ? response.json() : null))
      .catch(() => null)
      .then((data) => {
        if (cancelled) return;
        setProfile(data);
        setProfileLoaded(true);
      });
    return () => { cancelled = true; };
  }, []);

  const dna = profile?.style_dna;

  return (
    <div className="dashboard">
      <Helmet>
        <title>Today | FitFinder</title>
      </Helmet>

      <header className="dash-head">
        <div>
          <p className="dash-kicker">{new Date().toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })}</p>
          <h1>{greeting()}, {user}</h1>
        </div>
        {dna && (
          <Link to="/profile" className="dash-dna" title="Your Style DNA">
            <span aria-hidden="true">{dna.emoji}</span>
            <span>
              <small>Your Style DNA</small>
              {dna.archetype}
            </span>
          </Link>
        )}
      </header>

      {quizSkipped && (
        <div className="quiz-reminder" role="status">
          <span className="quiz-reminder-emoji" aria-hidden="true">🧬</span>
          <div>
            <strong>Finish your Style DNA</strong>
            <p>A few more quick questions and your daily outfits will feel made for you.</p>
          </div>
          <Link to="/onboarding" className="quiz-reminder-btn">Resume quiz</Link>
        </div>
      )}

      <div className="dash-grid">
        <div className="dash-main">
          {profileLoaded
            ? <DailyOutfitCard locationAllowed={profile?.quiz_answers?.use_location === true} />
            : <div className="dash-card dash-ootd-skeleton" aria-hidden="true" />}
        </div>
        <aside className="dash-side">
          <ProgressCard />
          <nav className="dash-card dash-actions" aria-label="Quick actions">
            <ul>
              {ACTIONS.map((action) => {
                const Icon = action.icon;
                return (
                  <li key={action.to}>
                    <Link to={action.to}>
                      <span className="dash-action-icon"><Icon size={18} aria-hidden="true" /></span>
                      <span>
                        <strong>{action.label}</strong>
                        <small>{action.hint}</small>
                      </span>
                    </Link>
                  </li>
                );
              })}
            </ul>
          </nav>
        </aside>
      </div>
    </div>
  );
}
