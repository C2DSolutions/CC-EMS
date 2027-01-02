// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';

vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock('@/services/api', () => ({
  default: { get: vi.fn(), post: vi.fn(), put: vi.fn() },
}));
vi.mock('@/services/settings.service', () => ({ default: { changePassword: vi.fn() } }));
const auth = { user: { email: 'amy@hillside.test', role: 'admin' } };
vi.mock('@/contexts/AuthContext', () => ({ useAuth: () => auth }));
const setTokens = vi.hoisted(() => vi.fn());
vi.mock('@/store/authStore', () => ({ useAuthStore: { getState: () => ({ setTokens }) } }));
vi.mock('@/components/security/MySecurityPanel', () => ({ default: () => null }));
vi.mock('@/components/settings/AppAndNotifications', () => ({ default: () => null }));

import { toast } from 'sonner';
import api from '@/services/api';
import settingsService from '@/services/settings.service';
import { purgeStoredPassword } from '@/utils/purgeStoredPassword';
import AccountSettings from './AccountSettings';

const get = api.get as unknown as ReturnType<typeof vi.fn>;
const put = api.put as unknown as ReturnType<typeof vi.fn>;
const changePassword = settingsService.changePassword as unknown as ReturnType<typeof vi.fn>;

const type = (label: string, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const open = () => { render(<AccountSettings />); fireEvent.click(screen.getByRole('button', { name: 'Edit' })); };
const save = () => fireEvent.click(screen.getByRole('button', { name: /save changes/i }));

beforeEach(() => {
  vi.clearAllMocks();
  cleanup();
  auth.user = { email: 'amy@hillside.test', role: 'admin' };
  get.mockResolvedValue({ data: {} });
  put.mockResolvedValue({ data: {} });
  changePassword.mockResolvedValue({ data: { access: 'new-access', refresh: 'new-refresh' } });
});

describe('Account settings', () => {
  it('changes the password through the password endpoint and stores it nowhere', async () => {
    open();
    type('Current password', 'Old-password-1');
    type('New password', 'Brand-new-pass-7');
    type('New password again', 'Brand-new-pass-7');
    save();
    await waitFor(() => expect(changePassword).toHaveBeenCalledWith('Old-password-1', 'Brand-new-pass-7'));
    await waitFor(() => expect(put).toHaveBeenCalled());
    expect(setTokens).toHaveBeenCalledWith('new-access', 'new-refresh');
    expect(put.mock.calls.map((c) => c[0])).toEqual(['/tenants/settings/']);
    expect(JSON.stringify(put.mock.calls)).not.toContain('pass');
    expect(localStorage.setItem).not.toHaveBeenCalled(); // storage is a stub in tests: check the calls
  });

  it('does not report success when the password is refused', async () => {
    changePassword.mockRejectedValue({ response: { data: { error: 'Current password is incorrect.' } } });
    open();
    type('Current password', 'nope');
    type('New password', 'Brand-new-pass-7');
    type('New password again', 'Brand-new-pass-7');
    save();
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith('Current password is incorrect.'));
    expect(toast.success).not.toHaveBeenCalled();
    expect(put).not.toHaveBeenCalled();
  });

  it('asks for the current password before changing the email', () => {
    open();
    type('USERNAME / EMAIL *', 'new@hillside.test');
    save();
    expect(toast.error).toHaveBeenCalledWith('Enter your current password.');
    expect(put).not.toHaveBeenCalled();
  });

  it('sends the current password with a new email and keeps showing the old one', async () => {
    auth.user = { email: 'amy@hillside.test', role: 'teacher' };
    put.mockResolvedValue({ data: { message: 'We sent a link to new@hillside.test.' } });
    open();
    type('USERNAME / EMAIL *', 'new@hillside.test');
    type('Current password', 'Old-password-1');
    save();
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('We sent a link to new@hillside.test.', expect.anything()));
    // A teacher may not save the school's settings, so only their own account is written.
    expect(put.mock.calls).toEqual([['/auth/me/', { email: 'new@hillside.test', current_password: 'Old-password-1' }]]);
    expect(screen.getByText('amy@hillside.test')).toBeTruthy();
  });

  it('removes a password an older version left in the browser', () => {
    purgeStoredPassword();
    expect(localStorage.removeItem).toHaveBeenCalledWith('account_settings');
  });
});
