import { useCallback, useEffect, useState } from 'react';
import { CloudSun, Loader2 } from 'lucide-react';
import { useLocaleStore } from '@/store/localeStore';

// Weather where the person is, from MET Norway (free, also for commercial use, with credit). The browser asks for the
// location first; only a rounded position (about 1 km) is sent, and nothing about the school or the person.
const URL = 'https://api.met.no/weatherapi/locationforecast/2.0/compact';
const ASKED = 'weather.on';
const CACHE = 'weather.cache';
const FRESH_MS = 30 * 60 * 1000;

interface Reading { at: number; temp: number; symbol: string }

const read = (key: string) => { try { return localStorage.getItem(key) || ''; } catch { return ''; } };
const write = (key: string, value: string) => { try { localStorage.setItem(key, value); } catch { /* private mode */ } };

/** 'partlycloudy_day' -> ['⛅', 'Partly cloudy'] */
export function describe(symbol: string): [string, string] {
  const s = symbol.split('_')[0];
  if (s.includes('thunder')) return ['⛈️', 'Thunderstorm'];
  if (s.includes('snow')) return ['🌨️', 'Snow'];
  if (s.includes('sleet')) return ['🌨️', 'Sleet'];
  if (s.includes('rain')) return ['🌧️', 'Rain'];
  if (s === 'fog') return ['🌫️', 'Fog'];
  if (s === 'cloudy') return ['☁️', 'Cloudy'];
  if (s === 'partlycloudy') return ['⛅', 'Partly cloudy'];
  if (s === 'fair') return [symbol.endsWith('_night') ? '🌙' : '🌤️', 'Mostly clear'];
  return [symbol.endsWith('_night') ? '🌙' : '☀️', 'Clear'];
}

const position = () => new Promise<GeolocationPosition>((resolve, reject) =>
  navigator.geolocation.getCurrentPosition(resolve, reject, { timeout: 10000, maximumAge: FRESH_MS }));

async function fetchReading(): Promise<Reading> {
  const { coords } = await position();
  const res = await fetch(`${URL}?lat=${coords.latitude.toFixed(2)}&lon=${coords.longitude.toFixed(2)}`);
  if (!res.ok) throw new Error('weather');
  const now = (await res.json()).properties.timeseries[0].data;
  return { at: Date.now(), temp: now.instant.details.air_temperature, symbol: (now.next_1_hours || now.next_6_hours).summary.symbol_code };
}

function cached(): Reading | null {
  try {
    const r = JSON.parse(read(CACHE)) as Reading;
    return Date.now() - r.at < FRESH_MS ? r : null;
  } catch { return null; }
}

export default function WeatherBar() {
  const fahrenheit = useLocaleStore((s) => s.school.region) === 'us';
  const [reading, setReading] = useState<Reading | null>(cached);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  const load = useCallback(async () => {
    setBusy(true);
    setFailed(false);
    try {
      const next = await fetchReading();
      write(CACHE, JSON.stringify(next));
      write(ASKED, '1');
      setReading(next);
    } catch { setFailed(true); } finally { setBusy(false); }
  }, []);

  useEffect(() => { if (read(ASKED) && !cached()) load(); }, [load]);

  if (!('geolocation' in navigator)) return null;
  const chip = 'inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-semibold text-slate-700';
  const [icon, words] = reading ? describe(reading.symbol) : ['', ''];
  return (
    <div className="flex flex-wrap items-center justify-end gap-2 pb-2">
      {reading ? (
        <>
          <span className={chip}>
            <span aria-hidden="true">{icon}</span>
            {Math.round(fahrenheit ? reading.temp * 9 / 5 + 32 : reading.temp)}°{fahrenheit ? 'F' : 'C'} · {words}
          </span>
          <a href="https://www.met.no/en" target="_blank" rel="noreferrer" className="text-[10px] text-slate-400">Weather: MET Norway</a>
        </>
      ) : (
        <>
          <button type="button" onClick={load} disabled={busy} className={chip}>
            {busy ? <Loader2 size={13} className="animate-spin" /> : <CloudSun size={13} />} Show local weather
          </button>
          {failed && <span role="status" className="text-[11px] text-slate-500">Could not get it. Allow location for this site and try again.</span>}
        </>
      )}
    </div>
  );
}
