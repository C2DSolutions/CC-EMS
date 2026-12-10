import { useEffect, useState } from 'react';
import { toast } from 'sonner';
import { Download } from 'lucide-react';
import { stateCodesApi, type StateCodes as Cfg } from '@/services/attendanceRegister.service';

const card = 'bg-white rounded-xl border border-slate-200 shadow-sm';
const input = 'w-24 rounded-lg border border-slate-300 px-2 py-1 text-sm';
const msg = (e: unknown, fallback: string) => (e as { response?: { data?: { error?: string } } })?.response?.data?.error || fallback;

/** Office: match the school's attendance statuses and absence reasons to the state's own codes, and download a state report. */
export default function StateCodes() {
  const [cfg, setCfg] = useState<Cfg | null>(null);
  const [codes, setCodes] = useState<{ reasons: Record<string, string>; statuses: Record<string, string> }>({ reasons: {}, statuses: {} });
  const today = new Date().toISOString().slice(0, 10);
  const [range, setRange] = useState({ from: today, to: today });

  const apply = (c: Cfg) => {
    setCfg(c);
    setCodes({
      reasons: Object.fromEntries(c.reasons.map((r) => [r.key, r.code])),
      statuses: Object.fromEntries(c.statuses.map((r) => [r.key, r.code])),
    });
  };
  useEffect(() => { stateCodesApi.get().then(apply).catch(() => setCfg(null)); }, []);
  if (!cfg) return null;

  const save = async () => {
    try { apply(await stateCodesApi.save(codes)); toast.success('State codes saved.'); } catch (e) { toast.error(msg(e, 'Could not save.')); }
  };
  const download = async () => {
    try { await stateCodesApi.report(range.from, range.to); } catch (e) { toast.error(msg(e, 'Could not download.')); }
  };
  const group = (name: 'reasons' | 'statuses', title: string, rows: Cfg['reasons']) => (
    <fieldset>
      <legend className="text-xs font-bold text-slate-600">{title}</legend>
      <div className="mt-1 grid gap-2 sm:grid-cols-2">
        {rows.map((r) => (
          <label key={r.key} className="flex items-center justify-between gap-2 text-sm text-slate-700">
            {r.label}
            <input className={input} maxLength={10} value={codes[name][r.key] || ''} onChange={(e) => setCodes({ ...codes, [name]: { ...codes[name], [r.key]: e.target.value } })} />
          </label>
        ))}
      </div>
    </fieldset>
  );

  return (
    <section className={`${card} p-5`} aria-labelledby="state-codes-title">
      <h2 id="state-codes-title" className="font-bold text-slate-800">State attendance codes</h2>
      <p className="mt-1 text-sm text-slate-600">Enter the code your state uses for each status and absence reason. Nothing is pre-filled because the lists differ by state. The report below adds your codes to each attendance record.</p>
      <div className="mt-3 space-y-3">
        {group('statuses', 'Attendance statuses', cfg.statuses)}
        {group('reasons', 'Absence reasons', cfg.reasons)}
      </div>
      <div className="mt-3 flex flex-wrap items-end gap-2">
        <button className="rounded-lg bg-slate-800 px-3 py-1.5 text-sm font-semibold text-white" onClick={save}>Save codes</button>
        <label className="text-xs font-semibold text-slate-600">From <input type="date" className="ml-1 rounded-lg border border-slate-300 px-2 py-1 text-sm" value={range.from} onChange={(e) => setRange({ ...range, from: e.target.value })} /></label>
        <label className="text-xs font-semibold text-slate-600">To <input type="date" className="ml-1 rounded-lg border border-slate-300 px-2 py-1 text-sm" value={range.to} onChange={(e) => setRange({ ...range, to: e.target.value })} /></label>
        <button className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-semibold text-slate-700" onClick={download}><Download size={13} /> Download state report</button>
      </div>
    </section>
  );
}
