import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { Helmet } from 'react-helmet-async';
import { useNavigate } from 'react-router-dom';
import { ArrowLeft, ArrowRight, MapPin, X } from 'lucide-react';
import { apiFetch } from '../../lib/api';
import { notifyAwards } from '../../lib/progress';
import Fitzy from './Fitzy';
import ChoiceCards from './ChoiceCards';
import ThisOrThat from './ThisOrThat';
import SwipeDeck from './SwipeDeck';
import PaletteGrid from './PaletteGrid';
import TileMulti from './TileMulti';
import SliderPair from './SliderPair';
import StyleDnaResult from './StyleDnaResult';
import { DEFAULT_SLIDERS, QUESTIONS_BY_ID, STEPS, isAnswered } from './questions';
import './StyleQuiz.css';

const MotionDiv = motion.div;
const CHEERS = ['Nice!', 'Good pick!', 'Ooh, yes.', 'Noted! ✍️', 'Love that.', 'Great taste!'];
const MIN_DECODE_MS = 1400;

function draftKey(username) {
  return `fitfinder_quiz_draft_${username}`;
}

function readDraft(username) {
  try {
    const draft = JSON.parse(localStorage.getItem(draftKey(username)));
    return draft && typeof draft.answers === 'object' ? draft : null;
  } catch {
    return null;
  }
}

// Answers the server accepts: drop anything this version of the quiz doesn't know.
function cleanAnswers(answers) {
  return Object.fromEntries(Object.entries(answers).filter(([id, value]) => (
    QUESTIONS_BY_ID[id] && value !== undefined && value !== null
  )));
}

export default function StyleQuiz({ username, onboardingStatus, onStatusChange }) {
  const navigate = useNavigate();
  const reduceMotion = useReducedMotion();
  const retake = onboardingStatus === 'completed';
  const initialDraft = useMemo(() => readDraft(username), [username]);

  // index 0 is the welcome screen; 1..STEPS.length are questions.
  const [index, setIndex] = useState(initialDraft?.index ?? 0);
  const [answers, setAnswers] = useState(initialDraft?.answers ?? {});
  const [phase, setPhase] = useState('quiz'); // quiz | saving | result
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [reaction, setReaction] = useState(null); // { text, mood }
  const [shakeId, setShakeId] = useState(null);
  const [deckDone, setDeckDone] = useState(false);
  const [exiting, setExiting] = useState(false);
  const advanceTimer = useRef(null);
  const headingRef = useRef(null);

  const step = index > 0 ? STEPS[index - 1] : null;
  const question = step ? QUESTIONS_BY_ID[step.id] : null;
  const value = step ? answers[step.id] : undefined;

  // Retaking the quiz starts from the saved answers.
  useEffect(() => {
    if (initialDraft) return undefined;
    let cancelled = false;
    apiFetch('/profile')
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!cancelled && data?.quiz_answers && Object.keys(data.quiz_answers).length) {
          setAnswers((current) => (Object.keys(current).length ? current : data.quiz_answers));
        }
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [initialDraft]);

  // Keep a draft so closing the tab never loses progress.
  useEffect(() => {
    if (phase !== 'quiz') return;
    try {
      localStorage.setItem(draftKey(username), JSON.stringify({ index, answers }));
    } catch {
      // Storage full or blocked: the quiz still works, it just can't resume.
    }
  }, [username, index, answers, phase]);

  useEffect(() => () => window.clearTimeout(advanceTimer.current), []);

  // Move focus to the new question so screen readers announce it.
  useEffect(() => {
    if (phase === 'quiz') headingRef.current?.focus({ preventScroll: true });
  }, [index, phase]);

  const goTo = useCallback((next) => {
    window.clearTimeout(advanceTimer.current);
    setReaction(null);
    setShakeId(null);
    setDeckDone(false);
    setIndex(Math.max(0, Math.min(STEPS.length, next)));
  }, []);

  const submit = useCallback(async () => {
    setPhase('saving');
    setError('');
    const started = Date.now();
    try {
      const res = await apiFetch('/profile/quiz', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ answers: cleanAnswers(answers), complete: true }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || "Couldn't save your answers.");
      const wait = reduceMotion ? 0 : Math.max(0, MIN_DECODE_MS - (Date.now() - started));
      window.setTimeout(() => {
        try { localStorage.removeItem(draftKey(username)); } catch { /* ignore */ }
        setResult(data);
        setPhase('result');
        onStatusChange('completed');
        notifyAwards(data.awards, { toast: false });
      }, wait);
    } catch (err) {
      setPhase('quiz');
      setError(err.message || "Couldn't save your answers. Please try again.");
    }
  }, [answers, onStatusChange, reduceMotion, username]);

  const next = useCallback(() => {
    if (index >= STEPS.length) submit();
    else goTo(index + 1);
  }, [index, goTo, submit]);

  const react = useCallback((text, mood = 'wow') => {
    setReaction({ text, mood, key: Date.now() });
  }, []);

  const pick = useCallback((optionId) => {
    if (!step || !question) return;
    if (question.type === 'single' || question.type === 'duel') {
      setAnswers((current) => ({ ...current, [step.id]: optionId }));
      react(step.options?.[optionId]?.reaction || CHEERS[Math.floor(Math.random() * CHEERS.length)]);
      if (step.autoAdvance !== false) {
        window.clearTimeout(advanceTimer.current);
        advanceTimer.current = window.setTimeout(() => goTo(index + 1), reduceMotion ? 350 : 750);
      }
      return;
    }
    if (question.type === 'multi') {
      const selected = answers[step.id] || [];
      if (selected.includes(optionId)) {
        setAnswers((current) => ({ ...current, [step.id]: selected.filter((id) => id !== optionId) }));
        setReaction(null);
        return;
      }
      if (selected.length >= question.max) {
        setShakeId(optionId);
        window.setTimeout(() => setShakeId(null), 450);
        react(`Max ${question.max} picks! Tap one to swap it out.`, 'think');
        return;
      }
      setAnswers((current) => ({ ...current, [step.id]: [...selected, optionId] }));
      react(CHEERS[(selected.length + index) % CHEERS.length]);
    }
  }, [step, question, answers, index, goTo, react, reduceMotion]);

  const swipe = useCallback((optionId, liked) => {
    setAnswers((current) => {
      const selected = (current.vibes || []).filter((id) => id !== optionId);
      return { ...current, vibes: liked ? [...selected, optionId] : selected };
    });
    if (liked) react('Into it! ❤️');
  }, [react]);

  const slide = useCallback((sliderId, position) => {
    setAnswers((current) => ({
      ...current,
      fit_sliders: { ...DEFAULT_SLIDERS, ...(current.fit_sliders || {}), [sliderId]: position },
    }));
  }, []);

  const skipQuestion = () => {
    if (step) {
      setAnswers((current) => {
        const copy = { ...current };
        delete copy[step.id];
        return copy;
      });
    }
    next();
  };

  // "Finish later": keep the draft, save what we have, and stop routing here.
  const finishLater = async () => {
    if (retake) {
      navigate('/profile');
      return;
    }
    setExiting(true);
    try {
      if (Object.keys(cleanAnswers(answers)).length) {
        await apiFetch('/profile/quiz', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ answers: cleanAnswers(answers), complete: false }),
        });
      }
      const res = await apiFetch('/profile/quiz/skip', { method: 'POST' });
      const data = await res.json().catch(() => ({}));
      onStatusChange(data.onboarding_status || 'skipped');
    } catch {
      onStatusChange('skipped');
    }
    navigate('/', { replace: true });
  };

  // Keyboard: 1-9 pick, Enter continues, ← → pick in duels (the deck handles its own).
  useEffect(() => {
    if (phase !== 'quiz') return undefined;
    const onKey = (event) => {
      if (event.target.closest?.('input, textarea, select') || event.metaKey || event.ctrlKey || event.altKey) return;
      if (event.key === 'Enter' && event.target.tagName !== 'BUTTON' && event.target.tagName !== 'A') {
        event.preventDefault();
        if (!step || canContinue) next();
        return;
      }
      if (!step || !question?.options || step.layout === 'swipe') return;
      const ids = Object.keys(question.options);
      if (step.layout === 'duel' && (event.key === 'ArrowLeft' || event.key === 'ArrowRight')) {
        event.preventDefault();
        pick(ids[event.key === 'ArrowLeft' ? 0 : 1]);
        return;
      }
      const number = Number(event.key);
      if (Number.isInteger(number) && number >= 1 && number <= ids.length) {
        event.preventDefault();
        pick(ids[number - 1]);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  });

  const answered = step ? isAnswered(step, value) : true;
  const canContinue = !step
    || answered
    || step.layout === 'sliders'
    || (step.layout === 'swipe' && deckDone);
  const progress = Math.round((index / (STEPS.length + 1)) * 100);
  const isLast = index === STEPS.length;

  if (phase === 'result' && result) {
    return (
      <div className="quiz-shell">
        <Helmet><title>Your Style DNA | FitFinder</title></Helmet>
        <StyleDnaResult dna={result.style_dna} awards={result.awards} retake={retake} />
      </div>
    );
  }

  if (phase === 'saving') {
    return (
      <div className="quiz-shell">
        <div className="quiz-decoding" role="status">
          <div className="quiz-decoding-fitzy"><Fitzy mood="think" size={96} /></div>
          <h1>Decoding your Style DNA…</h1>
          <div className="quiz-helix" aria-hidden="true">
            {Array.from({ length: 10 }, (_, i) => <span key={i} style={{ animationDelay: `${i * 0.08}s` }} />)}
          </div>
        </div>
      </div>
    );
  }

  const slideMotion = reduceMotion
    ? { initial: { opacity: 0 }, animate: { opacity: 1 }, exit: { opacity: 0 } }
    : { initial: { opacity: 0, x: 40 }, animate: { opacity: 1, x: 0 }, exit: { opacity: 0, x: -40 } };

  return (
    <div className="quiz-shell">
      <Helmet><title>Style quiz | FitFinder</title></Helmet>
      <section className="quiz" aria-label="Style quiz">
        <header className="quiz-top">
          <button
            type="button"
            className="quiz-icon-button"
            onClick={finishLater}
            disabled={exiting}
            aria-label={retake ? 'Close the quiz' : 'Save and finish later'}
            title={retake ? 'Close' : 'Save & finish later'}
          >
            <X size={22} />
          </button>
          <div
            className="quiz-progress"
            role="progressbar"
            aria-label="Quiz progress"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={progress}
            aria-valuetext={step ? `Question ${index} of ${STEPS.length}` : 'Welcome'}
          >
            <span style={{ width: `${Math.max(progress, 4)}%` }} />
          </div>
          <span className="quiz-step-count" aria-hidden="true">{index}/{STEPS.length}</span>
        </header>

        <div className="quiz-stage">
          <AnimatePresence mode="wait" initial={false}>
            <MotionDiv
              key={step ? step.id : 'welcome'}
              className="quiz-step"
              {...slideMotion}
              transition={{ duration: reduceMotion ? 0.12 : 0.25, ease: 'easeOut' }}
            >
              <div className="quiz-fitzy-row">
                <Fitzy mood={reaction ? reaction.mood : step ? 'happy' : 'party'} />
                <p className="quiz-bubble">
                  {step
                    ? step.fitzy
                    : retake
                      ? 'Back for a remix? Your answers are filled in, so change anything you like.'
                      : "Hi, I'm Fitzy! Answer a few quick questions and I'll decode your Style DNA."}
                </p>
              </div>

              {step ? (
                <>
                  <p className="quiz-kicker">{step.kicker}</p>
                  <h1 ref={headingRef} tabIndex={-1} className="quiz-title">{step.title}</h1>
                  {step.subtitle && <p className="quiz-subtitle">{step.subtitle}</p>}

                  {step.layout === 'cards' && <ChoiceCards step={step} value={value} onPick={pick} />}
                  {step.layout === 'duel' && <ThisOrThat step={step} value={value} onPick={pick} />}
                  {step.layout === 'swipe' && (
                    <SwipeDeck
                      step={step}
                      value={value}
                      onSwipe={swipe}
                      onRestart={() => setAnswers((current) => ({ ...current, vibes: [] }))}
                      onDoneChange={setDeckDone}
                    />
                  )}
                  {step.layout === 'palettes' && <PaletteGrid step={step} value={value} onPick={pick} shakeId={shakeId} />}
                  {step.layout === 'tiles' && <TileMulti step={step} value={value} onPick={pick} shakeId={shakeId} />}
                  {step.layout === 'sliders' && <SliderPair step={step} value={value} onSlide={slide} />}

                  {step.id === 'climate' && (
                    <label className="quiz-toggle">
                      <input
                        type="checkbox"
                        checked={answers.use_location === true}
                        onChange={(e) => setAnswers((current) => ({ ...current, use_location: e.target.checked }))}
                      />
                      <span className="quiz-toggle-track" aria-hidden="true"><span /></span>
                      <span>
                        <MapPin size={15} aria-hidden="true" /> Use my location for live weather
                        <small>Your browser will ask first. We never store where you are.</small>
                      </span>
                    </label>
                  )}
                </>
              ) : (
                <div className="quiz-welcome">
                  <h1 ref={headingRef} tabIndex={-1} className="quiz-title">
                    {retake ? 'Remix your Style DNA' : "Let's decode your Style DNA"}
                  </h1>
                  <ul className="quiz-welcome-list">
                    <li><span aria-hidden="true">⚡</span> {STEPS.length} quick questions, about 2 minutes</li>
                    <li><span aria-hidden="true">👆</span> Tap, swipe, slide. No typing.</li>
                    <li><span aria-hidden="true">🎁</span> Unlock your Style DNA and +50 XP</li>
                  </ul>
                </div>
              )}
            </MotionDiv>
          </AnimatePresence>
        </div>

        <footer className={`quiz-footer${reaction ? ' reacting' : ''}`}>
          <div className="quiz-reaction" aria-live="polite">
            {reaction && <span key={reaction.key} className="quiz-reaction-text">{reaction.text}</span>}
            {error && <span className="quiz-error" role="alert">{error}</span>}
          </div>
          <div className="quiz-footer-buttons">
            {index > 0 && (
              <button type="button" className="quiz-ghost" onClick={() => goTo(index - 1)} aria-label="Previous question">
                <ArrowLeft size={18} />
              </button>
            )}
            {step && !answered && step.layout !== 'sliders' && !(step.layout === 'swipe' && deckDone) && (
              <button type="button" className="quiz-ghost" onClick={skipQuestion}>Skip</button>
            )}
            <button
              type="button"
              className="quiz-continue"
              onClick={next}
              disabled={!canContinue}
            >
              {!step ? (retake ? 'Start remix' : "Let's go") : isLast ? 'Reveal my Style DNA' : 'Continue'}
              <ArrowRight size={18} aria-hidden="true" />
            </button>
          </div>
        </footer>
      </section>
    </div>
  );
}
