// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';

vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock('@/services/attendanceRegister.service', () => ({ stateCodesApi: { get: vi.fn(), save: vi.fn(), report: vi.fn() } }));

import { axe } from 'vitest-axe';
import * as axeMatchers from 'vitest-axe/matchers';
import { stateCodesApi } from '@/services/attendanceRegister.service';
import StateCodes from './StateCodes';

expect.extend(axeMatchers);
const api = stateCodesApi as unknown as Record<string, ReturnType<typeof vi.fn>>;
const cfg = (code = '') => ({
  statuses: [{ key: 'absent', label: 'Absent', code }, { key: 'late', label: 'Late', code: '' }],
  reasons: [{ key: 'illness', label: 'Illness', code: '' }],
});
beforeEach(() => { vi.clearAllMocks(); cleanup(); });

describe('State attendance codes', () => {
  it('saves the codes the office types', async () => {
    api.get.mockResolvedValue(cfg());
    api.save.mockResolvedValue(cfg('A'));
    render(<StateCodes />);
    fireEvent.change(await screen.findByLabelText('Absent'), { target: { value: 'A' } });
    fireEvent.click(screen.getByText('Save codes'));
    await waitFor(() => expect(api.save).toHaveBeenCalledWith({ statuses: { absent: 'A', late: '' }, reasons: { illness: '' } }));
  });

  it('downloads the state report for the chosen dates', async () => {
    api.get.mockResolvedValue(cfg());
    api.report.mockResolvedValue(undefined);
    render(<StateCodes />);
    await screen.findByText('Save codes');
    fireEvent.change(screen.getByLabelText('From'), { target: { value: '2026-09-01' } });
    fireEvent.change(screen.getByLabelText('To'), { target: { value: '2026-09-30' } });
    fireEvent.click(screen.getByText('Download state report'));
    await waitFor(() => expect(api.report).toHaveBeenCalledWith('2026-09-01', '2026-09-30'));
  });

  it('has no accessibility violations', async () => {
    api.get.mockResolvedValue(cfg());
    const { container } = render(<StateCodes />);
    await screen.findByText('Save codes');
    expect(await axe(container)).toHaveNoViolations();
  });
});
