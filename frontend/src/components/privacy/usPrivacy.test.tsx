// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';

vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock('@/services/privacy.service', () => ({
  errorText: (e: any, fallback: string) => e?.response?.data?.error || fallback,
  default: {
    usSettings: vi.fn(), saveUsSettings: vi.fn(), usStudents: vi.fn(), saveUsStudent: vi.fn(), usDirectoryCsv: vi.fn(), usDisclosures: vi.fn(), addUsDisclosure: vi.fn(),
    usAmendments: vi.fn(), decideAmendment: vi.fn(), usCoppa: vi.fn(), usMine: vi.fn(), usDirectoryChoice: vi.fn(), usAskAmendment: vi.fn(),
    usAmendmentFollowUp: vi.fn(), scheduleHearing: vi.fn(), usRecord: vi.fn(), usBreachTemplate: vi.fn(),
  },
}));

import { axe } from 'vitest-axe';
import * as axeMatchers from 'vitest-axe/matchers';
import privacy from '@/services/privacy.service';
import UsPrivacyPanel from './UsPrivacyPanel';
import UsFamilyRights from './UsFamilyRights';

expect.extend(axeMatchers);
const p = privacy as unknown as Record<string, ReturnType<typeof vi.fn>>;
const settings = (over = {}) => ({
  directory_enabled: false, directory_fields: [], fields: [{ key: 'name', label: 'Name' }, { key: 'grade_level', label: 'Grade level' }], annual_notice_at: null,
  coppa_authorised: false, coppa_authorised_at: null, coppa_contact: '', commitments: [], opted_out: 0, ppra_topics: [],
  school_code: 'HSS', us_state: '', states: ['IL', 'NY'], face_banned: false, face_needs_written_consent: false, ...over,
});
const amendment = (over = {}) => ({
  id: 'a1', student: 'Amy Pupil', student_id: 'S1', student_pk: 'p1', record: 'Behaviour note', requested_change: 'Wrong pupil', status: 'open', status_label: 'Received',
  due_date: '2027-01-20', overdue: false, decision_note: '', family_statement: '', requester: 'Mum', created_at: '2026-12-05T00:00:00Z', decided_at: null, ...over,
});
const child = (over = {}) => ({ id: 'c1', name: 'Amy Pupil', student_id: 'S1', age: 9, rights_holder: 'parent', you_hold_rights: true, directory_opt_out: false, amendments: [], disclosures: [], ...over });
const mine = (kids: unknown[], over = {}) => ({ children: kids, directory_enabled: true, directory_fields: ['Name'], annual_notice_at: null, amendment_days: 45, coppa_contact: '', commitments: ['No sale of data'], ...over });

function adminMocks() {
  p.usSettings.mockResolvedValue(settings());
  p.usStudents.mockResolvedValue({ students: [{ id: 's1', student_id: 'S1', name: 'Amy Pupil', age: 19, directory_opt_out: false, parent_keeps_rights: false, rights_holder: 'student' }], total: 1 });
  p.usAmendments.mockResolvedValue({ requests: [amendment()], open: 1, overdue: 0 });
  p.usDisclosures.mockResolvedValue({ disclosures: [], bases: [{ key: 'transfer', label: 'Another school' }, { key: 'other', label: 'Other' }] });
  p.usCoppa.mockResolvedValue({ authorised: false, authorised_at: null, contact: '', count: 2, students: [], collected: ['Name'], blocked_without_authorisation: ['The AI assistant'], retention: 'Set by the school.' });
}

beforeEach(() => { vi.clearAllMocks(); cleanup(); });

describe('Admin US privacy panel', () => {
  it('turning the directory on picks safe starter fields and saves', async () => {
    adminMocks();
    p.saveUsSettings.mockResolvedValue(settings({ directory_enabled: true, directory_fields: ['name', 'grade_level'] }));
    render(<UsPrivacyPanel />);
    fireEvent.click(await screen.findByLabelText('This school releases directory information'));
    await waitFor(() => expect(p.saveUsSettings).toHaveBeenCalledWith({ directory_enabled: true, directory_fields: ['name', 'grade_level'] }));
    expect(await screen.findByText('Fields in the directory')).toBeTruthy();
  });

  it('shows who holds the rights and lets the office record a dependent student', async () => {
    adminMocks();
    p.saveUsStudent.mockResolvedValue({});
    render(<UsPrivacyPanel />);
    expect(await screen.findByText('Student (18+)')).toBeTruthy();
    fireEvent.click(screen.getByLabelText('Amy Pupil is a dependent student'));
    await waitFor(() => expect(p.saveUsStudent).toHaveBeenCalledWith({ student: 's1', parent_keeps_rights: true }));
  });

  it('a denial needs a note before it is sent', async () => {
    adminMocks();
    p.decideAmendment.mockResolvedValue(amendment({ status: 'denied' }));
    render(<UsPrivacyPanel />);
    await screen.findByText(/Amy Pupil · Behaviour note/);
    fireEvent.change(screen.getByLabelText('Decision note for Amy Pupil'), { target: { value: 'The note matches the incident report.' } });
    fireEvent.click(screen.getByText('Deny'));
    await waitFor(() => expect(p.decideAmendment).toHaveBeenCalledWith('a1', 'denied', 'The note matches the incident report.'));
  });

  it('COPPA authorisation sends the contact and warns that the AI is held back until then', async () => {
    adminMocks();
    p.saveUsSettings.mockResolvedValue(settings());
    render(<UsPrivacyPanel />);
    fireEvent.change(await screen.findByPlaceholderText('privacy@yourschool.org'), { target: { value: 'privacy@school.org' } });
    fireEvent.click(screen.getByText('The school authorises educational use'));
    await waitFor(() => expect(p.saveUsSettings).toHaveBeenCalledWith({ coppa_authorised: true, coppa_contact: 'privacy@school.org' }));
    expect(screen.getByText(/cannot use the AI assistant/)).toBeTruthy();
  });
});

describe('Family rights (FERPA)', () => {
  it('lets the parent opt a child out of the directory and ask for a correction', async () => {
    p.usMine.mockResolvedValue(mine([child()]));
    p.usDirectoryChoice.mockResolvedValue({});
    p.usAskAmendment.mockResolvedValue({ message: 'Request received.' });
    render(<UsFamilyRights />);
    fireEvent.click(await screen.findByLabelText(/Do not include Amy Pupil in the school directory/));
    await waitFor(() => expect(p.usDirectoryChoice).toHaveBeenCalledWith('c1', true));
    fireEvent.change(screen.getByPlaceholderText(/behaviour note/), { target: { value: 'Behaviour note' } });
    fireEvent.change(screen.getAllByRole('textbox')[1], { target: { value: 'It was another pupil' } });
    fireEvent.click(screen.getByText('Ask for a correction'));
    await waitFor(() => expect(p.usAskAmendment).toHaveBeenCalledWith('c1', 'Behaviour note', 'It was another pupil'));
  });

  it('a parent whose child is now 18 sees the rights moved to the student and no action buttons', async () => {
    p.usMine.mockResolvedValue(mine([child({ age: 19, rights_holder: 'student', you_hold_rights: false })]));
    render(<UsFamilyRights />);
    expect(await screen.findByText(/now belong to the student/)).toBeTruthy();
    expect(screen.queryByText('Ask for a correction')).toBeNull();
    expect(screen.queryByText('Download the education record')).toBeNull();
  });

  it('after a denial the family can ask for a hearing', async () => {
    p.usMine.mockResolvedValue(mine([child({ amendments: [amendment({ status: 'denied', status_label: 'Denied', decision_note: 'Matches the report.' })] })]));
    p.usAmendmentFollowUp.mockResolvedValue({});
    render(<UsFamilyRights />);
    fireEvent.click(await screen.findByText('Ask for a hearing'));
    await waitFor(() => expect(p.usAmendmentFollowUp).toHaveBeenCalledWith('a1', { hearing: true, statement: undefined }));
  });

  it('shows who received the record', async () => {
    p.usMine.mockResolvedValue(mine([child({ disclosures: [{ id: 'd1', recipient: 'Lakeside High', records: 'Transcript', basis_label: 'Another school', when: '2026-11-01T00:00:00Z' }] })]));
    render(<UsFamilyRights />);
    expect(await screen.findByText(/Lakeside High, Transcript/)).toBeTruthy();
  });
});

describe('State law section', () => {
  it('saves the state, warns about face recognition and shows the breach template with the state rule', async () => {
    adminMocks();
    const base = settings();
    p.usSettings.mockResolvedValue(base);
    p.saveUsSettings.mockResolvedValue({ ...base, us_state: 'NY', face_banned: true });
    p.usBreachTemplate.mockResolvedValue({ template: 'Subject: Notice about a security incident at Hillside', state: 'NY', rules: [{ state: 'NY', rule: 'Education Law 2-d', detail: 'Within 60 days.' }], all_rules: [], note: 'Confirm with your lawyer.' });
    render(<UsPrivacyPanel />);
    fireEvent.change(await screen.findByLabelText('State'), { target: { value: 'NY' } });
    await waitFor(() => expect(p.saveUsSettings).toHaveBeenCalledWith({ us_state: 'NY' }));
    expect(await screen.findByText(/Facial recognition is not allowed in New York/)).toBeTruthy();
    fireEvent.click(screen.getByText('Breach notice template'));
    expect((await screen.findByLabelText('Breach notice template') as HTMLTextAreaElement).value).toContain('Hillside');
    expect(screen.getByText(/Within 60 days/)).toBeTruthy();
    expect(screen.getByText(/legal\/student-data\/HSS/)).toBeTruthy();
  });
});

describe('Accessibility (WCAG 2.1 AA checks with axe)', () => {
  it('the admin US privacy panel has no detectable violations', async () => {
    adminMocks();
    p.usSettings.mockResolvedValue(settings({ directory_enabled: true, directory_fields: ['name'] }));
    const { container } = render(<UsPrivacyPanel />);
    await screen.findByText('Disclosure log');
    await screen.findByText('COPPA: students under 13');
    expect(await axe(container)).toHaveNoViolations();
  });
  it('the family rights section has no detectable violations', async () => {
    p.usMine.mockResolvedValue(mine([child({ amendments: [amendment({ status: 'denied', status_label: 'Denied' })], disclosures: [{ id: 'd1', recipient: 'Lakeside', records: 'Transcript', basis_label: 'Another school', when: '2026-11-01T00:00:00Z' }] })]));
    const { container } = render(<UsFamilyRights />);
    await screen.findByText('Ask for a hearing');
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe('Second tranche: hearing and annual notice', () => {
  it('office sets a hearing date and officer', async () => {
    adminMocks();
    p.usAmendments.mockResolvedValue({ requests: [amendment({ status: 'hearing', status_label: 'Hearing asked' })], open: 1, overdue: 0 });
    p.scheduleHearing.mockResolvedValue({});
    render(<UsPrivacyPanel />);
    fireEvent.change(await screen.findByLabelText('Hearing date for Amy Pupil'), { target: { value: '2027-01-10T10:00' } });
    fireEvent.change(screen.getByLabelText('Hearing officer for Amy Pupil'), { target: { value: 'Dr Lee' } });
    fireEvent.click(screen.getByText('Set hearing'));
    await waitFor(() => expect(p.scheduleHearing).toHaveBeenCalledWith('a1', new Date('2027-01-10T10:00').toISOString(), 'Dr Lee'));
  });

  it('will not set a hearing without an officer', async () => {
    adminMocks();
    p.usAmendments.mockResolvedValue({ requests: [amendment({ status: 'hearing' })], open: 1, overdue: 0 });
    render(<UsPrivacyPanel />);
    fireEvent.click(await screen.findByText('Set hearing'));
    expect(p.scheduleHearing).not.toHaveBeenCalled();
  });

  it('sends the annual notice to families', async () => {
    adminMocks();
    p.usSettings.mockResolvedValue(settings({ directory_enabled: true, directory_fields: ['name'] }));
    p.saveUsSettings.mockResolvedValue(settings({ directory_enabled: true, directory_fields: ['name'], notice_sent_to: 12 }));
    render(<UsPrivacyPanel />);
    fireEvent.click(await screen.findByText('Send the annual notice to families'));
    await waitFor(() => expect(p.saveUsSettings).toHaveBeenCalledWith({ annual_notice_send: true }));
    expect(await screen.findByText(/Sent to 12 parent account/)).toBeTruthy();
  });

  it('family sees the hearing date and officer', async () => {
    p.usMine.mockResolvedValue(mine([child({ amendments: [amendment({ status: 'hearing', status_label: 'Hearing', hearing_at: '2027-01-10T10:00:00Z', hearing_officer: 'Dr Lee' })] })]));
    render(<UsFamilyRights />);
    expect(await screen.findByText(/with Dr Lee/)).toBeTruthy();
  });
});
