import React, { useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion, useMotionValue, useTransform, useReducedMotion } from 'framer-motion';
import { Heart, RotateCcw, X } from 'lucide-react';
import { QUESTIONS_BY_ID } from './questions';

const MotionDiv = motion.div;
const SWIPE_DISTANCE = 110;

// A stack of "vibe" cards: drag right / tap ❤️ / → to like, left / ✕ / ← to pass.
export default function SwipeDeck({ step, value = [], onSwipe, onRestart, onDoneChange }) {
  const question = QUESTIONS_BY_ID[step.id];
  const ids = Object.keys(question.options);
  // A returning user (answers already saved) starts on the summary.
  const [index, setIndex] = useState(value.length ? ids.length : 0);
  const [direction, setDirection] = useState(0);
  const reduceMotion = useReducedMotion();
  const done = index >= ids.length;
  const current = ids[index];

  const x = useMotionValue(0);
  const rotate = useTransform(x, [-220, 220], [-16, 16]);
  const likeOpacity = useTransform(x, [20, 110], [0, 1]);
  const passOpacity = useTransform(x, [-110, -20], [1, 0]);

  const swipeRef = useRef(null);
  swipeRef.current = (like) => {
    if (done) return;
    setDirection(like ? 1 : -1);
    onSwipe(current, like);
    setIndex((i) => i + 1);
  };

  useEffect(() => { onDoneChange?.(done); }, [done, onDoneChange]);

  useEffect(() => {
    const onKey = (event) => {
      if (event.target.closest?.('input, textarea, select')) return;
      if (event.key === 'ArrowRight') { event.preventDefault(); swipeRef.current(true); }
      if (event.key === 'ArrowLeft') { event.preventDefault(); swipeRef.current(false); }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  if (done) {
    return (
      <div className="quiz-swipe-summary">
        <p className="quiz-swipe-summary-title">
          {value.length ? `You loved ${value.length} vibe${value.length > 1 ? 's' : ''}:` : 'None of these felt right, and that tells us something too.'}
        </p>
        <div className="quiz-swipe-chosen">
          {value.map((id) => (
            <span key={id} className="quiz-chip" style={{ background: step.options[id].gradient, color: step.options[id].dark ? '#1e293b' : '#fff' }}>
              <span aria-hidden="true">{step.options[id].emoji}</span> {question.options[id].label}
            </span>
          ))}
        </div>
        <button
          type="button"
          className="quiz-link-button"
          onClick={() => { onRestart(); setIndex(0); }}
        >
          <RotateCcw size={15} aria-hidden="true" /> Swipe again
        </button>
      </div>
    );
  }

  const look = step.options[current];
  const next = ids[index + 1] ? step.options[ids[index + 1]] : null;

  return (
    <div className="quiz-swipe">
      <p className="visually-hidden" aria-live="polite">
        Card {index + 1} of {ids.length}: {question.options[current].label}, {look.blurb}
      </p>
      <div className="quiz-swipe-stack">
        {next && (
          <div className="quiz-vibe-card under" style={{ background: next.gradient }} aria-hidden="true" />
        )}
        <AnimatePresence initial={false} custom={direction}>
          <MotionDiv
            key={current}
            className={`quiz-vibe-card${look.dark ? ' dark-text' : ''}`}
            style={{ background: look.gradient, x, rotate }}
            drag={reduceMotion ? false : 'x'}
            dragConstraints={{ left: 0, right: 0 }}
            dragElastic={0.9}
            onDragEnd={(_, info) => {
              if (info.offset.x > SWIPE_DISTANCE) swipeRef.current(true);
              else if (info.offset.x < -SWIPE_DISTANCE) swipeRef.current(false);
            }}
            initial={{ scale: 0.94, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            exit={(dir) => ({ x: dir * 420, opacity: 0, rotate: dir * 20, transition: { duration: reduceMotion ? 0 : 0.28 } })}
            transition={{ duration: reduceMotion ? 0 : 0.2 }}
            aria-hidden="true"
          >
            <motion.span className="quiz-stamp like" style={{ opacity: likeOpacity }}>LOVE</motion.span>
            <motion.span className="quiz-stamp pass" style={{ opacity: passOpacity }}>PASS</motion.span>
            <div className="quiz-vibe-stack">
              {look.stack.map((emoji, i) => <span key={i}>{emoji}</span>)}
            </div>
            <h3>{question.options[current].label}</h3>
            <p>{look.blurb}</p>
            <span className="quiz-vibe-count">{index + 1} / {ids.length}</span>
          </MotionDiv>
        </AnimatePresence>
      </div>
      <div className="quiz-swipe-buttons">
        <button type="button" className="quiz-round pass" onClick={() => swipeRef.current(false)} aria-label={`Pass on ${question.options[current].label}`}>
          <X size={26} strokeWidth={3} />
        </button>
        <button type="button" className="quiz-round like" onClick={() => swipeRef.current(true)} aria-label={`Love ${question.options[current].label}`}>
          <Heart size={26} strokeWidth={3} />
        </button>
      </div>
      <p className="quiz-swipe-hint" aria-hidden="true">Drag the card, tap the buttons, or use ← →</p>
    </div>
  );
}
