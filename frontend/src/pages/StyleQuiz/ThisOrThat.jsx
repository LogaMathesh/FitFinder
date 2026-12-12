import React from 'react';
import { QUESTIONS_BY_ID } from './questions';

// Two big cards with a VS badge. ← / → (or 1 / 2) pick.
export default function ThisOrThat({ step, value, onPick }) {
  const question = QUESTIONS_BY_ID[step.id];
  const [left, right] = Object.keys(question.options);
  const card = (id, side) => {
    const look = step.options[id];
    const selected = value === id;
    return (
      <button
        type="button"
        role="radio"
        aria-checked={selected}
        aria-label={question.options[id].label}
        className={`quiz-duel-card ${side}${selected ? ' selected' : ''}${value && !selected ? ' faded' : ''}`}
        style={{ background: look.gradient }}
        onClick={() => onPick(id)}
      >
        <span className="quiz-duel-emoji" aria-hidden="true">{look.emoji}</span>
        <span className="quiz-duel-label">{question.options[id].label}</span>
        <span className="quiz-duel-hint" aria-hidden="true">{side === 'left' ? '← or 1' : '→ or 2'}</span>
      </button>
    );
  };
  return (
    <div className="quiz-duel" role="radiogroup" aria-label={step.title}>
      {card(left, 'left')}
      <span className="quiz-vs" aria-hidden="true">VS</span>
      {card(right, 'right')}
    </div>
  );
}
