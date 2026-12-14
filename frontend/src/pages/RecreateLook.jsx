import React, { useEffect, useRef, useState } from 'react';
import { ImagePlus, RotateCcw, X } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { describeFailure, readJson, shortWait, usageLevel, useUsage } from '../lib/usage';
import IdeaResultCard from './IdeaResultCard';

const MAX_DESCRIPTION = 300;
const MAX_SHOP_PIECES = 4;
const MAX_FILE_BYTES = 15 * 1024 * 1024;
const IMAGE_MAX_SIDE = 1024;

const GENDER_OPTIONS = [
  { value: '', label: 'My profile setting' },
  { value: 'male', label: 'Menswear' },
  { value: 'female', label: 'Womenswear' },
  { value: 'any', label: 'Any' },
];

// Shrinks a photo in the browser so uploads stay small (the server never stores it).
async function photoToDataUrl(file) {
  const url = URL.createObjectURL(file);
  try {
    const img = await new Promise((resolve, reject) => {
      const image = new Image();
      image.onload = () => resolve(image);
      image.onerror = reject;
      image.src = url;
    });
    const scale = Math.min(1, IMAGE_MAX_SIDE / Math.max(img.naturalWidth, img.naturalHeight));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(img.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(img.naturalHeight * scale));
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL('image/jpeg', 0.85);
  } finally {
    URL.revokeObjectURL(url);
  }
}

function failureText(response, data) {
  // 400s from these endpoints explain exactly what to fix.
  if (response?.status === 400 && data?.error) return data.error;
  if (response?.status === 502 && data?.message) return data.message;
  return describeFailure(response, data);
}

function CreditLine({ usage, secondsToReset, checking, noun }) {
  if (checking) return <p className="usage-line checking">Checking credits…</p>;
  if (!usage) return null;
  return (
    <p className={`usage-line ${usageLevel(usage)}`}>
      {usage.remaining} of {usage.limit} {noun} left
      {secondsToReset !== null && usage.remaining < usage.limit && <> · next in {shortWait(secondsToReset)}</>}
    </p>
  );
}

export default function RecreateLook() {
  const [description, setDescription] = useState('');
  const [photo, setPhoto] = useState(null); // data URL
  const [gender, setGender] = useState('');
  const [look, setLook] = useState(null);
  const [lookGender, setLookGender] = useState('any');
  const [pieces, setPieces] = useState([]); // [{...piece, selected}]
  const [shopped, setShopped] = useState(null);
  const [shopId, setShopId] = useState(0);
  const [busy, setBusy] = useState(null); // 'photo' | 'analyze' | 'shop'
  const [notice, setNotice] = useState(null);
  const fileRef = useRef(null);
  const piecesRef = useRef(null);
  const resultsRef = useRef(null);

  const breakdowns = useUsage('recreate');
  const searches = useUsage('idea_search');

  useEffect(() => {
    if (look) piecesRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [look]);
  useEffect(() => {
    if (shopped) resultsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [shopped]);

  const handleFile = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    if (!file.type.startsWith('image/')) {
      setNotice({ kind: 'error', text: 'Please choose an image file (JPEG, PNG or WebP).' });
      return;
    }
    if (file.size > MAX_FILE_BYTES) {
      setNotice({ kind: 'error', text: 'That photo is over 15 MB. Please choose a smaller one.' });
      return;
    }
    setBusy('photo');
    setNotice(null);
    try {
      setPhoto(await photoToDataUrl(file));
    } catch {
      setNotice({ kind: 'error', text: "We couldn't open that photo. Try another one." });
    } finally {
      setBusy(null);
    }
  };

  const startOver = () => {
    setLook(null);
    setPieces([]);
    setShopped(null);
    setNotice(null);
  };

  const handleAnalyze = async (event) => {
    event.preventDefault();
    if (busy || breakdowns.outOfCredits || (!description.trim() && !photo)) return;
    setBusy('analyze');
    setNotice(null);
    setLook(null);
    setShopped(null);
    try {
      const body = { description: description.trim() };
      if (photo) body.image = photo;
      if (gender) body.gender = gender;
      const response = await apiFetch('/recreate-look/analyze', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const data = await readJson(response);
      breakdowns.applyUsage(data.usage);
      if (!response.ok) {
        setNotice({ kind: response.status === 429 ? 'limit' : 'error', text: failureText(response, data) });
        return;
      }
      setLook(data.look);
      setLookGender(data.gender || 'any');
      setPieces((data.look?.pieces || []).map((piece, index) => ({ ...piece, selected: index < MAX_SHOP_PIECES })));
    } catch {
      setNotice({ kind: 'error', text: describeFailure(null) });
    } finally {
      setBusy(null);
    }
  };

  const selected = pieces.filter((piece) => piece.selected && piece.query.trim());

  const togglePiece = (index) => {
    setPieces((prev) => prev.map((piece, i) => (i === index ? { ...piece, selected: !piece.selected } : piece)));
  };
  const editQuery = (index, query) => {
    setPieces((prev) => prev.map((piece, i) => (i === index ? { ...piece, query } : piece)));
  };

  const handleShop = async () => {
    if (busy || searches.outOfCredits || selected.length === 0 || selected.length > MAX_SHOP_PIECES) return;
    setBusy('shop');
    setNotice(null);
    setShopped(null);
    try {
      const response = await apiFetch('/recreate-look/shop', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          title: look?.title || '',
          gender: lookGender,
          pieces: selected.map(({ name, query }) => ({ name, query: query.trim() })),
        }),
      });
      const data = await readJson(response);
      searches.applyUsage(data.usage);
      if (!response.ok) {
        setNotice({ kind: response.status === 429 ? 'limit' : 'error', text: failureText(response, data) });
        return;
      }
      setShopped(data.pieces || []);
      setShopId((id) => id + 1);
    } catch {
      setNotice({ kind: 'error', text: describeFailure(null) });
    } finally {
      setBusy(null);
    }
  };

  const canAnalyze = !busy && !breakdowns.outOfCredits && (description.trim() || photo);

  return (
    <>
      <h2>🎬 Recreate a Look</h2>
      <p className="idea-subtitle">
        Dress like your favourite character or celebrity. Add a photo, describe the look, or both. We break it
        into pieces you can shop.
      </p>

      <form onSubmit={handleAnalyze} className="idea-form recreate-form">
        <div className="recreate-inputs">
          <div className="recreate-photo">
            <span className="idea-label">Photo (optional)</span>
            {photo ? (
              <div className="recreate-photo-preview">
                <img src={photo} alt="The look to recreate" />
                <button type="button" className="recreate-photo-remove" onClick={() => setPhoto(null)}
                  aria-label="Remove photo" title="Remove photo">
                  <X size={16} aria-hidden="true" />
                </button>
              </div>
            ) : (
              <button type="button" className="recreate-photo-pick" onClick={() => fileRef.current?.click()}
                disabled={busy === 'photo'}>
                <ImagePlus size={28} aria-hidden="true" />
                <span>{busy === 'photo' ? 'Opening photo…' : 'Add a screenshot or photo'}</span>
                <small>Only used to read the outfit. Never saved.</small>
              </button>
            )}
            <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp" hidden onChange={handleFile} />
          </div>

          <div className="recreate-text">
            <label htmlFor="recreate-description" className="idea-label">Who or what look?</label>
            <textarea
              id="recreate-description"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="e.g., Peter Parker in Spider-Man: Homecoming, school look"
              rows={4}
              maxLength={MAX_DESCRIPTION}
              aria-describedby="recreate-count"
            />
            <span id="recreate-count" className="idea-count">{description.length}/{MAX_DESCRIPTION}</span>

            <label htmlFor="recreate-gender" className="idea-label">Shop in</label>
            <select id="recreate-gender" className="recreate-select" value={gender}
              onChange={(e) => setGender(e.target.value)}>
              {GENDER_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>{option.label}</option>
              ))}
            </select>
          </div>
        </div>

        <button type="submit" className="search-btn" disabled={!canAnalyze}>
          {busy === 'analyze'
            ? 'Reading the look…'
            : breakdowns.outOfCredits
              ? `Try again in ${shortWait(breakdowns.secondsToReset)}`
              : 'Break down the look'}
        </button>
      </form>
      <CreditLine {...breakdowns} noun="look breakdowns" />

      {notice && <div className={`notice-box ${notice.kind}`}>{notice.text}</div>}
      {busy === 'analyze' && <div className="spinner idea-spinner" />}

      {look && (
        <section className="recreate-breakdown" ref={piecesRef} aria-labelledby="recreate-look-title">
          <div className="recreate-breakdown-head">
            <div>
              <h3 id="recreate-look-title">{look.title}</h3>
              {look.summary && <p className="recreate-summary">{look.summary}</p>}
            </div>
            <button type="button" className="recreate-reset" onClick={startOver}>
              <RotateCcw size={16} aria-hidden="true" /> Start over
            </button>
          </div>

          <p className="recreate-hint">
            Untick anything you already own and edit any search. Up to {MAX_SHOP_PIECES} pieces are shopped at once.
          </p>

          <ul className="recreate-pieces">
            {pieces.map((piece, index) => {
              const details = [piece.color, piece.material, piece.fit, piece.details].filter(Boolean).join(' · ');
              const blocked = !piece.selected && selected.length >= MAX_SHOP_PIECES;
              return (
                <li key={index} className={`recreate-piece${piece.selected ? ' selected' : ''}`}>
                  <label className="recreate-piece-check">
                    <input type="checkbox" checked={piece.selected} disabled={blocked}
                      onChange={() => togglePiece(index)} />
                    <span className="recreate-piece-name">{piece.name}</span>
                  </label>
                  {details && <p className="recreate-piece-details">{details}</p>}
                  <label className="recreate-piece-query">
                    <span>Search for</span>
                    <input type="text" value={piece.query} maxLength={120} disabled={!piece.selected}
                      onChange={(e) => editQuery(index, e.target.value)} />
                  </label>
                </li>
              );
            })}
          </ul>

          <button type="button" className="search-btn" onClick={handleShop}
            disabled={Boolean(busy) || searches.outOfCredits || selected.length === 0}>
            {busy === 'shop'
              ? 'Finding each piece…'
              : searches.outOfCredits
                ? `Try again in ${shortWait(searches.secondsToReset)}`
                : `Shop ${selected.length} ${selected.length === 1 ? 'piece' : 'pieces'}`}
          </button>
          <CreditLine {...searches} noun="searches" />
        </section>
      )}

      {busy === 'shop' && <div className="spinner idea-spinner" />}

      {shopped && (
        <section className="recreate-results" ref={resultsRef} aria-label="Products for each piece">
          {shopped.map((piece) => (
            <div key={`${shopId}-${piece.name}`} className="recreate-result-group">
              <h3>{piece.name}</h3>
              <p className="recreate-query">Searched for “{piece.query_used}”</p>
              {piece.results.length > 0 ? (
                <div className="idea-results">
                  {piece.results.map((item, idx) => (
                    <IdeaResultCard key={`${shopId}-${piece.name}-${idx}`} item={item} />
                  ))}
                </div>
              ) : (
                <div className="notice-box empty">Nothing found for this piece. Try editing its search.</div>
              )}
            </div>
          ))}
        </section>
      )}
    </>
  );
}
