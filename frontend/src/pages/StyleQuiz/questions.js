import quiz from '@quiz';

// Presentation for the style quiz. Valid ids, limits and scoring come from the
// shared definition (api/data/style_quiz.json); this file only adds copy,
// emoji and colour. Every option id here must exist in that file.

export const QUIZ = quiz;
export const QUESTIONS_BY_ID = Object.fromEntries(quiz.questions.map((q) => [q.id, q]));
export const PALETTES = quiz.palettes;

export const STEPS = [
  {
    id: 'shop_for',
    layout: 'cards',
    kicker: 'Warm-up',
    title: 'Who are we shopping for?',
    fitzy: "Let's start easy. Who's the star of this closet?",
    options: {
      menswear: { emoji: '👔', reaction: 'Sharp start!' },
      womenswear: { emoji: '👗', reaction: 'Love it!' },
      both: { emoji: '✨', reaction: 'Why choose? Love it.' },
    },
  },
  {
    id: 'duel_shoes',
    layout: 'duel',
    kicker: 'This or that',
    title: 'Pick your shoes',
    fitzy: "Quick, don't overthink it!",
    options: {
      sneakers: { emoji: '👟', gradient: 'linear-gradient(135deg,#a5f3fc,#818cf8)', reaction: 'Comfort crew! 👟' },
      loafers: { emoji: '👞', gradient: 'linear-gradient(135deg,#fde68a,#d97706)', reaction: 'Classy move.' },
    },
  },
  {
    id: 'duel_fit',
    layout: 'duel',
    kicker: 'This or that',
    title: 'Oversized or fitted?',
    fitzy: 'How should clothes sit on you?',
    options: {
      oversized: { emoji: '🧥', gradient: 'linear-gradient(135deg,#c4b5fd,#f0abfc)', reaction: 'Roomy and relaxed. Nice.' },
      fitted: { emoji: '🎯', gradient: 'linear-gradient(135deg,#99f6e4,#14b8a6)', reaction: 'Tailored to a T.' },
    },
  },
  {
    id: 'duel_print',
    layout: 'duel',
    kicker: 'This or that',
    title: 'Bold prints or solids?',
    fitzy: 'Loud or quiet?',
    options: {
      bold_prints: { emoji: '🌺', gradient: 'linear-gradient(135deg,#fda4af,#fb923c)', reaction: 'Ooh, bold choice!' },
      solids: { emoji: '⬜', gradient: 'linear-gradient(135deg,#e2e8f0,#94a3b8)', reaction: 'Clean and calm.' },
    },
  },
  {
    id: 'vibes',
    layout: 'swipe',
    kicker: 'Vibe check',
    title: 'Swipe the vibes',
    subtitle: 'Swipe right (or tap ❤️) on looks you love, left to pass.',
    fitzy: "Your gut knows. Swipe away!",
    options: {
      street_hype: { emoji: '🧢', stack: ['🧢', '👕', '👟'], gradient: 'linear-gradient(160deg,#1e293b,#6366f1)', blurb: 'Graphic tees, cargos, fresh kicks' },
      clean_minimal: { emoji: '🤍', stack: ['🤍', '👚', '👖'], gradient: 'linear-gradient(160deg,#f8fafc,#cbd5e1)', blurb: 'Neutral layers, sharp lines', dark: true },
      festive_desi: { emoji: '🪔', stack: ['🪔', '🥻', '💍'], gradient: 'linear-gradient(160deg,#9f1239,#f59e0b)', blurb: 'Kurtas, sarees, gold details' },
      boho_sunset: { emoji: '🌻', stack: ['🌻', '👒', '🩴'], gradient: 'linear-gradient(160deg,#fb923c,#fde68a)', blurb: 'Flowy fabrics, earthy prints', dark: true },
      old_money: { emoji: '🐎', stack: ['🧥', '👔', '⌚'], gradient: 'linear-gradient(160deg,#14532d,#a3a380)', blurb: 'Knits, blazers, quiet luxury' },
      athleisure: { emoji: '🏃', stack: ['🧢', '🩳', '👟'], gradient: 'linear-gradient(160deg,#0ea5e9,#22c55e)', blurb: 'Joggers, hoodies, all-day comfort' },
      vintage_thrift: { emoji: '📻', stack: ['🕶️', '🧥', '👢'], gradient: 'linear-gradient(160deg,#78350f,#d6a75c)', blurb: 'Retro denim, thrifted gems' },
    },
  },
  {
    id: 'palettes',
    layout: 'palettes',
    kicker: 'Colour',
    title: 'Which colours feel like you?',
    subtitle: 'Pick up to 3.',
    fitzy: 'Colour says a lot. What does yours say?',
  },
  {
    id: 'occasions',
    layout: 'tiles',
    kicker: 'Your week',
    title: 'Where do you dress up (or down)?',
    subtitle: 'Pick every moment you want outfit ideas for.',
    fitzy: 'Paint me a picture of your week.',
    options: {
      work: { emoji: '💼' },
      campus: { emoji: '🎒' },
      weekend: { emoji: '☕' },
      parties: { emoji: '🎉' },
      weddings: { emoji: '💍' },
      travel: { emoji: '✈️' },
      date_night: { emoji: '🌙' },
      gym: { emoji: '🏋️' },
    },
  },
  {
    id: 'fit_sliders',
    layout: 'sliders',
    kicker: 'Fit',
    title: 'Find your sweet spot',
    subtitle: 'Slide each bar to where you feel best.',
    fitzy: "There's no wrong answer here, promise.",
    sliders: {
      comfy_sharp: { lowEmoji: '🛋️', highEmoji: '🕴️' },
      relaxed_tailored: { lowEmoji: '🌊', highEmoji: '📐' },
    },
  },
  {
    id: 'budget',
    layout: 'cards',
    kicker: 'Budget',
    title: 'What do you usually spend on a piece?',
    fitzy: "We'll keep suggestions in your comfort zone.",
    options: {
      budget: { emoji: '💸', detail: 'Under ₹1,500', reaction: 'Smart spender!' },
      mid: { emoji: '💸💸', detail: '₹1,500 – ₹4,000', reaction: 'Sweet spot.' },
      premium: { emoji: '💸💸💸', detail: '₹4,000 – ₹10,000', reaction: 'Investing in pieces. Love it.' },
      luxury: { emoji: '💎', detail: 'Above ₹10,000', reaction: 'Fancy! 💎' },
    },
  },
  {
    id: 'feel',
    layout: 'tiles',
    kicker: 'Mood',
    title: 'How should a great outfit make you feel?',
    subtitle: 'Pick up to 3.',
    fitzy: 'This is the important one.',
    options: {
      confident: { emoji: '😎' },
      cozy: { emoji: '🧸' },
      expressive: { emoji: '🎨' },
      low_key: { emoji: '🌿' },
      polished: { emoji: '✨' },
    },
  },
  {
    id: 'climate',
    layout: 'cards',
    kicker: 'Weather',
    title: "What's the weather usually like where you are?",
    fitzy: 'Last one! This helps your daily outfit.',
    autoAdvance: false,
    options: {
      hot: { emoji: '☀️' },
      mild: { emoji: '⛅' },
      cold: { emoji: '❄️' },
      mixed: { emoji: '🌦️' },
    },
  },
];

export function optionLabel(questionId, optionId) {
  return QUESTIONS_BY_ID[questionId]?.options?.[optionId]?.label || optionId;
}

// Whether a step has an answer the user can continue with.
export function isAnswered(step, value) {
  if (value === undefined || value === null) return false;
  if (Array.isArray(value)) return value.length > 0;
  if (typeof value === 'object') return Object.keys(value).length > 0;
  return true;
}

export const DEFAULT_SLIDERS = { comfy_sharp: 50, relaxed_tailored: 50 };
