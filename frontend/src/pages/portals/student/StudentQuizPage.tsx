import { useEffect, useState } from 'react';
import { toast } from 'sonner';
import { ClipboardCheck, Loader2 } from 'lucide-react';
import quizService, { quizError, type Attempt, type Feedback, type Finished, type MyQuiz } from '@/services/quiz.service';

const card = 'rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-700 dark:bg-slate-800';
const LETTERS = 'ABCDEF';

/** Student: pick a quiz, answer one question at a time, see the right option and why straight away, get a score, and try again. */
export default function StudentQuizPage() {
  const [quizzes, setQuizzes] = useState<MyQuiz[] | null>(null);
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const [quizId, setQuizId] = useState('');        // so "Try again" starts a fresh attempt of the same quiz

  const load = () => quizService.mine().then(setQuizzes).catch(() => setQuizzes([]));
  useEffect(() => { load(); }, []);

  const start = async (id: string) => {
    try { setAttempt(await quizService.start(id)); setQuizId(id); } catch (e) { toast.error(quizError(e, 'Could not start the quiz.')); }
  };

  if (attempt) return <Player key={attempt.attempt} attempt={attempt} onRetry={() => start(quizId)} onClose={() => { setAttempt(null); load(); }} />;

  return (
    <div className="space-y-4">
      <h1 className="flex items-center gap-2 text-2xl font-bold dark:text-white"><ClipboardCheck className="h-6 w-6" /> Quizzes</h1>
      {quizzes === null ? <Loader2 className="h-5 w-5 animate-spin" aria-label="Loading" /> : quizzes.length === 0 ? (
        <p className={`${card} text-sm text-slate-500`}>No quizzes from your teachers yet.</p>
      ) : (
        <ul className="grid gap-3 sm:grid-cols-2">
          {quizzes.map((q) => (
            <li key={q.id} className={card}>
              <p className="font-semibold text-slate-800 dark:text-white">{q.title}</p>
              <p className="text-sm text-slate-500">{q.subject} · {q.questions} questions</p>
              <p className="mt-1 text-xs text-slate-500">{q.attempts === 0 ? 'Not tried yet' : `Tried ${q.attempts} time${q.attempts === 1 ? '' : 's'}. Best ${q.best_score} of ${q.best_total}`}</p>
              <button className="mt-3 rounded-lg bg-emerald-700 px-3 py-1.5 text-sm font-semibold text-white" onClick={() => start(q.id)}>{q.attempts === 0 ? 'Start' : 'Try again'}</button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Player({ attempt, onRetry, onClose }: { attempt: Attempt; onRetry: () => void; onClose: () => void }) {
  const [i, setI] = useState(0);
  const [feedback, setFeedback] = useState<Feedback | null>(null);
  const [picked, setPicked] = useState<number | null>(null);
  const [result, setResult] = useState<Finished | null>(null);
  const q = attempt.questions[i];

  const pick = async (choice: number) => {
    if (picked !== null) return;
    setPicked(choice);
    try { setFeedback(await quizService.answer(attempt.attempt, q.id, choice)); } catch (e) { setPicked(null); toast.error(quizError(e, 'Could not save the answer.')); }
  };
  const next = async () => {
    if (i + 1 < attempt.questions.length) { setI(i + 1); setPicked(null); setFeedback(null); return; }
    try { setResult(await quizService.finish(attempt.attempt)); } catch (e) { toast.error(quizError(e, 'Could not finish the quiz.')); }
  };

  if (result) {
    return (
      <div className={`${card} mx-auto max-w-xl text-center`}>
        <h1 className="text-xl font-bold dark:text-white">{attempt.title}</h1>
        <p className="mt-3 text-3xl font-extrabold text-emerald-700" role="status">{result.score} of {result.total} correct</p>
        <div className="mt-4 flex justify-center gap-2">
          <button className="rounded-lg bg-emerald-700 px-3 py-1.5 text-sm font-semibold text-white" onClick={onRetry}>Try again</button>
          <button className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-semibold" onClick={onClose}>Back to quizzes</button>
        </div>
      </div>
    );
  }

  return (
    <div className={`${card} mx-auto max-w-2xl`}>
      <p className="text-xs font-semibold text-slate-500">{attempt.title} · Question {i + 1} of {attempt.questions.length}</p>
      <h1 className="mt-1 text-lg font-bold dark:text-white">{q.question_text}</h1>
      <ul className="mt-3 space-y-2">
        {q.options.map((o, n) => {
          const right = feedback && feedback.correct_index === n;
          const wrong = feedback && picked === n && !feedback.correct;
          return (
            <li key={n}>
              <button disabled={picked !== null} onClick={() => pick(n)} aria-label={`Option ${LETTERS[n]}: ${o}`}
                className={`w-full rounded-lg border px-3 py-2 text-left text-sm ${right ? 'border-emerald-600 bg-emerald-50 text-emerald-900' : wrong ? 'border-rose-600 bg-rose-50 text-rose-900' : 'border-slate-300 hover:bg-slate-50'}`}>
                <span className="font-bold">{LETTERS[n]}.</span> {o}
                {right && <span className="ml-2 text-xs font-bold">Correct</span>}
                {wrong && <span className="ml-2 text-xs font-bold">Your answer</span>}
              </button>
              {feedback && feedback.option_reasons[n] && <p className="ml-6 mt-1 text-xs text-slate-600 dark:text-slate-300">{feedback.option_reasons[n]}</p>}
            </li>
          );
        })}
      </ul>
      {feedback && (
        <div className="mt-3 space-y-2" role="status">
          <p className={`text-sm font-bold ${feedback.correct ? 'text-emerald-700' : 'text-rose-700'}`}>{feedback.correct ? 'Right.' : 'Not quite.'}</p>
          {feedback.explanation && <p className="text-sm text-slate-700 dark:text-slate-200">{feedback.explanation}</p>}
          <button className="rounded-lg bg-emerald-700 px-3 py-1.5 text-sm font-semibold text-white" onClick={next}>{i + 1 < attempt.questions.length ? 'Next question' : 'See my score'}</button>
        </div>
      )}
    </div>
  );
}
