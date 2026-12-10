import { useEffect, useState } from 'react';
import { Download, Scale } from 'lucide-react';
import { toast } from 'sonner';
import privacy, { errorText, UsChild, UsMine } from '@/services/privacy.service';

const card = 'bg-white rounded-xl border border-slate-200 shadow-sm';
const input = 'w-full rounded-lg border border-slate-300 px-3 py-2 text-sm';
const btn = 'inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold';
const day = (d: string | null) => (d ? new Date(d).toLocaleDateString(undefined, { dateStyle: 'medium' } as any) : '');

/** Privacy & consent (families): the FERPA rights for each child: look at the record, opt out of the directory, ask for a correction,
 *  and see who the record was given to. Rights belong to the parent until the student is 18. */
export default function UsFamilyRights() {
  const [data, setData] = useState<UsMine | null>(null);
  const load = () => privacy.usMine().then(setData).catch(() => setData(null));
  useEffect(() => { load(); }, []);
  if (!data || data.children.length === 0) return null;
  return (
    <section className={`${card} p-5 space-y-4`} aria-labelledby="ferpa-title">
      <div>
        <h2 id="ferpa-title" className="flex items-center gap-2 font-bold text-slate-800"><Scale size={16} /> Education records rights (FERPA)</h2>
        <p className="mt-1 text-sm text-slate-600">You may look at the education record, ask the school to correct anything inaccurate (it answers within {data.amendment_days} days), and see who the school has given it to. The rights belong to the parent until the student turns 18, then to the student.</p>
        <ul className="mt-2 list-disc pl-5 text-xs text-slate-500">{data.commitments.map((c) => <li key={c}>{c}</li>)}</ul>
      </div>
      {data.children.map((c) => <Child key={c.id} child={c} mine={data} reload={load} />)}
    </section>
  );
}

function Child({ child, mine, reload }: { child: UsChild; mine: UsMine; reload: () => void }) {
  const [record, setRecord] = useState('');
  const [change, setChange] = useState('');
  const [statement, setStatement] = useState<Record<string, string>>({});
  const fail = (e: unknown) => toast.error(errorText(e, 'Could not save.'));

  return (
    <div className="rounded-lg border border-slate-200 p-4">
      <h3 className="font-semibold text-slate-800">{child.name} {child.age !== null && <span className="text-xs font-normal text-slate-500">age {child.age}</span>}</h3>
      {!child.you_hold_rights ? (
        <p className="mt-1 rounded-lg bg-amber-50 p-2 text-sm text-amber-900">These rights now belong to {child.rights_holder === 'student' ? 'the student (18 or older)' : 'the parent'}. You can still see the information below.</p>
      ) : (
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <button className={btn} onClick={() => privacy.usRecord(child.id, child.student_id).catch(fail)}><Download size={13} /> Download the education record</button>
          {mine.directory_enabled && (
            <label className="flex items-center gap-2 text-sm text-slate-700">
              <input type="checkbox" checked={child.directory_opt_out} onChange={(e) => privacy.usDirectoryChoice(child.id, e.target.checked).then(() => { toast.success('Saved.'); reload(); }).catch(fail)} />
              Do not include {child.name} in the school directory ({mine.directory_fields.join(', ')})
            </label>
          )}
        </div>
      )}

      {child.you_hold_rights && (
        <div className="mt-3 grid gap-2 sm:grid-cols-2">
          <label className="text-xs font-semibold text-slate-600">Which record needs correcting
            <input className={`${input} mt-1`} value={record} onChange={(e) => setRecord(e.target.value)} placeholder="For example: behaviour note, 3 March" /></label>
          <label className="text-xs font-semibold text-slate-600">What it should say
            <input className={`${input} mt-1`} value={change} onChange={(e) => setChange(e.target.value)} /></label>
          <div className="sm:col-span-2 flex justify-end">
            <button className="auth-primary-btn w-auto px-5 disabled:opacity-50" disabled={!record.trim() || change.trim().length < 5}
              onClick={() => privacy.usAskAmendment(child.id, record, change).then((r) => { toast.success(r.message); setRecord(''); setChange(''); reload(); }).catch(fail)}>Ask for a correction</button>
          </div>
        </div>
      )}

      {child.amendments.length > 0 && (
        <ul className="mt-3 divide-y divide-slate-100 border-t border-slate-100">
          {child.amendments.map((a) => (
            <li key={a.id} className="py-2 text-sm">
              <div className="flex flex-wrap justify-between gap-2"><span className="font-semibold text-slate-800">{a.record}</span><span className="text-xs font-bold text-slate-600">{a.status_label}</span></div>
              <p className="text-slate-600">{a.requested_change}</p>
              <p className="text-xs text-slate-500">Sent {day(a.created_at)} · the school answers by {day(a.due_date)}</p>
              {a.decision_note && <p className="mt-1 rounded-lg bg-slate-50 p-2 text-slate-700">School's decision: {a.decision_note}</p>}
              {a.status === 'hearing' && (a.hearing_at
                ? <p className="mt-1 text-xs font-semibold text-slate-700">Your hearing is on {new Date(a.hearing_at).toLocaleString()} with {a.hearing_officer}.</p>
                : <p className="mt-1 text-xs text-slate-600">You asked for a hearing. The school will tell you the date.</p>)}
              {a.family_statement && <p className="mt-1 text-xs text-slate-600">Your statement is kept with the record: {a.family_statement}</p>}
              {a.status === 'denied' && child.you_hold_rights && (
                <div className="mt-2 space-y-2">
                  <p className="text-xs text-slate-600">You may ask for a hearing, and you may add a statement that is kept with the record.</p>
                  <textarea className={input} rows={2} aria-label="Your statement" value={statement[a.id] || ''} onChange={(e) => setStatement({ ...statement, [a.id]: e.target.value })} />
                  <div className="flex gap-2">
                    <button className={btn} onClick={() => privacy.usAmendmentFollowUp(a.id, { hearing: true, statement: statement[a.id] }).then(() => { toast.success('Hearing requested.'); reload(); }).catch(fail)}>Ask for a hearing</button>
                    <button className={btn} disabled={!(statement[a.id] || '').trim()} onClick={() => privacy.usAmendmentFollowUp(a.id, { statement: statement[a.id] }).then(() => { toast.success('Statement added.'); reload(); }).catch(fail)}>Add my statement</button>
                  </div>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}

      <details className="mt-2">
        <summary className="cursor-pointer text-sm font-semibold text-slate-700">Who has received {child.name}'s record ({child.disclosures.length})</summary>
        {child.disclosures.length === 0 ? <p className="mt-1 text-sm text-slate-500">Nobody outside the school has been recorded.</p> : (
          <ul className="mt-1 text-sm text-slate-600">{child.disclosures.map((d) => <li key={d.id}>{day(d.when)}: {d.recipient}, {d.records} ({d.basis_label})</li>)}</ul>
        )}
      </details>
    </div>
  );
}
