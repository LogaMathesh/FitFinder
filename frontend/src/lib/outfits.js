// Outfit board slots (same ids as SLOTS in api/routes/outfits.py) and which
// wardrobe positions (Gemini's category) fit each one.
export const SLOTS = [
  { id: 'top', label: 'Top', emoji: '👕', positions: ['upper', 'top'] },
  { id: 'bottom', label: 'Bottom', emoji: '👖', positions: ['lower', 'bottom'] },
  { id: 'full', label: 'One-piece', emoji: '👗', positions: ['full', 'dress'] },
  { id: 'layer', label: 'Layer', emoji: '🧥', positions: ['upper', 'outerwear', 'layer'] },
  { id: 'shoes', label: 'Shoes', emoji: '👟', positions: ['shoes', 'footwear'] },
  { id: 'accessory', label: 'Accessory', emoji: '👜', positions: ['accessories', 'accessory'] },
];
export const SLOTS_BY_ID = Object.fromEntries(SLOTS.map((slot) => [slot.id, slot]));

export function fitsSlot(piece, slotId) {
  const position = (piece.position || '').toLowerCase();
  return SLOTS_BY_ID[slotId]?.positions.includes(position) ?? false;
}

export function pieceName(piece) {
  return [piece.color, piece.style, piece.position].filter(Boolean).join(' ') || 'Wardrobe piece';
}

// "2026-05-10" -> Date at local noon (safe from timezone shifts).
export function parseDay(day) {
  return new Date(`${day}T12:00:00`);
}

export function addDays(day, delta) {
  const date = parseDay(day);
  date.setDate(date.getDate() + delta);
  const pad = (n) => String(n).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}
