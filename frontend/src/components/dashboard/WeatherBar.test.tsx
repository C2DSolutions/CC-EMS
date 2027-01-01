import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe as suite, expect, it, vi } from 'vitest';
import WeatherBar, { describe } from './WeatherBar';
import { useLocaleStore } from '@/store/localeStore';

const region = (code: 'pk' | 'us') => useLocaleStore.setState({ school: { ...useLocaleStore.getState().school, region: code } });

afterEach(() => { vi.unstubAllGlobals(); vi.mocked(localStorage.getItem).mockReset(); });

suite('WeatherBar', () => {
  it('asks only when pressed, and sends a rounded position', async () => {
    const locate = vi.fn((ok) => ok({ coords: { latitude: 33.768051, longitude: 72.360703 } }));
    vi.stubGlobal('navigator', { ...navigator, geolocation: { getCurrentPosition: locate } });
    const fetcher = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ properties: { timeseries: [{ data: { instant: { details: { air_temperature: 14.4 } }, next_1_hours: { summary: { symbol_code: 'partlycloudy_day' } } } }] } }),
    });
    vi.stubGlobal('fetch', fetcher);
    region('pk');
    render(<WeatherBar />);
    expect(locate).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: /show local weather/i }));
    expect(await screen.findByText(/14°C · Partly cloudy/)).toBeTruthy();
    expect(fetcher.mock.calls[0][0]).toContain('lat=33.77&lon=72.36');
  });

  it('shows Fahrenheit to a United States school', () => {
    vi.stubGlobal('navigator', { ...navigator, geolocation: { getCurrentPosition: vi.fn() } });
    // The test setup's storage is a stand-in, so the saved reading is handed out here.
    vi.mocked(localStorage.getItem).mockImplementation((key) => (key === 'weather.cache' ? JSON.stringify({ at: Date.now(), temp: 20, symbol: 'clearsky_day' }) : null));
    region('us');
    render(<WeatherBar />);
    expect(screen.getByText(/68°F · Clear/)).toBeTruthy();
  });

  it('names the weather codes', () => {
    expect(describe('lightrainshowers_day')[1]).toBe('Rain');
    expect(describe('heavysnowandthunder')[1]).toBe('Thunderstorm');
    expect(describe('clearsky_night')).toEqual(['🌙', 'Clear']);
  });
});
