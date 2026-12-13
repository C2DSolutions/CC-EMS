// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';

vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock('@/services/quiz.service', () => ({
  quizError: (e: any, fallback: string) => e?.response?.data?.error || fallback,
  default: { list: vi.fn(), detail: vi.fn(), addQuestion: vi.fn(), saveQuestion: vi.fn(), deleteQuestion: vi.fn(), setPublished: vi.fn(), mine: vi.fn(), start: vi.fn(), answer: vi.fn(), finish: vi.fn() },
}));

import { axe } from 'vitest-axe';
import * as axeMatchers from 'vitest-axe/matchers';
import quiz from '@/services/quiz.service';
import QuizzesPage from './QuizzesPage';
import StudentQuizPage from '@/pages/portals/student/StudentQuizPage';

expect.extend(axeMatchers);
const s = quiz as unknown as Record<string, ReturnType<typeof vi.fn>>;
beforeEach(() => { vi.clearAllMocks(); cleanup(); });

const question = (over = {}) => ({ id: 'q1', question_text: 'Which part holds the DNA?', options: ['Nucleus', 'Membrane'], correct_index: 0, option_reasons: ['Stores genes.', 'Controls entry.'], explanation: '', is_published: false, position: 1, ...over });
const detail = (qs = [question()]) => ({ id: 'z1', title: 'Cells', topic: 'Cells', subject: 'Biology', is_published: true, questions: qs });
const summary = { id: 'z1', title: 'Cells', topic: 'Cells', subject: 'Biology', difficulty: 'easy', is_published: true, class: 'Grade 5', questions: 2, published_questions: 1 };

describe('Teacher quiz editor', () => {
  it('lists quizzes and opens one with the draft or released state of each question', async () => {
    s.list.mockResolvedValue([summary]);
    s.detail.mockResolvedValue(detail());
    render(<QuizzesPage />);
    expect(await screen.findByText('1 of 2 questions released')).toBeTruthy();
    fireEvent.click(screen.getByText('Edit questions'));
    expect(await screen.findByText('Draft')).toBeTruthy();
    expect(screen.getByText('✔ A. Nucleus')).toBeTruthy();
  });

  it('saves a new question with a reason for every option', async () => {
    s.list.mockResolvedValue([summary]);
    s.detail.mockResolvedValue(detail([]));
    s.addQuestion.mockResolvedValue(question());
    render(<QuizzesPage />);
    fireEvent.click(await screen.findByText('Edit questions'));
    fireEvent.click(await screen.findByText('Add a question'));
    fireEvent.change(screen.getByLabelText('Question'), { target: { value: 'Which part holds the DNA?' } });
    ['Nucleus', 'Membrane', 'Wall', 'Vacuole'].forEach((o, i) => fireEvent.change(screen.getByLabelText(`Option ${'ABCD'[i]}`), { target: { value: o } }));
    fireEvent.change(screen.getByLabelText('Reason for option A'), { target: { value: 'Stores genes.' } });
    fireEvent.click(screen.getByLabelText('Option B is the right answer'));
    fireEvent.click(screen.getByText('Save question'));
    await waitFor(() => expect(s.addQuestion).toHaveBeenCalledWith('z1', expect.objectContaining({ correct_index: 1, options: ['Nucleus', 'Membrane', 'Wall', 'Vacuole'], option_reasons: ['Stores genes.', '', '', ''] })));
  });

  it('releases a question to students', async () => {
    s.list.mockResolvedValue([summary]);
    s.detail.mockResolvedValue(detail());
    s.setPublished.mockResolvedValue(question({ is_published: true }));
    render(<QuizzesPage />);
    fireEvent.click(await screen.findByText('Edit questions'));
    fireEvent.click(await screen.findByText('Release to students'));
    await waitFor(() => expect(s.setPublished).toHaveBeenCalledWith('q1', true));
  });

  it('has no accessibility violations in the editor', async () => {
    s.list.mockResolvedValue([summary]);
    s.detail.mockResolvedValue(detail());
    const { container } = render(<QuizzesPage />);
    fireEvent.click(await screen.findByText('Edit questions'));
    fireEvent.click(await screen.findByText('Add a question'));
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe('Student quiz', () => {
  const attempt = { attempt: 'a1', title: 'Cells', total: 2, questions: [{ id: 'q1', question_text: 'Which part holds the DNA?', options: ['Nucleus', 'Membrane'] }, { id: 'q2', question_text: 'Second?', options: ['Yes', 'No'] }] };
  const mine = [{ id: 'z1', title: 'Cells', subject: 'Biology', topic: 'Cells', questions: 2, attempts: 0, best_score: null, best_total: null }];

  it('shows the right option and every reason after an answer, then the score, and can retry', async () => {
    s.mine.mockResolvedValue(mine);
    s.start.mockResolvedValue(attempt);
    s.answer.mockResolvedValueOnce({ correct: false, correct_index: 0, option_reasons: ['Stores genes.', 'Controls entry.'], explanation: '' })
      .mockResolvedValueOnce({ correct: true, correct_index: 1, option_reasons: ['', 'Right.'], explanation: 'Because.' });
    s.finish.mockResolvedValue({ score: 1, total: 2, answered: 2 });
    render(<StudentQuizPage />);
    fireEvent.click(await screen.findByText('Start'));
    fireEvent.click(await screen.findByLabelText('Option B: Membrane'));
    expect(await screen.findByText('Not quite.')).toBeTruthy();
    expect(screen.getByText('Stores genes.')).toBeTruthy();
    expect(screen.getByText('Controls entry.')).toBeTruthy();
    expect(screen.getByText('Correct')).toBeTruthy();
    fireEvent.click(screen.getByText('Next question'));
    fireEvent.click(await screen.findByLabelText('Option B: No'));
    fireEvent.click(await screen.findByText('See my score'));
    expect(await screen.findByText('1 of 2 correct')).toBeTruthy();
    fireEvent.click(screen.getByText('Try again'));
    await waitFor(() => expect(s.start).toHaveBeenCalledTimes(2));
    expect(s.start).toHaveBeenLastCalledWith('z1');
  });

  it('cannot change an answer once given', async () => {
    s.mine.mockResolvedValue(mine);
    s.start.mockResolvedValue(attempt);
    s.answer.mockResolvedValue({ correct: true, correct_index: 0, option_reasons: ['', ''], explanation: '' });
    render(<StudentQuizPage />);
    fireEvent.click(await screen.findByText('Start'));
    fireEvent.click(await screen.findByLabelText('Option A: Nucleus'));
    await screen.findByText('Right.');
    fireEvent.click(screen.getByLabelText('Option B: Membrane'));
    expect(s.answer).toHaveBeenCalledTimes(1);
  });

  it('has no accessibility violations while answering', async () => {
    s.mine.mockResolvedValue(mine);
    s.start.mockResolvedValue(attempt);
    const { container } = render(<StudentQuizPage />);
    fireEvent.click(await screen.findByText('Start'));
    await screen.findByLabelText('Option A: Nucleus');
    expect(await axe(container)).toHaveNoViolations();
  });
});
