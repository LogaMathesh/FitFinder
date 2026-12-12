// Live weather for the Outfit of the Day, fetched by the browser straight from
// Open-Meteo (free, no key). The location is rounded to ~10 km, never sent to
// FitFinder's server and never stored; only temperature and condition are.

const CACHE_KEY = 'fitfinder_weather';
const CACHE_MS = 30 * 60 * 1000;
const OPT_IN_KEY = 'fitfinder_use_location';

export const CONDITION_EMOJI = {
  clear: '☀️', partly_cloudy: '⛅', cloudy: '☁️', fog: '🌫️',
  drizzle: '🌦️', rain: '🌧️', snow: '❄️', storm: '⛈️',
};
export const CONDITION_LABEL = {
  clear: 'Clear', partly_cloudy: 'Partly cloudy', cloudy: 'Cloudy', fog: 'Foggy',
  drizzle: 'Drizzle', rain: 'Rain', snow: 'Snow', storm: 'Storm',
};
export const BAND_EMOJI = { hot: '☀️', warm: '⛅', cool: '🍂', cold: '❄️' };

// WMO weather codes -> the conditions the API accepts.
export function conditionFromCode(code) {
  if (code === 0) return 'clear';
  if (code === 1 || code === 2) return 'partly_cloudy';
  if (code === 3) return 'cloudy';
  if (code === 45 || code === 48) return 'fog';
  if (code >= 51 && code <= 57) return 'drizzle';
  if ((code >= 61 && code <= 67) || (code >= 80 && code <= 82)) return 'rain';
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return 'snow';
  if (code >= 95) return 'storm';
  return null;
}

export function locationOptIn() {
  try {
    return localStorage.getItem(OPT_IN_KEY) === '1';
  } catch {
    return false;
  }
}

export function setLocationOptIn(value) {
  try {
    if (value) localStorage.setItem(OPT_IN_KEY, '1');
    else localStorage.removeItem(OPT_IN_KEY);
  } catch {
    // Private mode: the choice lasts for this page only.
  }
}

function cached() {
  try {
    const value = JSON.parse(sessionStorage.getItem(CACHE_KEY));
    if (value && Date.now() - value.at < CACHE_MS) return value.weather;
  } catch {
    // ignore
  }
  return null;
}

function position() {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new Error('unsupported'));
      return;
    }
    navigator.geolocation.getCurrentPosition(resolve, reject, {
      enableHighAccuracy: false,
      timeout: 10000,
      maximumAge: CACHE_MS,
    });
  });
}

// { temp_c, condition } from the user's location, or throws.
export async function liveWeather() {
  const hit = cached();
  if (hit) return hit;
  const { coords } = await position();
  const lat = coords.latitude.toFixed(1);
  const lon = coords.longitude.toFixed(1);
  const url = `https://api.open-meteo.com/v1/forecast?latitude=${lat}&longitude=${lon}`
    + '&current=temperature_2m,weather_code&timezone=auto';
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), 8000);
  try {
    const response = await fetch(url, { signal: controller.signal });
    if (!response.ok) throw new Error('weather');
    const data = await response.json();
    const temp = data?.current?.temperature_2m;
    if (typeof temp !== 'number') throw new Error('weather');
    const weather = { temp_c: Math.round(temp * 10) / 10, condition: conditionFromCode(data.current.weather_code) };
    try {
      sessionStorage.setItem(CACHE_KEY, JSON.stringify({ at: Date.now(), weather }));
    } catch {
      // ignore
    }
    return weather;
  } finally {
    window.clearTimeout(timer);
  }
}
