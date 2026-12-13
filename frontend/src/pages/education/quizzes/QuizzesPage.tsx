import { useEffect, useState } from 'react';
import { toast } from 'sonner';
import { ClipboardCheck, Plus, Trash2 } from 'lucide-react';
import quizService, { quizError, type QuizDetail, type QuizQuestionFull, type QuizSummary } from '@/services/quiz.service';

const card = 'rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-700 dark:bg-slate-800';
const input = 'w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm dark:bg-slate-700 dark:text-white';
const btn = 'rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-semibold text-slate-700 dark:text-slate-200';
const LETTERS = 'ABCDEF';
const blank = () => ({ question_text: '', options: ['', '', '', ''], correct_index: 0, option_reasons: ['', '', '', ''] });

/** Teachers and the office: write multiple-choice questions with a reason for every option, and release them one at a time. */
export default function QuizzesPage() {
  const [list, setList] = useState<QuizSummary[] | null>(null);
  const [open, setOpen] = useState<QuizDetail | null>(null);

  const loadList = () => quizService.list().then(setList).catch(() => setList([]));
  const loadOpen = (id: string) => quizService.detail(id).then(setOpen).catch((e) => toast.error(quizError(e, 'Could not open the quiz.')));
  useEffect(() => { loadList(); }, []);

  return (
    <div className="space-y-4">
      <h1 className="flex items-center gap-2 text-2xl font-bold dark:text-white"><ClipboardCheck className="h-6 w-6" /> Quizzes</h1>
      <p className="text-sm text-slate-600 dark:text-slate-300">Write questions with a reason for each option. Students only see the questions you have released, and only once the quiz is published to their class.</p>
      {!open ? (
        list === null ? null : list.length === 0 ? <p className={`${card} text-sm text-slate-500`}>No quizzes yet. Generate one with the AI assistant, then edit it here.</p> : (
          <ul className="grid gap-3 sm:grid-cols-2">
            {list.map((q) => (
              <li key={q.id} className={card}>
                <p className="font-semibold text-slate-800 dark:text-white">{q.title}</p>
                <p className="text-sm text-slate-500">{q.subject}{q.class ? ` · ${q.class}` : ''} · {q.is_published ? 'Published to class' : 'Not published to a class'}</p>
                <p className="text-xs text-slate-500">{q.published_questions} of {q.questions} questions released</p>
                <button className={`${btn} mt-3`} onClick={() => loadOpen(q.id)}>Edit questions</button>
              </li>
            ))}
          </ul>
        )
      ) : <Editor quiz={open} reload={() => loadOpen(open.id)} close={() => { setOpen(null); loadList(); }} />}
    </div>
  );
}

function Editor({ quiz, reload, close }: { quiz: QuizDetail; reload: () => void; close: () => void }) {
  const [draft, setDraft] = useState<(typeof blank extends () => infer T ? T : never) | null>(null);
  const [editing, setEditing] = useState<string | null>(null);

  const save = async () => {
    if (!draft) return;
    try {
      if (editing) await quizService.saveQuestion(editing, draft); else await quizService.addQuestion(quiz.id, draft);
      toast.success('Saved.'); setDraft(null); setEditing(null); reload();
    } catch (e) { toast.error(quizError(e, 'Could not save.')); }
  };
  const edit = (q: QuizQuestionFull) => {
    setEditing(q.id);
    setDraft({ question_text: q.question_text, options: [...q.options], correct_index: q.correct_index ?? 0, option_reasons: q.options.map((_, i) => q.option_reasons[i] || '') });
  };
  const toggle = async (q: QuizQuestionFull) => { try { await quizService.setPublished(q.id, !q.is_published); reload(); } catch (e) { toast.error(quizError(e, 'Could not change this.')); } };
  const remove = async (q: QuizQuestionFull) => { if (!window.confirm('Delete this question?')) return; try { await quizService.deleteQuestion(q.id); reload(); } catch (e) { toast.error(quizError(e, 'Could not delete.')); } };

  const set = (patch: Partial<NonNullable<typeof draft>>) => setDraft({ ...draft!, ...patch });
  const setOption = (n: number, v: string) => set({ options: draft!.options.map((o, i) => (i === n ? v : o)) });
  const setReason = (n: number, v: string) => set({ option_reasons: draft!.option_reasons.map((o, i) => (i === n ? v : o)) });

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-bold dark:text-white">{quiz.title}</h2>
        <div className="flex gap-2">
          {!draft && <button className={`${btn} inline-flex items-center gap-1`} onClick={() => { setEditing(null); setDraft(blank()); }}><Plus size={14} /> Add a question</button>}
          <button className={btn} onClick={close}>Back</button>
        </div>
      </div>

      {draft && (
        <section className={`${card} space-y-3`} aria-label="Question editor">
          <label className="block text-sm font-semibold">Question
            <textarea className={`${input} mt-1`} rows={2} value={draft.question_text} onChange={(e) => set({ question_text: e.target.value })} />
          </label>
          <fieldset className="space-y-2">
            <legend className="text-sm font-semibold">Options, the right one, and why each is right or wrong</legend>
            {draft.options.map((o, n) => (
              <div key={n} className="grid gap-2 sm:grid-cols-[auto_1fr_1.4fr] sm:items-center">
                <label className="flex items-center gap-1 text-sm font-bold">
                  <input type="radio" name="correct" checked={draft.correct_index === n} onChange={() => set({ correct_index: n })} aria-label={`Option ${LETTERS[n]} is the right answer`} /> {LETTERS[n]}
                </label>
                <input className={input} aria-label={`Option ${LETTERS[n]}`} placeholder={`Option ${LETTERS[n]}`} value={o} onChange={(e) => setOption(n, e.target.value)} />
                <input className={input} aria-label={`Reason for option ${LETTERS[n]}`} placeholder="Why it is right or wrong" value={draft.option_reasons[n]} onChange={(e) => setReason(n, e.target.value)} />
              </div>
            ))}
          </fieldset>
          <div className="flex gap-2">
            <button className="rounded-lg bg-slate-800 px-3 py-1.5 text-sm font-semibold text-white" onClick={save}>Save question</button>
            <button className={btn} onClick={() => { setDraft(null); setEditing(null); }}>Cancel</button>
          </div>
        </section>
      )}

      {quiz.questions.length === 0 && !draft ? <p className={`${card} text-sm text-slate-500`}>No questions yet.</p> : (
        <ol className="space-y-2">
          {quiz.questions.map((q, n) => (
            <li key={q.id} className={card}>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <p className="font-semibold text-slate-800 dark:text-white">{n + 1}. {q.question_text}</p>
                <span className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${q.is_published ? 'bg-emerald-100 text-emerald-800' : 'bg-slate-100 text-slate-700'}`}>{q.is_published ? 'Released' : 'Draft'}</span>
              </div>
              <ul className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                {q.options.map((o, i) => <li key={i}>{q.correct_index === i ? '✔ ' : ''}{LETTERS[i]}. {o}</li>)}
              </ul>
              <div className="mt-2 flex gap-2">
                <button className={btn} onClick={() => toggle(q)}>{q.is_published ? 'Hide from students' : 'Release to students'}</button>
                <button className={btn} onClick={() => edit(q)}>Edit</button>
                <button className={`${btn} inline-flex items-center gap-1`} onClick={() => remove(q)} aria-label={`Delete question ${n + 1}`}><Trash2 size={13} /> Delete</button>
              </div>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
