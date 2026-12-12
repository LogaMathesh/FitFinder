import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Helmet } from 'react-helmet-async';
import { CalendarCheck, Check, Pencil, Plus, RotateCcw, Save, Trash2, UploadCloud, X } from 'lucide-react';
import Dialog, { DialogClose } from '../components/Dialog';
import { apiFetch } from '../lib/api';
import { notifyAwards } from '../lib/progress';
import { useToast } from '../lib/toast';
import { SLOTS, SLOTS_BY_ID, addDays, fitsSlot, parseDay, pieceName } from '../lib/outfits';
import { QUESTIONS_BY_ID } from './StyleQuiz/questions';
import './Lookbook.css';

const OCCASIONS = Object.entries(QUESTIONS_BY_ID.occasions.options);
const STRIP_DAYS = 14;
const EMPTY_DRAFT = { id: null, name: '', occasion: '', items: {} };

function draftFrom(outfit) {
  return {
    id: outfit.id,
    name: outfit.name,
    occasion: outfit.occasion || '',
    items: Object.fromEntries(outfit.items.map((item) => [item.slot, item.upload_id])),
  };
}

function OutfitCollage({ items }) {
  if (items.length === 0) {
    return <div className="lookbook-collage empty" aria-hidden="true">🧺</div>;
  }
  return (
    <div className={`lookbook-collage count-${Math.min(items.length, 4)}`}>
      {items.slice(0, 4).map((item) => (
        <img key={item.slot} src={item.image_url} alt="" loading="lazy" />
      ))}
    </div>
  );
}

function PiecePicker({ slotId, wardrobe, selectedId, usedIds, onPick, onClear, onClose }) {
  const slot = SLOTS_BY_ID[slotId];
  const matching = wardrobe.filter((piece) => fitsSlot(piece, slotId));
  const [showAll, setShowAll] = useState(matching.length === 0);
  const pieces = showAll ? wardrobe : matching;

  return (
    <Dialog
      label={`Pick a ${slot.label.toLowerCase()}`}
      onClose={onClose}
      overlayClassName="lookbook-overlay"
      className="lookbook-picker"
    >
      <div className="lookbook-picker-head">
        <h2>
          <span aria-hidden="true">{slot.emoji}</span> Pick a {slot.label.toLowerCase()}
        </h2>
        <DialogClose onClose={onClose} />
      </div>
      <div className="lookbook-picker-filter" role="group" aria-label="Which pieces to show">
        <button type="button" aria-pressed={!showAll} onClick={() => setShowAll(false)} disabled={matching.length === 0}>
          Best fit ({matching.length})
        </button>
        <button type="button" aria-pressed={showAll} onClick={() => setShowAll(true)}>
          All pieces ({wardrobe.length})
        </button>
      </div>
      {matching.length === 0 && (
        <p className="lookbook-picker-note">No pieces are tagged as a {slot.label.toLowerCase()} yet, so here's everything.</p>
      )}
      <ul className="lookbook-picker-grid">
        {pieces.map((piece) => {
          const usedElsewhere = usedIds.has(piece.id) && piece.id !== selectedId;
          return (
            <li key={piece.id}>
              <button
                type="button"
                className={piece.id === selectedId ? 'selected' : ''}
                aria-pressed={piece.id === selectedId}
                disabled={usedElsewhere}
                onClick={() => onPick(piece.id)}
              >
                <img src={piece.image_url} alt="" loading="lazy" />
                <span>{pieceName(piece)}{usedElsewhere ? ' · in use' : ''}</span>
              </button>
            </li>
          );
        })}
      </ul>
      {selectedId && (
        <button type="button" className="lookbook-text-btn" onClick={onClear}>
          <X size={16} aria-hidden="true" /> Empty this slot
        </button>
      )}
    </Dialog>
  );
}

export default function Lookbook() {
  const { showToast } = useToast();
  const [status, setStatus] = useState('loading'); // loading | ready | error
  const [wardrobe, setWardrobe] = useState([]);
  const [outfits, setOutfits] = useState([]);
  const [calendar, setCalendar] = useState([]);
  const [today, setToday] = useState(null);
  const [draft, setDraft] = useState(EMPTY_DRAFT);
  const [picking, setPicking] = useState(null); // slot id
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [confirmDelete, setConfirmDelete] = useState(null); // outfit
  const [busyId, setBusyId] = useState(null);

  const load = useCallback(async () => {
    setStatus('loading');
    try {
      const [historyRes, outfitsRes] = await Promise.all([apiFetch('/history'), apiFetch('/outfits')]);
      const history = await historyRes.json().catch(() => null);
      const data = await outfitsRes.json().catch(() => null);
      if (!historyRes.ok || !Array.isArray(history) || !outfitsRes.ok || !data) throw new Error('load');
      setWardrobe(history);
      setOutfits(data.outfits);
      setCalendar(data.calendar);
      setToday(data.today);
      setStatus('ready');
    } catch {
      setStatus('error');
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const piecesById = useMemo(() => Object.fromEntries(wardrobe.map((piece) => [piece.id, piece])), [wardrobe]);
  const outfitsById = useMemo(() => Object.fromEntries(outfits.map((outfit) => [outfit.id, outfit])), [outfits]);
  const usedIds = useMemo(() => new Set(Object.values(draft.items)), [draft.items]);
  const itemCount = Object.keys(draft.items).length;

  const setSlot = (slotId, uploadId) => {
    setDraft((current) => {
      const items = { ...current.items };
      if (uploadId) items[slotId] = uploadId;
      else delete items[slotId];
      return { ...current, items };
    });
    setError('');
  };

  const resetDraft = () => {
    setDraft(EMPTY_DRAFT);
    setError('');
  };

  const saveOutfit = async (event) => {
    event.preventDefault();
    if (itemCount === 0) {
      setError('Add at least one piece to the outfit.');
      return;
    }
    setSaving(true);
    setError('');
    const body = { name: draft.name, occasion: draft.occasion || null, items: draft.items };
    try {
      const res = await apiFetch(draft.id ? `/outfits/${draft.id}` : '/outfits', {
        method: draft.id ? 'PATCH' : 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || "Couldn't save the outfit.");
      setOutfits((current) => (draft.id
        ? current.map((outfit) => (outfit.id === data.outfit.id ? data.outfit : outfit))
        : [data.outfit, ...current]));
      showToast(draft.id ? 'Outfit updated.' : `"${data.outfit.name}" saved to your lookbook.`, { kind: 'success' });
      notifyAwards(data.awards);
      resetDraft();
    } catch (err) {
      setError(err.message || "Couldn't save the outfit. Please try again.");
    } finally {
      setSaving(false);
    }
  };

  const wearToday = async (outfit) => {
    setBusyId(outfit.id);
    try {
      const res = await apiFetch(`/outfits/${outfit.id}/wear`, { method: 'POST' });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error);
      setOutfits((current) => current.map((o) => (o.id === outfit.id ? data.outfit : o)));
      if (!data.already_logged) {
        setCalendar((current) => [...current, { date: data.worn_on, outfit_id: outfit.id }]);
        showToast(`Logged "${outfit.name}" for today. Looking good!`, { kind: 'success', emoji: '📸' });
      }
      notifyAwards(data.awards);
    } catch (err) {
      showToast(err.message || "Couldn't log that. Please try again.", { kind: 'error' });
    } finally {
      setBusyId(null);
    }
  };

  const deleteOutfit = async () => {
    const outfit = confirmDelete;
    setConfirmDelete(null);
    setBusyId(outfit.id);
    try {
      const res = await apiFetch(`/outfits/${outfit.id}`, { method: 'DELETE' });
      if (!res.ok) throw new Error('delete');
      setOutfits((current) => current.filter((o) => o.id !== outfit.id));
      setCalendar((current) => current.filter((entry) => entry.outfit_id !== outfit.id));
      if (draft.id === outfit.id) resetDraft();
      showToast('Outfit deleted.', { kind: 'success' });
    } catch {
      showToast("Couldn't delete the outfit. Please try again.", { kind: 'error' });
    } finally {
      setBusyId(null);
    }
  };

  const stripDays = useMemo(() => {
    if (!today) return [];
    return Array.from({ length: STRIP_DAYS }, (_, i) => addDays(today, i - (STRIP_DAYS - 1)));
  }, [today]);

  return (
    <div className="lookbook">
      <Helmet>
        <title>Lookbook | FitFinder</title>
        <meta name="description" content="Build outfits from your own wardrobe, save them and track what you wear." />
      </Helmet>

      <header className="lookbook-head">
        <span className="lookbook-kicker">Lookbook</span>
        <h1>Build outfits from your closet</h1>
        <p>Mix your uploaded pieces into looks, save the winners and log what you wear.</p>
      </header>

      {status === 'loading' && (
        <div className="lookbook-skeleton" aria-busy="true" aria-label="Loading your lookbook">
          <span /><span /><span />
        </div>
      )}

      {status === 'error' && (
        <div className="lookbook-panel lookbook-state" role="alert">
          <p>We couldn't load your lookbook.</p>
          <button type="button" className="lookbook-btn" onClick={load}>
            <RotateCcw size={16} aria-hidden="true" /> Try again
          </button>
        </div>
      )}

      {status === 'ready' && wardrobe.length === 0 && (
        <div className="lookbook-panel lookbook-state">
          <span className="lookbook-state-emoji" aria-hidden="true">🧺</span>
          <h2>Your closet is empty</h2>
          <p>Upload a few pieces (a top, a bottom and shoes are a great start) and come back to build your first look.</p>
          <Link to="/upload" className="lookbook-btn">
            <UploadCloud size={18} aria-hidden="true" /> Upload pieces
          </Link>
        </div>
      )}

      {status === 'ready' && wardrobe.length > 0 && (
        <>
          <form className="lookbook-panel lookbook-builder" onSubmit={saveOutfit} aria-labelledby="builder-title">
            <div className="lookbook-builder-head">
              <h2 id="builder-title">{draft.id ? 'Edit outfit' : 'New outfit'}</h2>
              {draft.id && (
                <button type="button" className="lookbook-text-btn" onClick={resetDraft}>
                  <X size={16} aria-hidden="true" /> Cancel editing
                </button>
              )}
            </div>

            <div className="lookbook-fields">
              <div className="lookbook-field">
                <label htmlFor="outfit-name">Name</label>
                <input
                  id="outfit-name"
                  value={draft.name}
                  maxLength={100}
                  placeholder="My outfit"
                  onChange={(e) => setDraft((current) => ({ ...current, name: e.target.value }))}
                />
              </div>
              <div className="lookbook-field">
                <label htmlFor="outfit-occasion">Occasion</label>
                <select
                  id="outfit-occasion"
                  value={draft.occasion}
                  onChange={(e) => setDraft((current) => ({ ...current, occasion: e.target.value }))}
                >
                  <option value="">Any time</option>
                  {OCCASIONS.map(([id, option]) => <option key={id} value={id}>{option.label}</option>)}
                </select>
              </div>
            </div>

            <ul className="lookbook-board">
              {SLOTS.map((slot) => {
                const piece = piecesById[draft.items[slot.id]];
                return (
                  <li key={slot.id}>
                    <button
                      type="button"
                      className={`lookbook-slot${piece ? ' filled' : ''}`}
                      onClick={() => setPicking(slot.id)}
                      aria-label={piece ? `${slot.label}: ${pieceName(piece)}. Change` : `Add a ${slot.label.toLowerCase()}`}
                    >
                      {piece ? (
                        <img src={piece.image_url} alt="" />
                      ) : (
                        <span className="lookbook-slot-empty" aria-hidden="true">
                          <span>{slot.emoji}</span>
                          <Plus size={16} />
                        </span>
                      )}
                      <span className="lookbook-slot-label">{slot.label}</span>
                    </button>
                  </li>
                );
              })}
            </ul>

            {error && <p className="lookbook-error" role="alert">{error}</p>}

            <button type="submit" className="lookbook-btn primary" disabled={saving || itemCount === 0}>
              <Save size={18} aria-hidden="true" />
              {saving ? 'Saving…' : draft.id ? 'Save changes' : 'Save outfit'}
            </button>
          </form>

          {stripDays.length > 0 && (
            <section className="lookbook-panel" aria-labelledby="worn-title">
              <h2 id="worn-title" className="lookbook-section-title">Last two weeks</h2>
              <ol className="lookbook-strip">
                {stripDays.map((day) => {
                  const entry = calendar.find((c) => c.date === day);
                  const outfit = entry && outfitsById[entry.outfit_id];
                  const date = parseDay(day);
                  const label = date.toLocaleDateString(undefined, { weekday: 'long', month: 'short', day: 'numeric' });
                  return (
                    <li key={day} className={`${outfit ? 'worn' : ''}${day === today ? ' today' : ''}`}>
                      <span className="lookbook-strip-day" aria-hidden="true">
                        {date.toLocaleDateString(undefined, { weekday: 'narrow' })}
                        <strong>{date.getDate()}</strong>
                      </span>
                      <span className="lookbook-strip-look" title={outfit ? outfit.name : undefined}>
                        {outfit?.items[0] ? <img src={outfit.items[0].image_url} alt="" /> : <span aria-hidden="true">·</span>}
                      </span>
                      <span className="visually-hidden">{label}: {outfit ? `wore ${outfit.name}` : 'nothing logged'}</span>
                    </li>
                  );
                })}
              </ol>
            </section>
          )}

          <section aria-labelledby="saved-title">
            <h2 id="saved-title" className="lookbook-section-title on-page">
              Saved outfits <span>{outfits.length}</span>
            </h2>
            {outfits.length === 0 ? (
              <div className="lookbook-panel lookbook-state small">
                <p>No outfits yet. Fill a few slots above and save your first look. 📸</p>
              </div>
            ) : (
              <ul className="lookbook-grid">
                {outfits.map((outfit) => {
                  const occasion = outfit.occasion && QUESTIONS_BY_ID.occasions.options[outfit.occasion]?.label;
                  return (
                    <li key={outfit.id} className="lookbook-card">
                      <OutfitCollage items={outfit.items} />
                      <div className="lookbook-card-body">
                        <h3>{outfit.name}</h3>
                        <p className="lookbook-card-meta">
                          {occasion && <span className="lookbook-chip">{occasion}</span>}
                          <span>
                            {outfit.wear_count === 0 ? 'Not worn yet' : `Worn ${outfit.wear_count} ${outfit.wear_count === 1 ? 'time' : 'times'}`}
                          </span>
                        </p>
                        {outfit.items.length === 0 && (
                          <p className="lookbook-card-warning">Its pieces were deleted. Edit it to add new ones.</p>
                        )}
                        <div className="lookbook-card-actions">
                          <button
                            type="button"
                            className={`lookbook-btn small${outfit.worn_today ? ' done' : ' primary'}`}
                            onClick={() => wearToday(outfit)}
                            disabled={outfit.worn_today || busyId === outfit.id || outfit.items.length === 0}
                          >
                            {outfit.worn_today
                              ? <><Check size={16} aria-hidden="true" /> Worn today</>
                              : <><CalendarCheck size={16} aria-hidden="true" /> Wear today</>}
                          </button>
                          <button
                            type="button"
                            className="lookbook-icon-btn"
                            onClick={() => {
                              setDraft(draftFrom(outfit));
                              document.getElementById('builder-title')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
                            }}
                            aria-label={`Edit ${outfit.name}`}
                            title="Edit"
                          >
                            <Pencil size={16} />
                          </button>
                          <button
                            type="button"
                            className="lookbook-icon-btn danger"
                            onClick={() => setConfirmDelete(outfit)}
                            disabled={busyId === outfit.id}
                            aria-label={`Delete ${outfit.name}`}
                            title="Delete"
                          >
                            <Trash2 size={16} />
                          </button>
                        </div>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        </>
      )}

      {picking && (
        <PiecePicker
          slotId={picking}
          wardrobe={wardrobe}
          selectedId={draft.items[picking] || null}
          usedIds={usedIds}
          onPick={(id) => { setSlot(picking, id); setPicking(null); }}
          onClear={() => { setSlot(picking, null); setPicking(null); }}
          onClose={() => setPicking(null)}
        />
      )}

      {confirmDelete && (
        <Dialog
          label="Delete outfit"
          onClose={() => setConfirmDelete(null)}
          overlayClassName="lookbook-overlay"
          className="lookbook-confirm"
        >
          <h2>Delete "{confirmDelete.name}"?</h2>
          <p>Its wear history goes too. Your wardrobe pieces stay.</p>
          <div className="lookbook-confirm-actions">
            <button type="button" className="lookbook-btn" onClick={() => setConfirmDelete(null)} data-autofocus>
              Keep outfit
            </button>
            <button type="button" className="lookbook-btn danger" onClick={deleteOutfit}>
              <Trash2 size={16} aria-hidden="true" /> Delete outfit
            </button>
          </div>
        </Dialog>
      )}
    </div>
  );
}
