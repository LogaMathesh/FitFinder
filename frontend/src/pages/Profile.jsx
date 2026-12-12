import React, { useCallback, useState, useEffect } from 'react';
import { Link, useLocation } from 'react-router-dom';
import './Profile.css';
import { apiFetch } from '../lib/api';
import { useProgress } from '../lib/progress';
import { BadgeIndianRupee, RotateCcw, Ruler, Save, Shirt, Sparkles, User } from 'lucide-react';
import { Helmet } from "react-helmet-async";
import { PALETTES, QUESTIONS_BY_ID, STEPS } from './StyleQuiz/questions';

// Quiz answers that can be edited here as chips. The rest (duels, sliders)
// are kept as they are and can be changed by retaking the quiz.
const EDITABLE_TASTE = [
  { id: 'vibes', title: 'Vibes you love' },
  { id: 'palettes', title: 'Colours' },
  { id: 'occasions', title: 'Occasions' },
  { id: 'feel', title: 'How outfits should feel' },
  { id: 'climate', title: 'Usual weather' },
];
const STEP_BY_ID = Object.fromEntries(STEPS.map((step) => [step.id, step]));

function optionEmoji(questionId, optionId) {
  return STEP_BY_ID[questionId]?.options?.[optionId]?.emoji || '';
}

const WEEKDAY = new Intl.DateTimeFormat(undefined, { weekday: 'narrow' });

function ProgressPanel({ progress }) {
  const percent = Math.round((progress.level_xp / progress.xp_per_level) * 100);
  return (
    <section id="progress" className="profile-progress" aria-labelledby="progress-title">
      <div className="profile-progress-top">
        <div>
          <span className="profile-kicker">Your progress</span>
          <h3 id="progress-title">Level {progress.level}</h3>
        </div>
        <div className="profile-progress-stats">
          <div>
            <strong>🔥 {progress.streak}</strong>
            <span>day streak</span>
          </div>
          <div>
            <strong>{progress.best_streak}</strong>
            <span>best streak</span>
          </div>
          <div>
            <strong>{progress.xp}</strong>
            <span>total XP</span>
          </div>
        </div>
      </div>

      <div className="profile-level">
        <div
          className="profile-level-bar"
          role="progressbar"
          aria-label={`Level ${progress.level} progress`}
          aria-valuemin={0}
          aria-valuemax={progress.xp_per_level}
          aria-valuenow={progress.level_xp}
        >
          <span style={{ width: `${percent}%` }} />
        </div>
        <span>{progress.level_xp} / {progress.xp_per_level} XP to level {progress.level + 1}</span>
      </div>

      <ol className="profile-week" aria-label="This week">
        {progress.week.map((day) => {
          const date = new Date(`${day.date}T12:00:00`);
          const name = date.toLocaleDateString(undefined, { weekday: 'long' });
          return (
            <li key={day.date} className={day.active ? 'active' : ''}>
              <span aria-hidden="true">{day.active ? '🔥' : '·'}</span>
              <span aria-hidden="true">{WEEKDAY.format(date)}</span>
              <span className="visually-hidden">{name}: {day.active ? 'active' : 'no activity'}</span>
            </li>
          );
        })}
      </ol>
      {!progress.today_done && (
        <p className="profile-progress-hint">
          Upload a piece, rate an idea or wear an outfit today to {progress.streak > 0 ? 'keep your streak alive' : 'start a streak'}.
        </p>
      )}

      <h4 className="profile-badges-title">Badges</h4>
      <ul className="profile-badges">
        {progress.badges.map((badge) => (
          <li key={badge.id} className={badge.earned ? 'earned' : 'locked'}>
            <span className="profile-badge-emoji" aria-hidden="true">{badge.earned ? badge.emoji : '🔒'}</span>
            <strong>{badge.label}</strong>
            <span>{badge.description}</span>
            <span className="visually-hidden">{badge.earned ? 'Earned' : 'Not earned yet'}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function DnaCard({ dna }) {
  return (
    <div className="profile-dna">
      <span className="profile-kicker">Your Style DNA</span>
      <p className="profile-dna-name">
        <span aria-hidden="true">{dna.emoji}</span> {dna.archetype}
      </p>
      <p className="profile-dna-tagline">{dna.tagline}</p>
      {dna.traits?.length > 0 && (
        <ul className="profile-dna-traits" aria-label="Top style traits">
          {dna.traits.map((trait) => (
            <li key={trait.id}>
              <span>{trait.label}</span>
              <span className="profile-dna-bar" aria-hidden="true">
                <span style={{ width: `${trait.percent}%` }} />
              </span>
              <span>{trait.percent}%</span>
            </li>
          ))}
        </ul>
      )}
      {dna.palette?.length > 0 && (
        <div className="profile-dna-palette" aria-hidden="true">
          {dna.palette.map((color, i) => <span key={`${color}-${i}`} style={{ background: color }} />)}
        </div>
      )}
    </div>
  );
}

export default function Profile({ username, quizSkipped }) {
  const [profile, setProfile] = useState({
    gender: '',
    budget_level: '',
    sizes: '',
    style_preferences: '',
  });
  const [answers, setAnswers] = useState({});
  const [dna, setDna] = useState(null);
  const [tasteDirty, setTasteDirty] = useState(false);
  const [loading, setLoading] = useState(false);
  const [loadState, setLoadState] = useState('loading'); // loading | ready | error
  const [message, setMessage] = useState(null); // { kind, text }
  const { progress } = useProgress();
  const location = useLocation();

  // The header's streak chip links to #progress; scroll there once it renders.
  useEffect(() => {
    if (location.hash === '#progress' && progress) {
      document.getElementById('progress')?.scrollIntoView({ block: 'start' });
    }
  }, [location.hash, progress]);

  const fetchProfile = useCallback(async () => {
    setLoadState('loading');
    try {
      const response = await apiFetch('/profile');
      if (!response.ok) throw new Error('profile');
      const data = await response.json();
      setProfile({
        gender: data.gender || '',
        budget_level: data.budget_level || '',
        sizes: data.sizes || '',
        style_preferences: data.style_preferences || '',
      });
      setAnswers(data.quiz_answers || {});
      setDna(data.style_dna || null);
      setTasteDirty(false);
      setLoadState('ready');
    } catch {
      setLoadState('error');
    }
  }, []);

  useEffect(() => {
    if (username) fetchProfile();
  }, [username, fetchProfile]);

  const handleChange = (e) => {
    setProfile({
      ...profile,
      [e.target.name]: e.target.value
    });
  };

  const toggleTaste = (questionId, optionId) => {
    const question = QUESTIONS_BY_ID[questionId];
    setAnswers((current) => {
      if (question.type !== 'multi') {
        const next = { ...current };
        if (current[questionId] === optionId) delete next[questionId];
        else next[questionId] = optionId;
        return next;
      }
      const selected = current[questionId] || [];
      let next;
      if (selected.includes(optionId)) next = selected.filter((id) => id !== optionId);
      else if (selected.length < (question.max || Infinity)) next = [...selected, optionId];
      else return current;
      return { ...current, [questionId]: next };
    });
    setTasteDirty(true);
  };

  const handleSave = async (e) => {
    e.preventDefault();
    // Never save before the stored profile has loaded: that would overwrite it with blanks.
    if (loadState !== 'ready') return;
    setLoading(true);
    setMessage(null);

    try {
      // Taste first: the quiz also fills gender and budget, and the explicit
      // fields below should win over it.
      if (tasteDirty) {
        const quizResponse = await apiFetch('/profile/quiz', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ answers, complete: false }),
        });
        const quizData = await quizResponse.json().catch(() => ({}));
        if (!quizResponse.ok) {
          setMessage({ kind: 'error', text: quizData.error || "Couldn't save your style. Please try again." });
          return;
        }
        setDna(quizData.style_dna || null);
        setAnswers(quizData.quiz_answers || answers);
        setTasteDirty(false);
      }

      const response = await apiFetch('/profile', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          gender: profile.gender,
          budget_level: profile.budget_level,
          sizes: profile.sizes,
          style_preferences: profile.style_preferences,
        }),
      });
      const data = await response.json().catch(() => ({}));
      if (response.ok) {
        setMessage({ kind: 'success', text: 'Profile saved.' });
      } else {
        setMessage({ kind: 'error', text: data.error || "Couldn't save your profile. Please try again." });
      }
    } catch {
      setMessage({ kind: 'error', text: "Can't reach the server. Check your connection and try again." });
    } finally {
      setLoading(false);
    }
  };

  const hasQuiz = Boolean(dna) && Object.keys(answers).length > 0;

  return (
    <div className="profile-container">
      <Helmet>
        <title>User Profile | FitFinder</title>
        <meta
          name="description"
          content="Manage your fashion preferences, sizes, style choices, and personalized outfit recommendations."
        />
      </Helmet>

      {quizSkipped && (
        <div className="quiz-reminder" role="status">
          <span className="quiz-reminder-emoji" aria-hidden="true">🧬</span>
          <div>
            <strong>Finish your Style DNA</strong>
            <p>Two minutes of quick questions makes every suggestion more you.</p>
          </div>
          <Link to="/onboarding" className="quiz-reminder-btn">Resume quiz</Link>
        </div>
      )}

      <section className="profile-card">
        <aside className="profile-summary">
          <div className="profile-avatar">
            <User size={30} />
          </div>
          <span className="profile-kicker">Shopping profile</span>
          <h2>{username}</h2>
          <p>Keep your style, fit, and budget updated so recommendations feel more personal.</p>

          <div className="profile-meta">
            <div>
              <Shirt size={17} />
              <span>{profile.gender || 'Gender not set'}</span>
            </div>
            <div>
              <BadgeIndianRupee size={17} />
              <span>{profile.budget_level || 'Budget not set'}</span>
            </div>
            <div>
              <Ruler size={17} />
              <span>{profile.sizes || 'Sizes not set'}</span>
            </div>
            <div>
              <Sparkles size={17} />
              <span>{profile.style_preferences || 'Style not set'}</span>
            </div>
          </div>

          {dna && <DnaCard dna={dna} />}
          <Link to="/onboarding" className="profile-retake">
            <RotateCcw size={16} aria-hidden="true" />
            {hasQuiz ? 'Retake the style quiz' : 'Take the style quiz'}
          </Link>
        </aside>

        <form onSubmit={handleSave} className="profile-form">
          <div className="profile-form-header">
            <div>
              <span className="profile-kicker">Preferences</span>
              <h3>Style settings</h3>
            </div>
            {message && (
              <div className={`profile-message ${message.kind}`} role={message.kind === 'error' ? 'alert' : 'status'}>
                {message.text}
              </div>
            )}
          </div>

          {loadState === 'error' && (
            <div className="profile-message error" role="alert">
              We couldn't load your profile.{' '}
              <button type="button" className="profile-retry" onClick={fetchProfile}>Try again</button>
            </div>
          )}

          <fieldset className="form-grid" disabled={loadState !== 'ready'}>
            <div className="form-group">
              <label htmlFor="profile-gender">Shopping for</label>
              <select id="profile-gender" name="gender" value={profile.gender} onChange={handleChange}>
                <option value="">Not set</option>
                <option value="Female">Womenswear</option>
                <option value="Male">Menswear</option>
                <option value="Unisex">Both</option>
              </select>
            </div>

            <div className="form-group">
              <label htmlFor="profile-budget">Budget level</label>
              <select id="profile-budget" name="budget_level" value={profile.budget_level} onChange={handleChange}>
                <option value="">Select budget</option>
                <option value="Budget-friendly (Under ₹1500)">Budget-friendly (Under ₹1500)</option>
                <option value="Mid-range (₹1500 - ₹4000)">Mid-range (₹1500 - ₹4000)</option>
                <option value="Premium (₹4000 - ₹10000)">Premium (₹4000 - ₹10000)</option>
                <option value="Luxury (Above ₹10000)">Luxury (Above ₹10000)</option>
              </select>
            </div>

            <div className="form-group">
              <label htmlFor="profile-sizes">Sizes</label>
              <input
                id="profile-sizes"
                maxLength={500}
                type="text"
                name="sizes"
                value={profile.sizes}
                onChange={handleChange}
                placeholder="M, 32, US 8"
              />
            </div>

            <div className="form-group">
              <label htmlFor="profile-style">Style notes</label>
              <input
                id="profile-style"
                maxLength={500}
                type="text"
                name="style_preferences"
                value={profile.style_preferences}
                onChange={handleChange}
                placeholder="Minimal, formal, streetwear"
              />
            </div>
          </fieldset>

          {hasQuiz ? (
            <div className="profile-preference-groups">
              <div className="profile-preference-intro">
                <span className="profile-kicker">Your taste</span>
                <p>Fine-tune your quiz answers. Your Style DNA updates when you save.</p>
              </div>
              {EDITABLE_TASTE.map(({ id, title }) => {
                const question = QUESTIONS_BY_ID[id];
                if (!question) return null;
                const isMulti = question.type === 'multi';
                const value = answers[id];
                const selected = isMulti ? (value || []) : (value ? [value] : []);
                return (
                  <fieldset className="profile-preference-group" key={id} disabled={loadState !== 'ready'}>
                    <legend>{title}</legend>
                    <p>{isMulti ? `Pick up to ${question.max}.` : 'Pick one.'}</p>
                    <div className="profile-preference-options">
                      {Object.entries(question.options).map(([optionId, option]) => {
                        const isSelected = selected.includes(optionId);
                        const isAtLimit = isMulti && selected.length >= question.max && !isSelected;
                        const swatches = id === 'palettes' ? PALETTES[optionId]?.colors : null;
                        return (
                          <button
                            key={optionId}
                            type="button"
                            className={`profile-preference-option${isSelected ? ' selected' : ''}`}
                            onClick={() => toggleTaste(id, optionId)}
                            aria-pressed={isSelected}
                            disabled={isAtLimit}
                          >
                            {swatches ? (
                              <span className="profile-swatches" aria-hidden="true">
                                {swatches.slice(0, 3).map((color) => <span key={color} style={{ background: color }} />)}
                              </span>
                            ) : (
                              optionEmoji(id, optionId) && <span aria-hidden="true">{optionEmoji(id, optionId)} </span>
                            )}
                            {option.label}
                          </button>
                        );
                      })}
                    </div>
                  </fieldset>
                );
              })}
            </div>
          ) : loadState === 'ready' && (
            <div className="profile-quiz-cta">
              <span aria-hidden="true">🧬</span>
              <div>
                <strong>Discover your Style DNA</strong>
                <p>Answer a few quick, playful questions and we'll tune every suggestion to your taste.</p>
              </div>
              <Link to="/onboarding" className="quiz-reminder-btn">Start the quiz</Link>
            </div>
          )}

          <button type="submit" disabled={loading || loadState !== 'ready'} className="profile-btn">
            <Save size={18} />
            {loading ? 'Saving...' : 'Save profile'}
          </button>
        </form>
      </section>

      {progress && <ProgressPanel progress={progress} />}
    </div>
  );
}
