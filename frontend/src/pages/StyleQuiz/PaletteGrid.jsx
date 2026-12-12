import React from 'react';
import { Check } from 'lucide-react';
import { PALETTES, QUESTIONS_BY_ID } from './questions';

// Colour palettes drawn as swatch strips; pick up to 3.
export default function PaletteGrid({ step, value = [], onPick, shakeId }) {
  const question = QUESTIONS_BY_ID[step.id];
  const ids = Object.keys(question.options);
  return (
    <>
      <div className="quiz-palettes" role="group" aria-label={step.title}>
        {ids.map((id, index) => {
          const selected = value.includes(id);
          return (
            <button
              key={id}
              type="button"
              aria-pressed={selected}
              className={`quiz-palette${selected ? ' selected' : ''}${shakeId === id ? ' shake' : ''}`}
              onClick={() => onPick(id)}
            >
              <span className="quiz-key" aria-hidden="true">{index + 1}</span>
              <span className="quiz-swatches" aria-hidden="true">
                {PALETTES[id].colors.map((color) => <span key={color} style={{ background: color }} />)}
              </span>
              <span className="quiz-palette-label">
                {question.options[id].label}
                {selected && <Check size={15} strokeWidth={3} aria-hidden="true" />}
              </span>
            </button>
          );
        })}
      </div>
      <p className="quiz-counter" aria-live="polite">{value.length} of {question.max} picked</p>
    </>
  );
}
