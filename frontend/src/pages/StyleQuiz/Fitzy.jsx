import React from 'react';

// Fitzy, FitFinder's coat-hanger guide. Pure SVG, so it costs no downloads.
// mood: 'happy' | 'wow' | 'think' | 'party'
export default function Fitzy({ mood = 'happy', size = 76 }) {
  const eyes = mood === 'wow'
    ? (
      <>
        <circle cx="38" cy="62" r="5.5" fill="#1e1b4b" />
        <circle cx="62" cy="62" r="5.5" fill="#1e1b4b" />
        <circle cx="40" cy="60" r="1.8" fill="#fff" />
        <circle cx="64" cy="60" r="1.8" fill="#fff" />
      </>
    )
    : mood === 'party'
      ? (
        <>
          <path d="M32 63 q6 -7 12 0" stroke="#1e1b4b" strokeWidth="3.5" fill="none" strokeLinecap="round" />
          <path d="M56 63 q6 -7 12 0" stroke="#1e1b4b" strokeWidth="3.5" fill="none" strokeLinecap="round" />
        </>
      )
      : (
        <>
          <circle cx="38" cy="62" r="4.5" fill="#1e1b4b" />
          <circle cx="62" cy="62" r="4.5" fill="#1e1b4b" />
          <circle cx="39.5" cy="60.5" r="1.4" fill="#fff" />
          <circle cx="63.5" cy="60.5" r="1.4" fill="#fff" />
        </>
      );

  const mouth = {
    happy: <path d="M42 72 q8 8 16 0" stroke="#1e1b4b" strokeWidth="3.5" fill="none" strokeLinecap="round" />,
    wow: <ellipse cx="50" cy="75" rx="5" ry="6" fill="#1e1b4b" />,
    think: <path d="M43 75 h14" stroke="#1e1b4b" strokeWidth="3.5" strokeLinecap="round" />,
    party: <path d="M40 70 q10 13 20 0 z" fill="#1e1b4b" />,
  }[mood] || null;

  return (
    <svg
      className={`fitzy fitzy-${mood}`}
      width={size}
      height={size}
      viewBox="0 0 100 100"
      aria-hidden="true"
      focusable="false"
    >
      {/* hook */}
      <path d="M50 26 v-6 a8 8 0 1 1 8 -8" stroke="#64748b" strokeWidth="4.5" fill="none" strokeLinecap="round" />
      {/* hanger body */}
      <path
        d="M50 26 L10 58 q-6 5 0 9 q4 3 10 3 h60 q6 0 10 -3 q6 -4 0 -9 Z"
        fill="url(#fitzyBody)"
        stroke="#4338ca"
        strokeWidth="3"
        strokeLinejoin="round"
      />
      {/* cheeks */}
      <circle cx="28" cy="67" r="4.5" fill="#f9a8d4" opacity="0.85" />
      <circle cx="72" cy="67" r="4.5" fill="#f9a8d4" opacity="0.85" />
      {eyes}
      {mouth}
      {mood === 'party' && (
        <>
          <path d="M14 24 l4 -8 l4 8 z" fill="#f59e0b" />
          <circle cx="86" cy="20" r="3" fill="#22c55e" />
          <circle cx="80" cy="34" r="2.4" fill="#ec4899" />
        </>
      )}
      <defs>
        <linearGradient id="fitzyBody" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#a5b4fc" />
          <stop offset="1" stopColor="#c4b5fd" />
        </linearGradient>
      </defs>
    </svg>
  );
}
