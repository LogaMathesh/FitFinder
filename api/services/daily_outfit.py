"""Outfit of the Day: a rule-based pick from the user's own wardrobe.

No AI call: pieces are scored on how well their season tags fit today's
temperature band, on the user's taste (palette and Style DNA keywords) and on
favourites, plus a random part seeded per user, day and shuffle, so the pick
stays the same all day until the user shuffles.
"""
import random

CONDITIONS = {
    'clear': 'clear skies',
    'partly_cloudy': 'partly cloudy',
    'cloudy': 'cloudy',
    'fog': 'foggy',
    'drizzle': 'drizzly',
    'rain': 'rainy',
    'snow': 'snowy',
    'storm': 'stormy',
}
WET = {'drizzle', 'rain', 'storm'}

# Usual weather from the quiz, used when there is no live temperature.
CLIMATE_BANDS = {'hot': 'hot', 'mild': 'warm', 'cold': 'cold', 'mixed': 'cool'}
BAND_SEASONS = {
    'hot': {'summer', 'spring'},
    'warm': {'spring', 'summer', 'autumn', 'fall'},
    'cool': {'autumn', 'fall', 'winter', 'spring'},
    'cold': {'winter', 'autumn', 'fall'},
}
ALL_SEASONS = {'all', 'all season', 'all-season', 'all seasons', 'year-round', 'year round'}
BAND_TIPS = {
    'hot': 'keep it light and breathable',
    'warm': 'an easy, comfortable mix works great',
    'cool': 'a light layer keeps you comfy',
    'cold': 'layer up and stay cosy',
}
BAND_LEADS = {
    'hot': 'A hot day',
    'warm': 'A mild day',
    'cool': 'A cool day',
    'cold': 'A cold day',
}
LAYER_WORDS = ('jacket', 'coat', 'blazer', 'hoodie', 'cardigan', 'sweater', 'shrug',
               'overshirt', 'sweatshirt', 'jumper', 'parka', 'puffer')

TOP_POSITIONS = {'upper', 'top'}
BOTTOM_POSITIONS = {'lower', 'bottom'}
FULL_POSITIONS = {'full', 'dress'}
SHOE_POSITIONS = {'shoes', 'footwear'}
MIN_PIECES = 3


def band_for(temp_c, climate=None):
    if temp_c is not None:
        if temp_c >= 27:
            return 'hot'
        if temp_c >= 19:
            return 'warm'
        if temp_c >= 11:
            return 'cool'
        return 'cold'
    return CLIMATE_BANDS.get(climate, 'warm')


def _text(piece):
    meta = piece.get('meta') or {}
    parts = [piece.get('style'), piece.get('color'), meta.get('description'), meta.get('pattern')]
    parts += meta.get('secondary_colors') or []
    return ' '.join(str(p) for p in parts if p).lower()


def _is_layer(piece):
    text = _text(piece)
    return any(word in text for word in LAYER_WORDS)


def _season_fit(piece, band):
    seasons = (piece.get('meta') or {}).get('season') or []
    seasons = {str(s).strip().lower() for s in seasons if isinstance(s, str)}
    if not seasons or seasons & ALL_SEASONS:
        return 0.3
    return 1.0 if seasons & BAND_SEASONS[band] else -1.0


def _score(piece, band, rng, keywords, avoid_ids):
    score = rng.random() + _season_fit(piece, band)
    text = _text(piece)
    if keywords and any(word in text for word in keywords):
        score += 0.6
    if piece.get('favorite'):
        score += 0.4
    if piece['id'] in avoid_ids:
        score -= 1.5
    return score


def readiness(pieces):
    """(ready, missing): whether a full outfit can be built, and what is missing."""
    positions = [(p.get('position') or '').lower() for p in pieces]
    has_top = any(p in TOP_POSITIONS for p in positions)
    has_bottom = any(p in BOTTOM_POSITIONS for p in positions)
    has_full = any(p in FULL_POSITIONS for p in positions)
    missing = []
    if not has_full:
        if not has_top:
            missing.append('top')
        if not has_bottom:
            missing.append('bottom')
    ready = len(pieces) >= MIN_PIECES and not missing
    return ready, missing


def pick_outfit(pieces, band, seed, keywords=(), avoid_ids=()):
    """[{slot, id}] for today, or [] if the wardrobe cannot make an outfit."""
    if not readiness(pieces)[0]:
        return []
    rng = random.Random(seed)
    avoid = set(avoid_ids)

    def ranked(candidates):
        scored = [(_score(p, band, rng, keywords, avoid), p['id'], p) for p in candidates]
        scored.sort(key=lambda row: (-row[0], row[1]))
        return [p for _, _, p in scored]

    by_position = {}
    for piece in pieces:
        by_position.setdefault((piece.get('position') or '').lower(), []).append(piece)

    def of(positions):
        return [p for pos in positions for p in by_position.get(pos, [])]

    tops = of(TOP_POSITIONS)
    bottoms = of(BOTTOM_POSITIONS)
    fulls = of(FULL_POSITIONS)
    shoes = of(SHOE_POSITIONS)

    # In the heat, a jacket is a poor main top.
    plain_tops = [p for p in tops if not _is_layer(p)] if band == 'hot' else tops
    if band == 'hot' and plain_tops:
        tops = plain_tops

    use_full = bool(fulls) and (not (tops and bottoms) or rng.random() < 0.35)
    outfit = []
    if use_full:
        outfit.append({'slot': 'full', 'id': ranked(fulls)[0]['id']})
    else:
        top = ranked([p for p in tops if not _is_layer(p)] or tops)[0]
        outfit.append({'slot': 'top', 'id': top['id']})
        outfit.append({'slot': 'bottom', 'id': ranked(bottoms)[0]['id']})

    if band in ('cool', 'cold'):
        used = {item['id'] for item in outfit}
        layers = [p for p in of(TOP_POSITIONS) if _is_layer(p) and p['id'] not in used]
        if layers:
            outfit.append({'slot': 'layer', 'id': ranked(layers)[0]['id']})

    if shoes:
        outfit.append({'slot': 'shoes', 'id': ranked(shoes)[0]['id']})
    return outfit


def make_note(band, temp_c=None, condition=None, archetype=None):
    if temp_c is not None:
        lead = f"{round(temp_c)}°C"
        if condition in CONDITIONS:
            lead += f" and {CONDITIONS[condition]}"
    else:
        lead = BAND_LEADS[band]
    note = f"{lead}: {BAND_TIPS[band]}"
    note += f", true to your {archetype} style." if archetype else "."
    if condition in WET:
        note += " Grab an umbrella!"
    return note
