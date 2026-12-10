// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { axe } from 'vitest-axe';
import * as axeMatchers from 'vitest-axe/matchers';

vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock('@/services/imports.service', () => ({
  errorText: (e: any, f: string) => e?.response?.data?.error || f,
  default: { rosterImport: vi.fn() },
}));
import imports from '@/services/imports.service';
import OneRosterImport from './OneRosterImport';

expect.extend(axeMatchers);
const i = imports as unknown as Record<string, ReturnType<typeof vi.fn>>;
const report = (over = {}) => ({ committed: false, counts: { classes: 1, teachers: 1, students: 2 }, warnings: ['1 teacher(s) have no email address'], not_read: ['Parents and guardians'], skipped: {}, ...over });
const pick = () => fireEvent.change(screen.getByLabelText('OneRoster zip'), { target: { files: [new File(['x'], 'r.zip', { type: 'application/zip' })] } });
beforeEach(() => { vi.clearAllMocks(); cleanup(); });

describe('OneRoster import', () => {
  it('checks first, shows warnings, and only then offers the import', async () => {
    i.rosterImport.mockResolvedValueOnce(report()).mockResolvedValueOnce(report({ committed: true, results: { classes: { added: 1, skipped: 0, failed: 0, problems: [] } } }));
    const onLoaded = vi.fn();
    render(<OneRosterImport onLoaded={onLoaded} />);
    const importBtn = screen.getByText('Import') as HTMLButtonElement;
    expect(importBtn.disabled).toBe(true);
    pick();
    fireEvent.click(screen.getByText('Check the file'));
    expect(await screen.findByText(/Found: 1 classes, 1 teachers, 2 students/)).toBeTruthy();
    expect(screen.getByText(/no email address/)).toBeTruthy();
    expect(importBtn.disabled).toBe(false);
    fireEvent.click(importBtn);
    await waitFor(() => expect(i.rosterImport).toHaveBeenLastCalledWith(expect.any(File), true));
    expect(await screen.findByText(/classes: 1 added/)).toBeTruthy();
    expect(onLoaded).toHaveBeenCalled();
  });
  it('has no detectable accessibility violations', async () => {
    const { container } = render(<OneRosterImport />);
    expect(await axe(container)).toHaveNoViolations();
  });
});
