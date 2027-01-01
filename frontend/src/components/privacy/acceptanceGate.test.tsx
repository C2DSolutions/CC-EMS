import { render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import AcceptanceGate from './AcceptanceGate';
import privacy from '@/services/privacy.service';
import billing from '@/services/subscription.service';

vi.mock('@/services/privacy.service', () => ({ default: { pending: vi.fn(), accept: vi.fn() } }));
vi.mock('@/services/subscription.service', () => ({ default: { mine: vi.fn() } }));

const terms = { id: 't1', kind: 'terms', version: 1, title: 'Terms of use', body: 'The terms.', published_at: null };
const plan = { code: 'basic', name: 'Basic', currency: 'USD', price_monthly: 25, price_yearly: 250, student_limit: 200, contact_sales: false };

describe('the terms popup', () => {
  beforeEach(() => { vi.mocked(privacy.pending).mockResolvedValue([terms]); });

  it('shows an administrator the subscription plans', async () => {
    vi.mocked(billing.mine).mockResolvedValue({ plans: [plan] } as any);
    render(<AcceptanceGate />);
    expect(await screen.findByText('Subscription plans')).toBeTruthy();
    expect(screen.getByText(/Basic · up to 200 students/)).toBeTruthy();
  });

  it('shows no prices to anyone the server sends none to', async () => {
    vi.mocked(billing.mine).mockResolvedValue({ status: 'active' } as any);
    render(<AcceptanceGate />);
    expect(await screen.findByText('The terms.')).toBeTruthy();
    expect(screen.queryByText('Subscription plans')).toBeNull();
  });
});
