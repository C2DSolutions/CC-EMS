import { useEffect, useState } from 'react';
import { Baby, Download, FileSearch, Flag, Landmark, ScrollText } from 'lucide-react';
import { toast } from 'sonner';
import privacy, { errorText, UsAmendment, UsBreach, UsCoppa, UsDisclosure, UsSettings, UsStudentRow } from '@/services/privacy.service';

const card = 'bg-white rounded-xl border border-slate-200 shadow-sm';
const input = 'w-full rounded-lg border border-slate-300 px-3 py-2 text-sm';
const btn = 'inline-flex items-center gap-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold';
const day = (d: string | null) => (d ? new Date(d).toLocaleDateString(undefined, { dateStyle: 'medium' } as any) : '');

/** Security & privacy → Privacy (US schools): FERPA directory information and opt-outs, the disclosure log, requests to amend a record,
 *  and COPPA authorisation for students under 13. */
export default function UsPrivacyPanel() {
  return (
    <div className="space-y-4">
      <StateLaw />
      <Directory />
      <Amendments />
      <Disclosures />
      <Coppa />
    </div>
  );
}

function Directory() {
  const [cfg, setCfg] = useState<UsSettings | null>(null);
  const [rows, setRows] = useState<UsStudentRow[]>([]);
  const [q, setQ] = useState('');
  const loadRows = (query = q) => privacy.usStudents(query ? { q: query } : undefined).then((d) => setRows(d.students)).catch(() => setRows([]));
  useEffect(() => { privacy.usSettings().then(setCfg).catch(() => setCfg(null)); loadRows(''); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, []);
  if (!cfg) return null;

  const save = async (body: Record<string, unknown>, ok = 'Saved.') => {
    try { setCfg(await privacy.saveUsSettings(body)); toast.success(ok); } catch (e) { toast.error(errorText(e, 'Could not save.')); }
  };
  const toggleField = (key: string) => {
    const next = cfg.directory_fields.includes(key) ? cfg.directory_fields.filter((f) => f !== key) : [...cfg.directory_fields, key];
    save({ directory_fields: next });
  };
  const flag = async (r: UsStudentRow, body: Record<string, unknown>) => {
    try { await privacy.saveUsStudent({ student: r.id, ...body }); await loadRows(); privacy.usSettings().then(setCfg); } catch (e) { toast.error(errorText(e, 'Could not save.')); }
  };

  return (
    <section className={`${card} p-5`} aria-labelledby="dir-title">
      <h2 id="dir-title" className="flex items-center gap-2 font-bold text-slate-800"><FileSearch size={16} /> FERPA: directory information and who holds the rights</h2>
      <p className="mt-1 text-sm text-slate-600">Directory information is the small set of facts a school may release without consent unless a family opts out. Nothing is released until you choose the fields here. Once a student is 18 the FERPA rights pass from the parent to the student.</p>

      <label className="mt-3 flex items-center gap-2 text-sm font-semibold text-slate-700">
        <input type="checkbox" checked={cfg.directory_enabled} onChange={(e) => save({ directory_enabled: e.target.checked, ...(e.target.checked && cfg.directory_fields.length === 0 ? { directory_fields: ['name', 'grade_level'] } : {}) })} />
        This school releases directory information
      </label>
      {cfg.directory_enabled && (
        <fieldset className="mt-2">
          <legend className="text-xs font-semibold text-slate-600">Fields in the directory</legend>
          <div className="mt-1 flex flex-wrap gap-3">
            {cfg.fields.map((f) => (
              <label key={f.key} className="flex items-center gap-1 text-sm text-slate-700">
                <input type="checkbox" checked={cfg.directory_fields.includes(f.key)} onChange={() => toggleField(f.key)} /> {f.label}
              </label>
            ))}
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <button className={btn} onClick={() => privacy.usDirectoryCsv()}><Download size={13} /> Download directory (without opt-outs)</button>
            <button className={btn} onClick={() => save({ annual_notice_send: true }, 'Notice sent.')}>Send the annual notice to families</button>
            <button className={btn} onClick={() => save({ annual_notice_sent: true }, 'Recorded.')}>Mark annual notice as sent</button>
            <span className="text-xs text-slate-500">{cfg.annual_notice_at ? `Annual notice last sent ${day(cfg.annual_notice_at)}.` : 'The annual notice has not been recorded yet.'} {cfg.opted_out} family opt-out(s).{cfg.notice_sent_to ? ` Sent to ${cfg.notice_sent_to} parent account(s).` : ''}</span>
          </div>
        </fieldset>
      )}

      <div className="mt-4 border-t border-slate-100 pt-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-bold text-slate-700">Students: opt-outs and rights holder</h3>
          <input className="w-56 rounded-lg border border-slate-300 px-3 py-1.5 text-sm" placeholder="Search name or ID" aria-label="Search students" value={q}
            onChange={(e) => { setQ(e.target.value); loadRows(e.target.value); }} />
        </div>
        <div className="mt-2 max-h-72 overflow-auto">
          <table className="w-full text-sm">
            <thead><tr className="text-left text-xs text-slate-500"><th className="py-1">Student</th><th>Age</th><th>Rights held by</th><th>Directory opt-out</th><th>Dependent (parent keeps rights)</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((r) => (
                <tr key={r.id}>
                  <td className="py-1.5 font-medium text-slate-800">{r.name} <span className="text-xs text-slate-400">{r.student_id}</span></td>
                  <td>{r.age ?? ''}</td>
                  <td>{r.rights_holder === 'student' ? 'Student (18+)' : 'Parent'}</td>
                  <td><input type="checkbox" aria-label={`Directory opt-out for ${r.name}`} checked={r.directory_opt_out} onChange={(e) => flag(r, { directory_opt_out: e.target.checked })} /></td>
                  <td>{r.age !== null && r.age >= 18 ? <input type="checkbox" aria-label={`${r.name} is a dependent student`} checked={r.parent_keeps_rights} onChange={(e) => flag(r, { parent_keeps_rights: e.target.checked })} /> : <span className="text-slate-300">n/a</span>}</td>
                </tr>
              ))}
              {rows.length === 0 && <tr><td colSpan={5} className="py-3 text-slate-500">No students found.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}

function Amendments() {
  const [list, setList] = useState<{ requests: UsAmendment[]; open: number; overdue: number } | null>(null);
  const [note, setNote] = useState<Record<string, string>>({});
  const [hear, setHear] = useState<Record<string, { when: string; officer: string }>>({});
  const load = () => privacy.usAmendments().then(setList).catch(() => setList(null));
  useEffect(() => { load(); }, []);
  if (!list) return null;
  const decide = async (id: string, decision: string) => {
    try { await privacy.decideAmendment(id, decision, note[id] || ''); toast.success('Recorded.'); setNote({ ...note, [id]: '' }); load(); }
    catch (e) { toast.error(errorText(e, 'Could not save.')); }
  };
  const schedule = async (id: string) => {
    const h = hear[id];
    if (!h?.when || !h.officer.trim()) { toast.error('Choose a date and name the hearing officer.'); return; }
    try { await privacy.scheduleHearing(id, new Date(h.when).toISOString(), h.officer.trim()); toast.success('Hearing set. The family has been told.'); load(); }
    catch (e) { toast.error(errorText(e, 'Could not save.')); }
  };
  return (
    <section className={`${card} p-5`} aria-labelledby="amend-title">
      <h2 id="amend-title" className="flex items-center gap-2 font-bold text-slate-800"><Flag size={16} /> Requests to amend a record</h2>
      <p className="mt-1 text-sm text-slate-600">FERPA gives families the right to ask for a record to be corrected. The school must answer within 45 days. A denial must be explained, and the family may then ask for a hearing or add a statement that stays with the record. {list.open} open{list.overdue > 0 && <strong className="text-rose-700">, {list.overdue} overdue</strong>}.</p>
      {list.requests.length === 0 ? <p className="mt-3 text-sm text-slate-500">No requests yet.</p> : (
        <ul className="mt-3 divide-y divide-slate-100">
          {list.requests.map((a) => (
            <li key={a.id} className="py-3 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-slate-800">{a.student} · {a.record}</span>
                <span className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${a.overdue ? 'bg-rose-100 text-rose-700' : 'bg-slate-100 text-slate-700'}`}>{a.overdue ? 'Overdue' : a.status_label}</span>
              </div>
              <p className="text-slate-600">{a.requested_change}</p>
              <p className="text-xs text-slate-500">From {a.requester || 'a family member'} on {day(a.created_at)} · answer due {day(a.due_date)}</p>
              {a.decision_note && <p className="mt-1 rounded-lg bg-slate-50 p-2 text-slate-700">Decision: {a.decision_note}</p>}
              {a.family_statement && <p className="mt-1 rounded-lg bg-amber-50 p-2 text-slate-700">Family statement (keep with the record): {a.family_statement}</p>}
              {a.status === 'hearing' && <p className="mt-1 text-xs font-semibold text-amber-800">The family has asked for a hearing. Arrange one with an official who has no direct interest in the outcome.</p>}
              {a.status === 'hearing' && a.hearing_at && <p className="mt-1 text-xs text-slate-700">Hearing set for {new Date(a.hearing_at).toLocaleString()} with {a.hearing_officer}.</p>}
              {a.status === 'hearing' && (
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <input type="datetime-local" className={input} aria-label={`Hearing date for ${a.student}`} value={hear[a.id]?.when || ''} onChange={(e) => setHear({ ...hear, [a.id]: { officer: '', ...hear[a.id], when: e.target.value } })} />
                  <input className={`${input} max-w-xs`} aria-label={`Hearing officer for ${a.student}`} placeholder="Hearing officer" value={hear[a.id]?.officer || ''} onChange={(e) => setHear({ ...hear, [a.id]: { when: '', ...hear[a.id], officer: e.target.value } })} />
                  <button className={btn} onClick={() => schedule(a.id)}>{a.hearing_at ? 'Reschedule hearing' : 'Set hearing'}</button>
                </div>
              )}
              {(a.status === 'open' || a.status === 'hearing') && (
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <input className={`${input} max-w-md`} aria-label={`Decision note for ${a.student}`} placeholder="What was changed, or why it is denied" value={note[a.id] || ''} onChange={(e) => setNote({ ...note, [a.id]: e.target.value })} />
                  <button className={btn} onClick={() => decide(a.id, 'amended')}>Amend the record</button>
                  <button className={btn} onClick={() => decide(a.id, 'denied')}>Deny</button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Disclosures() {
  const [data, setData] = useState<{ disclosures: UsDisclosure[]; bases: { key: string; label: string }[] } | null>(null);
  const [students, setStudents] = useState<UsStudentRow[]>([]);
  const blank = { student: '', recipient: '', basis: 'transfer', records: '', explanation: '' };
  const [form, setForm] = useState(blank);
  const load = () => privacy.usDisclosures().then(setData).catch(() => setData(null));
  useEffect(() => { load(); privacy.usStudents().then((d) => setStudents(d.students)).catch(() => undefined); }, []);
  if (!data) return null;
  const add = async () => {
    try { await privacy.addUsDisclosure(form); setForm(blank); toast.success('Disclosure recorded.'); load(); }
    catch (e) { toast.error(errorText(e, 'Could not save.')); }
  };
  return (
    <section className={`${card} p-5`} aria-labelledby="disc-title">
      <h2 id="disc-title" className="flex items-center gap-2 font-bold text-slate-800"><ScrollText size={16} /> Disclosure log</h2>
      <p className="mt-1 text-sm text-slate-600">Write down every time a student's record goes to someone outside the school (another school, an auditor, a court). Families see their own child's entries. Roster downloads with contact details are logged automatically.</p>
      <div className="mt-3 grid gap-2 sm:grid-cols-2">
        <label className="text-xs font-semibold text-slate-600">Student
          <select className={`${input} mt-1`} value={form.student} onChange={(e) => setForm({ ...form, student: e.target.value })}>
            <option value="">Choose…</option>{students.map((s) => <option key={s.id} value={s.id}>{s.name} ({s.student_id})</option>)}
          </select></label>
        <label className="text-xs font-semibold text-slate-600">Who received it
          <input className={`${input} mt-1`} value={form.recipient} onChange={(e) => setForm({ ...form, recipient: e.target.value })} /></label>
        <label className="text-xs font-semibold text-slate-600">Legal basis
          <select className={`${input} mt-1`} value={form.basis} onChange={(e) => setForm({ ...form, basis: e.target.value })}>
            {data.bases.map((b) => <option key={b.key} value={b.key}>{b.label}</option>)}
          </select></label>
        <label className="text-xs font-semibold text-slate-600">Which records
          <input className={`${input} mt-1`} value={form.records} onChange={(e) => setForm({ ...form, records: e.target.value })} /></label>
        {form.basis === 'other' && (
          <label className="text-xs font-semibold text-slate-600 sm:col-span-2">Explain
            <input className={`${input} mt-1`} value={form.explanation} onChange={(e) => setForm({ ...form, explanation: e.target.value })} /></label>
        )}
      </div>
      <div className="mt-2 flex justify-end"><button className="auth-primary-btn w-auto px-5" onClick={add}>Record disclosure</button></div>
      {data.disclosures.length > 0 && (
        <table className="mt-3 w-full text-sm">
          <thead><tr className="text-left text-xs text-slate-500"><th className="py-1">When</th><th>Student</th><th>Recipient</th><th>Basis</th><th>Records</th></tr></thead>
          <tbody className="divide-y divide-slate-100">
            {data.disclosures.map((d) => (
              <tr key={d.id}><td className="py-1.5">{day(d.when)}</td><td>{d.student}</td><td>{d.recipient}{d.automatic && <span className="ml-1 text-[11px] text-slate-400">(automatic)</span>}</td><td>{d.basis_label}</td><td>{d.records}</td></tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function Coppa() {
  const [rep, setRep] = useState<UsCoppa | null>(null);
  const [contact, setContact] = useState('');
  const load = () => privacy.usCoppa().then((r) => { setRep(r); setContact(r.contact); }).catch(() => setRep(null));
  useEffect(() => { load(); }, []);
  if (!rep) return null;
  const set = async (on: boolean) => {
    try { await privacy.saveUsSettings({ coppa_authorised: on, coppa_contact: contact }); toast.success(on ? 'Recorded: the school authorises collection for educational use.' : 'Authorisation withdrawn.'); load(); }
    catch (e) { toast.error(errorText(e, 'Could not save.')); }
  };
  return (
    <section className={`${card} p-5`} aria-labelledby="coppa-title">
      <h2 id="coppa-title" className="flex items-center gap-2 font-bold text-slate-800"><Baby size={16} /> COPPA: students under 13</h2>
      <p className="mt-1 text-sm text-slate-600">For children under 13 the school may give consent on parents' behalf, for educational purposes only. Until the school records that authorisation, students under 13 cannot use the AI assistant. {rep.count} active student(s) are under 13.</p>
      <div className="mt-3 flex flex-wrap items-end gap-2">
        <label className="text-xs font-semibold text-slate-600">Who a parent contacts to review or delete a child's data
          <input className={`${input} mt-1 w-72`} value={contact} onChange={(e) => setContact(e.target.value)} placeholder="privacy@yourschool.org" /></label>
        {rep.authorised
          ? <button className={btn} onClick={() => set(false)}>Withdraw authorisation</button>
          : <button className="auth-primary-btn w-auto px-5" onClick={() => set(true)}>The school authorises educational use</button>}
        {rep.authorised && <span className="text-xs text-emerald-700">Authorised {day(rep.authorised_at)}.</span>}
      </div>
      <details className="mt-3"><summary className="cursor-pointer text-sm font-semibold text-slate-700">What is collected, and what is held back</summary>
        <ul className="mt-1 list-disc pl-5 text-sm text-slate-600">{rep.collected.map((c) => <li key={c}>{c}</li>)}</ul>
        <p className="mt-1 text-sm text-slate-600">Held back until authorised: {rep.blocked_without_authorisation.join(', ')}.</p>
        <p className="mt-1 text-sm text-slate-600">{rep.retention}</p>
      </details>
      {rep.students.length > 0 && (
        <details className="mt-2"><summary className="cursor-pointer text-sm font-semibold text-slate-700">Students under 13 ({rep.count})</summary>
          <ul className="mt-1 text-sm text-slate-600">{rep.students.map((s) => <li key={s.id}>{s.name} · age {s.age}{s.class ? ` · ${s.class}` : ''}</li>)}</ul></details>
      )}
    </section>
  );
}

function StateLaw() {
  const [cfg, setCfg] = useState<UsSettings | null>(null);
  const [breach, setBreach] = useState<UsBreach | null>(null);
  useEffect(() => { privacy.usSettings().then(setCfg).catch(() => setCfg(null)); }, []);
  if (!cfg) return null;
  const setState = async (us_state: string) => {
    try { setCfg(await privacy.saveUsSettings({ us_state })); setBreach(null); toast.success('Saved.'); } catch (e) { toast.error(errorText(e, 'Could not save.')); }
  };
  const url = `${window.location.origin}/legal/student-data/${cfg.school_code}`;
  return (
    <section className={`${card} p-5`} aria-labelledby="state-title">
      <h2 id="state-title" className="flex items-center gap-2 font-bold text-slate-800"><Landmark size={16} /> State student-privacy laws</h2>
      <p className="mt-1 text-sm text-slate-600">Most US states have their own student-privacy rules. Tell us where the school is so the right notices, limits and deadlines apply.</p>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <label className="text-xs font-semibold text-slate-600">State
          <select className={`${input} mt-1 w-32`} value={cfg.us_state} onChange={(e) => setState(e.target.value)}>
            <option value="">Not set</option>{cfg.states.map((s) => <option key={s} value={s}>{s}</option>)}
          </select></label>
        <button className={btn} onClick={() => privacy.usBreachTemplate().then(setBreach).catch((e) => toast.error(errorText(e, 'Could not load.')))}>Breach notice template</button>
      </div>
      {cfg.face_banned && <p className="mt-2 rounded-lg bg-rose-50 p-2 text-sm text-rose-800">Facial recognition is not allowed in New York schools, so it cannot be turned on here.</p>}
      {cfg.face_needs_written_consent && <p className="mt-2 rounded-lg bg-amber-50 p-2 text-sm text-amber-900">This state has a biometric-privacy law that needs written consent and a retention rule. Before using face attendance, get written parental consent and a lawyer's review. The app asks each family and deletes the face when consent is withdrawn.</p>}
      <p className="mt-3 text-sm text-slate-700">Public page for parents and auditors (what data is held, who handles it, the rights families have): <a className="font-semibold text-blue-700" href={url} target="_blank" rel="noreferrer">{url}</a></p>
      {breach && (
        <div className="mt-3 space-y-2">
          <textarea readOnly aria-label="Breach notice template" className={`${input} font-mono`} rows={12} value={breach.template} />
          {breach.rules.map((r) => <p key={r.rule} className="text-sm text-slate-700"><strong>{r.state}, {r.rule}:</strong> {r.detail}</p>)}
          <p className="text-xs text-slate-500">{breach.note}</p>
        </div>
      )}
    </section>
  );
}
