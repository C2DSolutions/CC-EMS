import { useEffect, useState } from 'react';
import { toast } from 'sonner';
import householdService, { ProgramInfo } from '@/services/household.service';

const card = 'bg-white rounded-xl border border-slate-200 shadow-sm p-5';
const input = 'w-full rounded-lg border border-slate-300 px-3 py-2 text-sm';

/** Student profile → Programs: the data federal and state reports ask for (race and ethnicity, English learner, IEP, 504, lunch,
 *  McKinney-Vento, foster, military, migrant). Administrators edit it; it is audited and never shown to teachers or families. */
export default function ProgramsPanel({ studentId, canEdit }: { studentId: string; canEdit: boolean }) {
  const [info, setInfo] = useState<ProgramInfo | null>(null);
  const [denied, setDenied] = useState(false);
  const [saving, setSaving] = useState(false);
  useEffect(() => { householdService.programInfo(studentId).then(setInfo).catch(() => setDenied(true)); }, [studentId]);
  if (denied) return <section className={card}><p className="text-sm text-slate-600">Program and demographic information is only available to school administrators and the counsellor.</p></section>;
  if (!info) return null;
  const set = (patch: Partial<ProgramInfo>) => setInfo({ ...info, ...patch });
  const toggleRace = (k: string) => set({ race: info.race.includes(k) ? info.race.filter((r) => r !== k) : [...info.race, k] });
  const save = async () => {
    setSaving(true);
    try { const { race_choices, ...body } = info; void race_choices; setInfo({ ...(await householdService.saveProgramInfo(studentId, body)), race_choices: info.race_choices }); toast.success('Saved.'); }
    catch { toast.error('Could not save.'); } finally { setSaving(false); }
  };
  const flag = (key: keyof ProgramInfo, label: string) => (
    <label className="flex items-center gap-2 text-sm text-slate-700">
      <input type="checkbox" disabled={!canEdit} checked={Boolean(info[key])} onChange={(e) => set({ [key]: e.target.checked } as Partial<ProgramInfo>)} /> {label}
    </label>
  );
  return (
    <section className={`${card} space-y-4`} aria-labelledby="prog-title">
      <div>
        <h2 id="prog-title" className="font-bold text-slate-800">Programs and reporting data</h2>
        <p className="text-sm text-slate-600">Used for federal and state reports. Every view and change is recorded. A family may decline to give race and ethnicity: leave those blank.</p>
      </div>
      <fieldset>
        <legend className="text-xs font-bold text-slate-600">Ethnicity</legend>
        <div className="mt-1 flex gap-4 text-sm">
          {[['', 'Not reported', null], ['yes', 'Hispanic or Latino', true], ['no', 'Not Hispanic or Latino', false]].map(([k, label, v]) => (
            <label key={String(k)} className="flex items-center gap-1.5"><input type="radio" name="hisp" disabled={!canEdit} checked={info.hispanic_latino === v} onChange={() => set({ hispanic_latino: v as boolean | null })} /> {label as string}</label>
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend className="text-xs font-bold text-slate-600">Race (choose all that apply)</legend>
        <div className="mt-1 grid gap-1 sm:grid-cols-2">
          {(info.race_choices || []).map((r) => (
            <label key={r.key} className="flex items-center gap-2 text-sm text-slate-700"><input type="checkbox" disabled={!canEdit} checked={info.race.includes(r.key)} onChange={() => toggleRace(r.key)} /> {r.label}</label>
          ))}
        </div>
      </fieldset>
      <div className="grid gap-3 sm:grid-cols-2">
        {flag('english_learner', 'English learner')}
        <label className="text-xs font-semibold text-slate-600">Home language
          <input className={`${input} mt-1`} disabled={!canEdit} value={info.home_language} onChange={(e) => set({ home_language: e.target.value })} /></label>
        {flag('has_iep', 'Has an IEP (Individualized Education Program)')}
        <label className="text-xs font-semibold text-slate-600">IEP review date
          <input type="date" className={`${input} mt-1`} disabled={!canEdit} value={info.iep_review_date || ''} onChange={(e) => set({ iep_review_date: e.target.value || null })} /></label>
        {flag('has_504', 'Has a Section 504 plan')}
        <label className="text-xs font-semibold text-slate-600">504 plan review date
          <input type="date" className={`${input} mt-1`} disabled={!canEdit} value={info.plan_504_review_date || ''} onChange={(e) => set({ plan_504_review_date: e.target.value || null })} /></label>
        <label className="text-xs font-semibold text-slate-600">Meal program
          <select className={`${input} mt-1`} disabled={!canEdit} value={info.lunch_status} onChange={(e) => set({ lunch_status: e.target.value as ProgramInfo['lunch_status'] })}>
            <option value="">Not recorded</option><option value="free">Free</option><option value="reduced">Reduced price</option><option value="paid">Paid</option>
          </select></label>
      </div>
      <div className="grid gap-2 sm:grid-cols-2">
        {flag('homeless', 'Experiencing homelessness (McKinney-Vento)')}
        {flag('foster_care', 'In foster care')}
        {flag('military_connected', 'Military-connected family')}
        {flag('migrant', 'Migrant family')}
      </div>
      {canEdit && <div className="flex justify-end"><button className="auth-primary-btn w-auto px-5" disabled={saving} onClick={save}>Save</button></div>}
    </section>
  );
}
