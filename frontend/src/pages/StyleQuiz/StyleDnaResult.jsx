import React, { useEffect, useMemo, useRef } from 'react';
import { useReducedMotion } from 'framer-motion';
import { Link } from 'react-router-dom';
import { Camera, Home, Sparkles } from 'lucide-react';
import Fitzy from './Fitzy';

const CONFETTI_COLORS = ['#6366f1', '#ec4899', '#f59e0b', '#22c55e', '#06b6d4', '#a855f7'];

function Confetti() {
  // Fixed pieces (computed once) so re-renders don't reshuffle them.
  const pieces = useMemo(() => Array.from({ length: 42 }, (_, i) => ({
    left: (i * 37) % 100,
    delay: (i % 7) * 0.12,
    duration: 2.2 + (i % 5) * 0.35,
    color: CONFETTI_COLORS[i % CONFETTI_COLORS.length],
    rotate: (i * 47) % 360,
    round: i % 3 === 0,
  })), []);
  return (
    <div className="quiz-confetti" aria-hidden="true">
      {pieces.map((p, i) => (
        <span
          key={i}
          style={{
            left: `${p.left}%`,
            background: p.color,
            animationDelay: `${p.delay}s`,
            animationDuration: `${p.duration}s`,
            borderRadius: p.round ? '50%' : '2px',
            transform: `rotate(${p.rotate}deg)`,
          }}
        />
      ))}
    </div>
  );
}

export default function StyleDnaResult({ dna, awards = [], retake }) {
  const reduceMotion = useReducedMotion();
  const headingRef = useRef(null);
  useEffect(() => { headingRef.current?.focus(); }, []);
  const xp = awards.reduce((sum, award) => sum + (award.xp || 0), 0);
  const badges = awards.filter((award) => award.badge);

  return (
    <section className="quiz-result" aria-labelledby="dna-title">
      {!reduceMotion && <Confetti />}
      <div className="quiz-result-fitzy"><Fitzy mood="party" size={92} /></div>
      <p className="quiz-kicker">Your Style DNA</p>
      <h1 id="dna-title" ref={headingRef} tabIndex={-1}>
        <span aria-hidden="true">{dna.emoji}</span> {dna.archetype}
      </h1>
      <p className="quiz-result-tagline">{dna.tagline}</p>

      <div className="quiz-dna-card">
        {dna.traits.length > 0 && (
          <ul className="quiz-traits" aria-label="Your top style traits">
            {dna.traits.map((trait) => (
              <li key={trait.id}>
                <span className="quiz-trait-name">{trait.label}</span>
                <span className="quiz-trait-bar" aria-hidden="true">
                  <span style={{ width: `${trait.percent}%` }} />
                </span>
                <span className="quiz-trait-percent">{trait.percent}%</span>
              </li>
            ))}
          </ul>
        )}
        <div className="quiz-dna-palette">
          <span>Your palette</span>
          <div aria-hidden="true">
            {dna.palette.map((color, i) => <span key={`${color}-${i}`} style={{ background: color }} />)}
          </div>
        </div>
      </div>

      {(xp > 0 || badges.length > 0) && (
        <div className="quiz-awards" role="status">
          {xp > 0 && <span className="quiz-xp"><Sparkles size={16} aria-hidden="true" /> +{xp} XP</span>}
          {badges.map((award) => (
            <span key={award.badge} className="quiz-badge">
              <span aria-hidden="true">{award.emoji}</span> {award.label}
            </span>
          ))}
        </div>
      )}

      <div className="quiz-result-actions">
        {retake ? (
          <Link to="/profile" className="quiz-primary">Back to profile</Link>
        ) : (
          <>
            <Link to="/upload" className="quiz-primary">
              <Camera size={18} aria-hidden="true" /> Upload your first piece
            </Link>
            <Link to="/" className="quiz-secondary">
              <Home size={18} aria-hidden="true" /> See today's outfit
            </Link>
          </>
        )}
      </div>
    </section>
  );
}
