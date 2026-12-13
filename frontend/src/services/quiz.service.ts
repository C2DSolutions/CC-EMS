import api from './api';

const BASE = '/auth/exams/quizzes/';

export interface QuizSummary { id: string; title: string; topic: string; subject: string; difficulty: string; is_published: boolean; class: string; questions: number; published_questions: number }
export interface QuizQuestionFull {
  id: string; question_text: string; options: string[]; correct_index: number | null; option_reasons: string[]; explanation: string; is_published: boolean; position: number;
}
export interface QuizDetail { id: string; title: string; topic: string; subject: string; is_published: boolean; questions: QuizQuestionFull[] }
export interface QuestionBody { question_text: string; options: string[]; correct_index: number; option_reasons: string[] }

export interface MyQuiz { id: string; title: string; subject: string; topic: string; questions: number; attempts: number; best_score: number | null; best_total: number | null }
export interface PlayQuestion { id: string; question_text: string; options: string[] }
export interface Attempt { attempt: string; title: string; total: number; questions: PlayQuestion[] }
export interface Feedback { correct: boolean; correct_index: number | null; option_reasons: string[]; explanation: string }
export interface Finished { score: number; total: number; answered: number }

const quizService = {
  list: () => api.get(BASE).then((r) => r.data as QuizSummary[]),
  detail: (id: string) => api.get(`${BASE}${id}/`).then((r) => r.data as QuizDetail),
  addQuestion: (quiz: string, body: QuestionBody) => api.post(`${BASE}${quiz}/questions/`, body).then((r) => r.data as QuizQuestionFull),
  saveQuestion: (id: string, body: QuestionBody) => api.put(`${BASE}questions/${id}/`, body).then((r) => r.data as QuizQuestionFull),
  deleteQuestion: (id: string) => api.delete(`${BASE}questions/${id}/`),
  setPublished: (id: string, is_published: boolean) => api.patch(`${BASE}questions/${id}/publish/`, { is_published }).then((r) => r.data as QuizQuestionFull),

  mine: () => api.get(`${BASE}mine/`).then((r) => r.data as MyQuiz[]),
  start: (quiz: string) => api.post(`${BASE}attempts/`, { quiz }).then((r) => r.data as Attempt),
  answer: (attempt: string, question: string, choice: number) => api.post(`${BASE}attempts/${attempt}/answer/`, { question, choice }).then((r) => r.data as Feedback),
  finish: (attempt: string) => api.post(`${BASE}attempts/${attempt}/finish/`, {}).then((r) => r.data as Finished),
};

export const quizError = (e: unknown, fallback: string) => (e as { response?: { data?: { error?: string } } })?.response?.data?.error || fallback;
export default quizService;
