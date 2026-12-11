import React from 'react';
import { Check } from 'lucide-react';
import { QUESTIONS_BY_ID } from './questions';

// Emoji tiles; pick several (up to the question's max).
export default function TileMulti({ step, value = [], onPick, shakeId }) {
  const question = QUESTIONS_BY_ID[step.id];
  const ids = Object.keys(question.options);
  const atMax = value.length >= question.max;
  return (
    <>
      <div className="quiz-tiles" role="group" aria-label={step.title}>
        {ids.map((id, index) => {
          const selected = value.includes(id);
          return (
            <button
              key={id}
              type="button"
              aria-pressed={selected}
              className={`quiz-tile${selected ? ' selected' : ''}${shakeId === id ? ' shake' : ''}${atMax && !selected ? ' dimmed' : ''}`}
              onClick={() => onPick(id)}
            >
              {index < 9 && <span className="quiz-key" aria-hidden="true">{index + 1}</span>}
              <span className="quiz-tile-emoji" aria-hidden="true">{step.options[id].emoji}</span>
              <span className="quiz-tile-label">{question.options[id].label}</span>
              <span className="quiz-tile-check" aria-hidden="true">{selected && <Check size={13} strokeWidth={3} />}</span>
            </button>
          );
        })}
      </div>
      <p className="quiz-counter" aria-live="polite">
        {value.length} of {question.max} picked
      </p>
    </>
  );
}
