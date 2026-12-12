import React from 'react';
import { Check } from 'lucide-react';
import { QUESTIONS_BY_ID } from './questions';

// Big single-choice cards (who you shop for, budget, weather). Keys 1-9 pick.
export default function ChoiceCards({ step, value, onPick }) {
  const question = QUESTIONS_BY_ID[step.id];
  const ids = Object.keys(question.options);
  return (
    <div className={`quiz-cards quiz-cards-${ids.length}`} role="radiogroup" aria-label={step.title}>
      {ids.map((id, index) => {
        const selected = value === id;
        const look = step.options[id] || {};
        return (
          <button
            key={id}
            type="button"
            role="radio"
            aria-checked={selected}
            aria-label={[question.options[id].label, look.detail].filter(Boolean).join(', ')}
            className={`quiz-card${selected ? ' selected' : ''}`}
            onClick={() => onPick(id)}
          >
            <span className="quiz-key" aria-hidden="true">{index + 1}</span>
            <span className="quiz-card-emoji" aria-hidden="true">{look.emoji}</span>
            <span className="quiz-card-label">{question.options[id].label}</span>
            {look.detail && <span className="quiz-card-detail">{look.detail}</span>}
            {selected && <span className="quiz-card-check" aria-hidden="true"><Check size={14} strokeWidth={3} /></span>}
          </button>
        );
      })}
    </div>
  );
}
