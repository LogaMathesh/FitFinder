import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { BookmarkPlus, Check, LocateFixed, RotateCcw, Shuffle, Shirt, UploadCloud } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { notifyAwards } from '../lib/progress';
import { useToast } from '../lib/toast';
import { SLOTS_BY_ID, pieceName } from '../lib/outfits';
import {
  BAND_EMOJI, CONDITION_EMOJI, CONDITION_LABEL, liveWeather, locationOptIn, setLocationOptIn,
} from '../lib/weather';
import './DailyOutfitCard.css';

const BAND_LABEL = { hot: 'Hot day', warm: 'Mild day', cool: 'Cool day', cold: 'Cold day' };
const MISSING_LABEL = { top: 'a top', bottom: 'a bottom (or a one-piece)' };

function WeatherChip({ weather }) {
  if (!weather) return null;
  if (weather.temp_c !== null && weather.temp_c !== undefined) {
    const label = CONDITION_LABEL[weather.condition];
    return (
      <span className="ootd-weather">
        <span aria-hidden="true">{CONDITION_EMOJI[weather.condition] || BAND_EMOJI[weather.band]}</span>
        {Math.round(weather.temp_c)}°C{label ? ` · ${label}` : ''}
      </span>
    );
  }
  return (
    <span className="ootd-weather">
      <span aria-hidden="true">{BAND_EMOJI[weather.band]}</span>
      {BAND_LABEL[weather.band]} (your usual weather)
    </span>
  );
}

// The day's outfit from the user's wardrobe, with the weather.
// locationAllowed: the quiz answer "use my location for weather".
export default function DailyOutfitCard({ locationAllowed }) {
  const navigate = useNavigate();
  const { showToast } = useToast();
  const [state, setState] = useState('loading'); // loading | ready | error
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(null); // shuffle | wear | save | locate
  const [savedFor, setSavedFor] = useState(null); // items key saved to the lookbook
  const [locating, setLocating] = useState(false);
  const started = useRef(false);
  const wantsLocation = locationAllowed || locationOptIn();

  const request = useCallback(async (body) => {
    const response = await apiFetch('/outfits/daily', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const json = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(json.error || "Couldn't load today's outfit.");
      error.data = json;
      throw error;
    }
    return json;
  }, []);

  const load = useCallback(async (withLocation) => {
    setState('loading');
    let weather = {};
    if (withLocation) {
      try {
        weather = await liveWeather();
      } catch {
        // No permission or no network: use the usual weather from the quiz.
      }
    }
    try {
      setData(await request(weather));
      setState('ready');
    } catch {
      setState('error');
    }
  }, [request]);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    load(wantsLocation);
  }, [load, wantsLocation]);

  const useMyLocation = async () => {
    setLocating(true);
    try {
      const weather = await liveWeather();
      setLocationOptIn(true);
      setData(await request(weather));
    } catch (err) {
      showToast(
        err?.code === 1 ? 'Location is blocked for this site. You can allow it in your browser settings.'
          : "Couldn't get the weather right now. Using your usual weather.",
        { kind: 'info' },
      );
    } finally {
      setLocating(false);
    }
  };

  const shuffle = async () => {
    setBusy('shuffle');
    try {
      const weather = data?.weather?.temp_c != null
        ? { temp_c: data.weather.temp_c, condition: data.weather.condition }
        : {};
      setData(await request({ ...weather, shuffle: true }));
    } catch (err) {
      showToast(err.message, { kind: 'info' });
      if (err.data?.shuffles_left === 0) setData((current) => ({ ...current, shuffles_left: 0 }));
    } finally {
      setBusy(null);
    }
  };

  const wear = async () => {
    setBusy('wear');
    try {
      const response = await apiFetch('/outfits/daily/wear', { method: 'POST' });
      const json = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(json.error);
      setData((current) => ({ ...current, worn: true }));
      showToast("Logged today's outfit. Have a great day!", { kind: 'success', emoji: '✨' });
      notifyAwards(json.awards);
    } catch (err) {
      showToast(err.message || "Couldn't log that. Please try again.", { kind: 'error' });
    } finally {
      setBusy(null);
    }
  };

  const itemsKey = data?.items?.map((item) => item.upload_id).join('-');

  const saveToLookbook = async () => {
    setBusy('save');
    try {
      const day = new Date(`${data.day}T12:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
      const response = await apiFetch('/outfits', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: `Outfit of the day · ${day}`,
          items: Object.fromEntries(data.items.map((item) => [item.slot, item.upload_id])),
        }),
      });
      const json = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(json.error);
      setSavedFor(itemsKey);
      showToast('Saved to your lookbook.', {
        kind: 'success',
        action: { label: 'Open', onClick: () => navigate('/lookbook') },
      });
      notifyAwards(json.awards);
    } catch (err) {
      showToast(err.message || "Couldn't save it. Please try again.", { kind: 'error' });
    } finally {
      setBusy(null);
    }
  };

  return (
    <section className="ootd" aria-labelledby="ootd-title" aria-busy={state === 'loading'}>
      <div className="ootd-head">
        <div>
          <span className="ootd-kicker">Outfit of the day</span>
          <h2 id="ootd-title">What to wear today</h2>
        </div>
        {state === 'ready' && data?.ready && <WeatherChip weather={data.weather} />}
      </div>

      {state === 'loading' && (
        <div className="ootd-skeleton" aria-label="Picking your outfit">
          <span /><span /><span />
        </div>
      )}

      {state === 'error' && (
        <div className="ootd-empty" role="alert">
          <p>We couldn't pick today's outfit.</p>
          <button type="button" className="ootd-btn" onClick={() => load(wantsLocation)}>
            <RotateCcw size={16} aria-hidden="true" /> Try again
          </button>
        </div>
      )}

      {state === 'ready' && data && !data.ready && (
        <div className="ootd-empty">
          <span className="ootd-empty-emoji" aria-hidden="true">🧺</span>
          <h3>Upload {data.needed} pieces to unlock your daily outfit</h3>
          <div
            className="ootd-unlock"
            role="progressbar"
            aria-label="Pieces uploaded"
            aria-valuemin={0}
            aria-valuemax={data.needed}
            aria-valuenow={Math.min(data.wardrobe_count, data.needed)}
          >
            <span style={{ width: `${Math.min(100, (data.wardrobe_count / data.needed) * 100)}%` }} />
          </div>
          <p>
            {Math.min(data.wardrobe_count, data.needed)} of {data.needed} pieces
            {data.missing?.length > 0 && <> · still need {data.missing.map((m) => MISSING_LABEL[m]).join(' and ')}</>}
          </p>
          <Link to="/upload" className="ootd-btn primary">
            <UploadCloud size={18} aria-hidden="true" /> Upload pieces
          </Link>
        </div>
      )}

      {state === 'ready' && data?.ready && (
        <>
          <ul className="ootd-items">
            {data.items.map((item) => (
              <li key={item.slot}>
                <img src={item.image_url} alt={pieceName(item)} loading="lazy" />
                <span>{SLOTS_BY_ID[item.slot]?.label || item.slot}</span>
              </li>
            ))}
          </ul>

          <p className="ootd-note">
            <span aria-hidden="true">💬</span> {data.note}
          </p>

          {!wantsLocation && (data.weather?.temp_c === null || data.weather?.temp_c === undefined) && !data.worn && (
            <button type="button" className="ootd-text-btn" onClick={useMyLocation} disabled={locating}>
              <LocateFixed size={16} aria-hidden="true" />
              {locating ? 'Checking the weather…' : 'Use my location for live weather'}
            </button>
          )}

          <div className="ootd-actions">
            <button
              type="button"
              className={`ootd-btn ${data.worn ? 'done' : 'primary'}`}
              onClick={wear}
              disabled={data.worn || busy !== null}
            >
              {data.worn
                ? <><Check size={18} aria-hidden="true" /> Wearing it today</>
                : <><Shirt size={18} aria-hidden="true" /> {busy === 'wear' ? 'Logging…' : "I'm wearing this"}</>}
            </button>
            <button
              type="button"
              className="ootd-btn"
              onClick={shuffle}
              disabled={data.worn || data.shuffles_left === 0 || busy !== null}
            >
              <Shuffle size={18} aria-hidden="true" />
              {busy === 'shuffle' ? 'Shuffling…' : `Shuffle (${data.shuffles_left} left)`}
            </button>
            <button
              type="button"
              className="ootd-btn"
              onClick={saveToLookbook}
              disabled={savedFor === itemsKey || busy !== null}
            >
              {savedFor === itemsKey
                ? <><Check size={18} aria-hidden="true" /> Saved</>
                : <><BookmarkPlus size={18} aria-hidden="true" /> Save to lookbook</>}
            </button>
          </div>
        </>
      )}
    </section>
  );
}
