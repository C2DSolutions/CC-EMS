import { useEffect, useState } from 'react';
import { School } from 'lucide-react';
import api, { ACTIVE_SCHOOL_KEY } from '@/services/api';

type Tenant = { id: string; name: string };

/** For a parent with children in more than one school: choose which school's records to see. Hidden when there is only one. */
export default function SchoolSwitcher() {
  const [schools, setSchools] = useState<Tenant[]>([]);
  const [current, setCurrent] = useState('');

  useEffect(() => {
    api.get('/tenants/mine/')
      .then((r) => {
        const data = r.data as { tenants?: Tenant[]; current?: string | null };
        setSchools(data.tenants || []);
        setCurrent(data.current || '');
      })
      .catch(() => setSchools([]));
  }, []);

  if (schools.length < 2) return null;

  const choose = (id: string) => {
    try {
      localStorage.setItem(ACTIVE_SCHOOL_KEY, id);
      localStorage.removeItem('portal.child');   // the remembered child belongs to the other school
    } catch {
      return;
    }
    window.location.reload();
  };

  return (
    <label className="flex items-center gap-2 text-xs font-semibold text-slate-600">
      <School className="h-4 w-4" aria-hidden="true" />
      <span>School</span>
      <select
        id="parent-school-switcher"
        value={current}
        onChange={(e) => choose(e.target.value)}
        className="rounded-lg border border-slate-200 bg-white px-2 py-1 text-xs text-slate-800"
      >
        {schools.map((s) => (
          <option key={s.id} value={s.id}>{s.name}</option>
        ))}
      </select>
    </label>
  );
}
