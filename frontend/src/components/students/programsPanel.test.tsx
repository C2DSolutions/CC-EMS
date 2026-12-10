// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { axe } from 'vitest-axe';
import * as axeMatchers from 'vitest-axe/matchers';

vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock('@/services/household.service', () => ({ default: { programInfo: vi.fn(), saveProgramInfo: vi.fn() } }));
import householdService from '@/services/household.service';
import ProgramsPanel from './ProgramsPanel';

expect.extend(axeMatchers);
const h = householdService as unknown as Record<string, ReturnType<typeof vi.fn>>;
const info = (over = {}) => ({
  hispanic_latino: null, race: [], english_learner: false, home_language: '', has_iep: false, iep_review_date: null, has_504: false, plan_504_review_date: null,
  lunch_status: '', homeless: false, foster_care: false, military_connected: false, migrant: false,
  race_choices: [{ key: 'white', label: 'White' }, { key: 'asian', label: 'Asian' }], ...over,
});
beforeEach(() => { vi.clearAllMocks(); cleanup(); });

describe('Programs and reporting data', () => {
  it('saves what the administrator ticks, without sending the list of choices back', async () => {
    h.programInfo.mockResolvedValue(info());
    h.saveProgramInfo.mockResolvedValue(info({ has_iep: true, race: ['asian'] }));
    render(<ProgramsPanel studentId="s1" canEdit />);
    fireEvent.click(await screen.findByLabelText('Has an IEP (Individualized Education Program)'));
    fireEvent.click(screen.getByLabelText('Asian'));
    fireEvent.click(screen.getByText('Save'));
    await waitFor(() => expect(h.saveProgramInfo).toHaveBeenCalled());
    const body = h.saveProgramInfo.mock.calls[0][1];
    expect(body.has_iep).toBe(true);
    expect(body.race).toEqual(['asian']);
    expect('race_choices' in body).toBe(false);
  });

  it('leaves race and ethnicity blank by default (a family may decline)', async () => {
    h.programInfo.mockResolvedValue(info());
    render(<ProgramsPanel studentId="s1" canEdit />);
    expect(((await screen.findByLabelText('Not reported')) as HTMLInputElement).checked).toBe(true);
  });

  it('read-only for the counsellor: fields are disabled and there is no Save', async () => {
    h.programInfo.mockResolvedValue(info({ has_504: true }));
    render(<ProgramsPanel studentId="s1" canEdit={false} />);
    expect(((await screen.findByLabelText('Has a Section 504 plan')) as HTMLInputElement).disabled).toBe(true);
    expect(screen.queryByText('Save')).toBeNull();
  });

  it('explains when the person may not see it', async () => {
    h.programInfo.mockRejectedValue(new Error('403'));
    render(<ProgramsPanel studentId="s1" canEdit={false} />);
    expect(await screen.findByText(/only available to school administrators/)).toBeTruthy();
  });

  it('has no detectable accessibility violations', async () => {
    h.programInfo.mockResolvedValue(info());
    const { container } = render(<ProgramsPanel studentId="s1" canEdit />);
    await screen.findByText('Programs and reporting data');
    expect(await axe(container)).toHaveNoViolations();
  });
});
