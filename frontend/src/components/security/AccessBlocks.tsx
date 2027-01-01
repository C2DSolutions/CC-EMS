import { useEffect, useState } from 'react';
import { SlidersHorizontal } from 'lucide-react';
import { toast } from 'sonner';
import security, { AccessBlocksData, Person } from '@/services/security.service';

const GROUPED = ['student', 'parent', 'teacher'];
const errorText = (e: any, fallback: string) => e?.response?.data?.error || fallback;

/** The people list and this card share one copy of what is switched off. */
export function useAccessBlocks() {
  const [data, setData] = useState<AccessBlocksData | null>(null);
  const [saving, setSaving] = useState(false);
  useEffect(() => { security.accessBlocks().then(setData).catch(() => undefined); }, []);
  const save = async (target: { group?: string; user?: string }, blocked: string[]) => {
    setSaving(true);
    try { setData(await security.saveAccessBlocks({ ...target, blocked })); toast.success('Saved. It applies at once.'); }
    catch (e) { toast.error(errorText(e, 'Could not save.')); }
    finally { setSaving(false); }
  };
  return { data, saving, save };
}

const flip = (list: string[], key: string) => (list.includes(key) ? list.filter((k) => k !== key) : [...list, key]);

function Boxes({ data, blocked, disabled, label, onChange }: { data: AccessBlocksData; blocked: string[]; disabled: boolean; label: string; onChange: (next: string[]) => void }) {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1.5" role="group" aria-label={label}>
      {data.features.map((f) => (
        <label key={f.key} className="inline-flex items-center gap-1.5 text-xs text-slate-700">
          <input type="checkbox" checked={!blocked.includes(f.key)} disabled={disabled} onChange={() => onChange(flip(blocked, f.key))} />
          <span className={blocked.includes(f.key) ? 'text-rose-700 font-semibold' : ''}>{f.label}</span>
        </label>
      ))}
    </div>
  );
}

/** Switch features off for everyone in a group. A tick means the feature is on. */
export function GroupBlocks({ blocks }: { blocks: ReturnType<typeof useAccessBlocks> }) {
  const { data, saving, save } = blocks;
  const [open, setOpen] = useState(false);
  if (!data) return null;
  return (
    <div className="border-b border-slate-100 p-4">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="inline-flex items-center gap-1.5 text-sm font-bold text-slate-800">
        <SlidersHorizontal size={14} /> Features for whole groups
      </button>
      {open && (
        <div className="mt-3 space-y-3">
          <p className="text-xs text-slate-500">Untick a feature to switch it off. Administrators always keep everything.</p>
          {Object.entries(data.group_labels).map(([group, label]) => (
            <div key={group} className="rounded-lg border border-slate-200 p-3">
              <p className="mb-2 text-xs font-bold text-slate-600">{label}</p>
              <Boxes data={data} label={label} blocked={data.groups[group] || []} disabled={saving} onChange={(next) => save({ group }, next)} />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/** One person's own switches, on top of their group's. */
export function PersonBlocks({ person, blocks }: { person: Person; blocks: ReturnType<typeof useAccessBlocks> }) {
  const { data, saving, save } = blocks;
  if (!data) return null;
  const group = GROUPED.includes(person.role) ? person.role : 'staff';
  const forGroup = data.groups[group] || [];
  return (
    <div className="rounded-lg bg-slate-50 p-3">
      <p className="mb-2 text-xs text-slate-600">Features for <b>{person.name}</b>. Untick to switch off.
        {forGroup.length > 0 && ` Already off for ${data.group_labels[group]}: ${data.features.filter((f) => forGroup.includes(f.key)).map((f) => f.label).join(', ')}.`}</p>
      <Boxes data={data} label={`Features for ${person.name}`} blocked={data.people[person.id] || []} disabled={saving} onChange={(next) => save({ user: person.id }, next)} />
    </div>
  );
}
