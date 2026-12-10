import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Loader2 } from 'lucide-react';
import privacy, { UsPublic } from '@/services/privacy.service';

/** Public page /legal/student-data/CODE: what student data a school holds, who handles it, and the rights families have
 *  (FERPA, COPPA, PPRA; New York's Parents' Bill of Rights; the public data list Illinois SOPPA asks for). */
export default function StudentDataPage() {
  const { code = '' } = useParams();
  const [d, setD] = useState<UsPublic | null>(null);
  const [error, setError] = useState('');
  useEffect(() => { privacy.usPublic(code).then(setD).catch(() => setError('This page is not available.')); }, [code]);

  return (
    <main className="min-h-screen bg-slate-50 px-4 py-10">
      <div className="max-w-3xl mx-auto">
        <Link to="/login" className="inline-flex items-center gap-1 text-sm font-semibold text-slate-600"><ArrowLeft size={15} /> Sign in</Link>
        <article className="bg-white rounded-xl border border-slate-200 p-6 sm:p-8 mt-4 space-y-6">
          {error && <p className="text-slate-600">{error}</p>}
          {!error && !d && <Loader2 className="animate-spin text-slate-400" />}
          {d && (
            <>
              <header>
                <h1 className="text-2xl font-bold text-slate-900">Student data at {d.school}</h1>
                <p className="text-sm text-slate-600 mt-1">What information is held about students, why, who handles it, and what families can do.</p>
              </header>
              <section aria-labelledby="commit"><h2 id="commit" className="font-bold text-slate-800">Our commitments</h2>
                <ul className="list-disc pl-5 mt-1 text-slate-700">{d.commitments.map((c) => <li key={c}>{c}</li>)}</ul></section>
              <section aria-labelledby="rights"><h2 id="rights" className="font-bold text-slate-800">Your rights</h2>
                <ul className="list-disc pl-5 mt-1 text-slate-700">{d.rights.map((c) => <li key={c}>{c}</li>)}</ul>
                <p className="text-sm text-slate-600 mt-2">Sign in and open Privacy &amp; consent to use them.{d.contact && <> Questions: <strong>{d.contact}</strong>.</>}</p></section>
              {d.parents_bill_of_rights.length > 0 && (
                <section aria-labelledby="bor"><h2 id="bor" className="font-bold text-slate-800">Parents' Bill of Rights for data privacy and security</h2>
                  <ol className="list-decimal pl-5 mt-1 text-slate-700">{d.parents_bill_of_rights.map((c) => <li key={c}>{c}</li>)}</ol></section>
              )}
              <section aria-labelledby="dir"><h2 id="dir" className="font-bold text-slate-800">Directory information</h2>
                <p className="text-slate-700 mt-1">{d.directory.enabled ? `The school may release: ${d.directory.fields.join(', ')}. A family can opt out at any time.` : 'The school does not release directory information.'}</p></section>
              <section aria-labelledby="inv"><h2 id="inv" className="font-bold text-slate-800">Student data collected</h2>
                <table className="w-full text-sm mt-2">
                  <thead><tr className="text-left text-xs text-slate-500 border-b border-slate-200"><th className="py-2">Category</th><th>Data</th><th>Why</th></tr></thead>
                  <tbody>{d.inventory.map((i) => <tr key={i.category} className="border-b border-slate-100 align-top"><td className="py-2 font-semibold">{i.category}</td><td className="py-2 text-slate-700">{i.data}</td><td className="py-2 text-slate-600">{i.purpose}</td></tr>)}</tbody>
                </table></section>
              {d.school_register.length > 0 && (
                <section aria-labelledby="reg"><h2 id="reg" className="font-bold text-slate-800">The school's own register</h2>
                  <ul className="mt-1 text-sm text-slate-700 space-y-1">{d.school_register.map((e) => <li key={e.name}><strong>{e.name}</strong>: {e.purpose}. Kept: {e.retention || 'see school'}.</li>)}</ul></section>
              )}
              <section aria-labelledby="sp"><h2 id="sp" className="font-bold text-slate-800">Service providers</h2>
                <ul className="mt-1 text-sm text-slate-700 space-y-1">{d.service_providers.map((p) => <li key={p.name}><strong>{p.name}</strong>: {p.purpose}{p.optional ? ' (only if the school switches it on)' : ''}.</li>)}</ul></section>
            </>
          )}
        </article>
      </div>
    </main>
  );
}
