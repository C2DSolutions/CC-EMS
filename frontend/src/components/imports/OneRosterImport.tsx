import { useState } from 'react';
import { toast } from 'sonner';
import imports, { errorText, RosterImportReport } from '@/services/imports.service';

const card = 'bg-white rounded-xl border border-slate-200 shadow-sm';
const btn = 'inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-semibold disabled:opacity-50';

/** Data → Load data: bring in classes, teachers and students from a district's or learning platform's OneRoster zip. */
export default function OneRosterImport({ onLoaded }: { onLoaded?: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [report, setReport] = useState<RosterImportReport | null>(null);
  const [busy, setBusy] = useState(false);

  const run = async (commit: boolean) => {
    if (!file) return;
    setBusy(true);
    try {
      const r = await imports.rosterImport(file, commit);
      setReport(r);
      if (commit) { toast.success('Roster imported.'); onLoaded?.(); }
    } catch (e) { toast.error(errorText(e, 'Could not read the file.')); } finally { setBusy(false); }
  };

  return (
    <section className={`${card} p-5 space-y-3`} aria-labelledby="or-import-title">
      <div>
        <h2 id="or-import-title" className="font-bold text-slate-800">Import a OneRoster roster</h2>
        <p className="text-sm text-slate-600">For districts and platforms that send a OneRoster 1.1 or 1.2 zip. Classes, then teachers, then students are added; anything that already exists is left alone. Parents, grades and demographics are not read.</p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <label className="text-sm font-semibold text-slate-700">OneRoster zip
          <input type="file" accept=".zip" className="mt-1 block text-sm" onChange={(e) => { setFile(e.target.files?.[0] ?? null); setReport(null); }} /></label>
        <button className={btn} disabled={!file || busy} onClick={() => run(false)}>Check the file</button>
        <button className="auth-primary-btn w-auto px-5 disabled:opacity-50" disabled={!file || busy || !report || report.committed} onClick={() => run(true)}>Import</button>
      </div>
      {report && (
        <div className="rounded-lg bg-slate-50 p-3 text-sm text-slate-700" role="status">
          <p>{report.committed ? 'Imported' : 'Found'}: {report.counts.classes} classes, {report.counts.teachers} teachers, {report.counts.students} students.</p>
          {report.committed && report.results && (
            <ul className="list-disc pl-5">{Object.entries(report.results).map(([k, v]) => <li key={k}>{k}: {v.added} added, {v.skipped} already there{v.failed ? `, ${v.failed} had problems` : ''}</li>)}</ul>
          )}
          {report.warnings.map((w) => <p key={w} className="mt-1 text-amber-800">{w}</p>)}
          <p className="mt-1 text-xs text-slate-500">Not read: {report.not_read.join('; ')}.</p>
        </div>
      )}
    </section>
  );
}
