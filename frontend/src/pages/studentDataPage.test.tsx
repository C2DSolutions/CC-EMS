// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';

vi.mock('@/services/privacy.service', () => ({ default: { usPublic: vi.fn() } }));
import { axe } from 'vitest-axe';
import * as axeMatchers from 'vitest-axe/matchers';
import privacy from '@/services/privacy.service';
import StudentDataPage from './StudentDataPage';

expect.extend(axeMatchers);
const p = privacy as unknown as Record<string, ReturnType<typeof vi.fn>>;
const data = (over = {}) => ({
  school: 'Hillside School', state: 'NY', commitments: ['No student information is sold'], rights: ['Look at your child\'s education record (FERPA)'], contact: 'privacy@hillside.test',
  updated: null, parents_bill_of_rights: ['Data cannot be sold'], directory: { enabled: true, fields: ['Name'] },
  inventory: [{ category: 'Health', data: 'Allergies', purpose: 'Safety' }], school_register: [], service_providers: [{ name: 'Render', purpose: 'Hosting', data: 'All', location: 'US', optional: false }], ...over,
});
const show = () => render(<MemoryRouter initialEntries={['/legal/student-data/HSS']}><Routes><Route path="/legal/student-data/:code" element={<StudentDataPage />} /></Routes></MemoryRouter>);
beforeEach(() => { vi.clearAllMocks(); cleanup(); });

describe('Public student data page', () => {
  it('lists what is held, the providers, the rights and the New York bill of rights', async () => {
    p.usPublic.mockResolvedValue(data());
    show();
    expect(await screen.findByText('Student data at Hillside School')).toBeTruthy();
    expect(screen.getByText('Allergies')).toBeTruthy();
    expect(screen.getByText(/Render/)).toBeTruthy();
    expect(screen.getByText(/Parents' Bill of Rights/)).toBeTruthy();
    expect(screen.getByText(/may release: Name/)).toBeTruthy();
  });
  it('leaves the bill of rights out for other states and says when the school does not release a directory', async () => {
    p.usPublic.mockResolvedValue(data({ parents_bill_of_rights: [], directory: { enabled: false, fields: [] } }));
    show();
    await screen.findByText('Student data at Hillside School');
    expect(screen.queryByText(/Parents' Bill of Rights/)).toBeNull();
    expect(screen.getByText(/does not release directory information/)).toBeTruthy();
  });
  it('says so when the school is not found', async () => {
    p.usPublic.mockRejectedValue(new Error('404'));
    show();
    expect(await screen.findByText('This page is not available.')).toBeTruthy();
  });
  it('has no detectable accessibility violations', async () => {
    p.usPublic.mockResolvedValue(data());
    const { container } = show();
    await screen.findByText('Student data at Hillside School');
    expect(await axe(container)).toHaveNoViolations();
  });
});
