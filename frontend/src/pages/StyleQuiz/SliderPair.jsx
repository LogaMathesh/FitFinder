import React from 'react';
import { DEFAULT_SLIDERS, QUESTIONS_BY_ID } from './questions';

function describe(position, low, high) {
  if (position <= 15) return `Totally ${low.toLowerCase()}`;
  if (position < 45) return `Mostly ${low.toLowerCase()}`;
  if (position <= 55) return 'Right in the middle';
  if (position < 85) return `Mostly ${high.toLowerCase()}`;
  return `Totally ${high.toLowerCase()}`;
}

export default function SliderPair({ step, value, onSlide }) {
  const question = QUESTIONS_BY_ID[step.id];
  const current = { ...DEFAULT_SLIDERS, ...(value || {}) };
  return (
    <div className="quiz-sliders">
      {Object.entries(question.sliders).map(([id, slider]) => {
        const look = step.sliders[id];
        const position = current[id];
        const labelId = `slider-${id}-label`;
        return (
          <div className="quiz-slider" key={id}>
            <div className="quiz-slider-ends" id={labelId}>
              <span><span aria-hidden="true">{look.lowEmoji}</span> {slider.low}</span>
              <span>{slider.high} <span aria-hidden="true">{look.highEmoji}</span></span>
            </div>
            <input
              type="range"
              min="0"
              max="100"
              step="5"
              value={position}
              aria-labelledby={labelId}
              aria-valuetext={describe(position, slider.low, slider.high)}
              onChange={(e) => onSlide(id, Number(e.target.value))}
              style={{ '--fill': `${position}%` }}
            />
            <p className="quiz-slider-value" aria-hidden="true">{describe(position, slider.low, slider.high)}</p>
          </div>
        );
      })}
    </div>
  );
}
