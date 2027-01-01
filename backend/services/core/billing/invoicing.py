"""Platform invoices (P12): billing details, tax, issuing, proration, payment, reminders and the daily run."""
from __future__ import annotations

import os
import re
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.mail import get_connection, send_mail
from django.db import transaction
from django.utils import timezone

from . import service
from .models import PlatformInvoice, Subscription, TaxRule

INVOICE_AHEAD_DAYS = 7         # issue the next invoice this long before it is due
REMINDERS = [                  # (key, days relative to the due date, subject)
    ('soon', -3, 'Your school subscription invoice is due in 3 days'),
    ('due', 0, 'Your school subscription invoice is due today'),
    ('late3', 3, 'Reminder: your school subscription invoice is overdue'),
    ('late7', 7, 'Final reminder: your school will become read-only'),
]
CENT = Decimal('0.01')


def money(v) -> Decimal:
    return Decimal(str(v)).quantize(CENT, rounding=ROUND_HALF_UP)


# ---- Billing details and tax ------------------------------------------------------------------------------------

def billing_details(school) -> dict:
    d = dict((school.settings_json or {}).get('billing') or {})
    s = school.settings_json or {}
    return {
        'legal_name': d.get('legal_name') or s.get('institute_name') or school.name,
        'address': d.get('address') or s.get('address', ''),
        'country': (d.get('country') or '').upper(),
        'tax_id': d.get('tax_id', ''),
        'email': d.get('email') or s.get('email', ''),
    }


def save_billing_details(school, data) -> tuple[dict | None, str | None]:
    current = billing_details(school)
    for key in ('legal_name', 'address', 'tax_id', 'email'):
        if key in data:
            current[key] = str(data[key] or '').strip()[:300]
    if 'country' in data:
        country = str(data['country'] or '').strip().upper()
        if country and not re.fullmatch(r'[A-Z]{2}', country):
            return None, 'Country must be a two-letter code, for example GB, US or PK.'
        current['country'] = country
    if current['email'] and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', current['email']):
        return None, 'The billing email is not valid.'
    settings_json = dict(school.settings_json or {})
    settings_json['billing'] = current
    school.settings_json = settings_json
    school.save(update_fields=['settings_json'])
    return current, None


def tax_for(details) -> tuple[str, Decimal, str]:
    rule = TaxRule.objects.filter(country=details.get('country') or '').first()
    if rule is None:
        return '', Decimal('0'), ''
    if rule.exempt_with_tax_id and details.get('tax_id'):
        return rule.label, Decimal('0'), f'Reverse charge: {rule.label} to be accounted for by the customer ({details["tax_id"]}).'
    return rule.label, rule.rate, ''


# ---- Issuing ----------------------------------------------------------------------------------------------------

def _next_number(today: date) -> str:
    prefix = f'PI-{today:%Y}-'
    last = PlatformInvoice.objects.filter(number__startswith=prefix).order_by('-number').values_list('number', flat=True).first()
    n = int(last.rsplit('-', 1)[1]) + 1 if last else 1
    return f'{prefix}{n:05d}'


def _period_end(start: date, cycle: str) -> date:
    return start + timedelta(days=365 if cycle == 'yearly' else 30)


def issue(school, plan, cycle, period_start: date, *, amount=None, kind='period', due: date | None = None, period_end: date | None = None):
    """Create an open invoice (idempotent for a period: returns the existing one). None when nothing is owed."""
    if plan is None or plan.contact_sales:
        return None
    currency = service.billing_currency(school)
    subtotal = money(amount if amount is not None else plan.price(cycle, currency))
    if subtotal <= 0:
        return None
    if kind == 'period':
        existing = PlatformInvoice.objects.filter(school=school, kind='period', period_start=period_start).exclude(status='void').first()
        if existing:
            return existing
    details = billing_details(school)
    label, rate, note = tax_for(details)
    tax = money(subtotal * rate / 100)
    today = timezone.localdate()
    with transaction.atomic():
        return PlatformInvoice.objects.create(
            number=_next_number(today), school=school, kind=kind, plan=plan, plan_name=plan.name, billing_cycle=cycle,
            period_start=period_start, period_end=period_end or _period_end(period_start, cycle), currency=plan.prices(currency)[0],
            subtotal=subtotal, tax_label=label, tax_rate=rate, tax_amount=tax, tax_note=note, total=subtotal + tax,
            issue_date=today, due_date=due or max(period_start, today), bill_to=details)


def _local_date(dt):
    return timezone.localtime(dt).date() if dt else None


def void_open(school, *, by=None, keep=None, why='replaced after a plan change'):
    """Cancel the school's unpaid invoices, except those `keep` accepts, so an old choice can't be paid by mistake."""
    for inv in PlatformInvoice.objects.filter(school=school, status='open'):
        if keep is None or not keep(inv):
            inv.status = 'void'
            inv.save(update_fields=['status'])
            service.log(school, 'void', f'{inv.number} cancelled: {why}', by)


def _is_period(school, plan, cycle, start):
    currency = plan.prices(service.billing_currency(school))[0]
    return lambda i: (i.kind == 'period' and i.plan_id == plan.pk and i.billing_cycle == cycle and i.period_start == start
                      and i.currency == currency)


def _only_period_invoice(school, plan, cycle, start, *, due=None, by=None):
    void_open(school, by=by, keep=_is_period(school, plan, cycle, start))
    return issue(school, plan, cycle, start, due=due)


def after_plan_change(sub, chosen, cycle, by=None):
    """Bill what a plan choice means: the first period (trial / read-only / legacy), the upgrade difference, or a
    replacement for a renewal invoice already sent for the old choice."""
    today = timezone.localdate()
    state = sub.effective_status()
    if state in ('trialing', 'read_only') or sub.current_period_end is None:
        start = (_local_date(sub.trial_ends_at) or today) if state == 'trialing' else today
        return _only_period_invoice(sub.school, chosen, cycle, start, due=start, by=by)

    end = _local_date(sub.current_period_end)
    waiting_for_payment = sub.plan_id != chosen.pk and not sub.pending_plan_id  # an upgrade not applied yet
    if waiting_for_payment:
        target, target_cycle = chosen, cycle
    else:
        target, target_cycle = sub.pending_plan or sub.plan, sub.pending_cycle or sub.billing_cycle

    if state == 'past_due':  # the period is over: one invoice for the next one, on the new choice
        return _only_period_invoice(sub.school, target, target_cycle, end, due=today, by=by)

    if waiting_for_payment:
        start = _local_date(sub.current_period_start) or (end - timedelta(days=30))
        total_days = max(1, (end - start).days)
        left = max(0, (end - today).days)
        # Both prices for the cycle being paid now; a new cycle takes effect at the renewal.
        currency = service.billing_currency(sub.school)
        diff = money((Decimal(chosen.price(sub.billing_cycle, currency)) - Decimal(sub.plan.price(sub.billing_cycle, currency)))
                     * left / total_days)
        if diff <= 0:  # last day of the period: nothing to charge for, so the upgrade starts with the renewal
            return _only_period_invoice(sub.school, chosen, cycle, end, due=end, by=by)

        def keep(i):
            if i.kind == 'proration':
                return i.plan_id == chosen.pk and i.billing_cycle == cycle and i.period_end == end and i.currency == chosen.prices(currency)[0]
            return _is_period(sub.school, sub.plan, sub.billing_cycle, end)(i)  # still owed if the upgrade isn't paid

        void_open(sub.school, by=by, keep=keep)
        existing = PlatformInvoice.objects.filter(school=sub.school, kind='proration', status='open').first()
        return existing or issue(sub.school, chosen, cycle, today, amount=diff, kind='proration',
                                 due=today + timedelta(days=7), period_end=end)

    renewal_sent = PlatformInvoice.objects.filter(school=sub.school, kind='period', status='open').exists()
    void_open(sub.school, by=by, keep=_is_period(sub.school, target, target_cycle, end))
    if renewal_sent and not sub.cancel_at_period_end:
        return issue(sub.school, target, target_cycle, end)
    return None


def _already_invoiced(school, start):
    """Any invoice for this period, cancelled ones included: the daily run doesn't bring a cancelled one back."""
    return PlatformInvoice.objects.filter(school=school, kind='period', period_start=start).exists()


def upcoming(sub, today=None):
    """The invoice a subscription needs next, if it is due within INVOICE_AHEAD_DAYS."""
    today = today or timezone.localdate()
    state = sub.effective_status()
    if state == 'suspended' or sub.cancel_at_period_end or sub.status == 'cancelled':
        return None
    if sub.status == 'trialing':
        start = _local_date(sub.trial_ends_at)
        if not start or start - today > timedelta(days=INVOICE_AHEAD_DAYS):
            return None
        if state == 'read_only':
            # An expired trial has no fixed period, so it gets one invoice in all, not one for every day it stays expired.
            if PlatformInvoice.objects.filter(school=sub.school, kind='period').exists():
                return None
            return issue(sub.school, sub.plan, sub.billing_cycle, max(start, today))
        return None if _already_invoiced(sub.school, start) else issue(sub.school, sub.plan, sub.billing_cycle, start)
    if sub.current_period_end:
        start = _local_date(sub.current_period_end)
        if start - today <= timedelta(days=INVOICE_AHEAD_DAYS) and not _already_invoiced(sub.school, start):
            plan = sub.pending_plan or sub.plan
            cycle = sub.pending_cycle or sub.billing_cycle
            return issue(sub.school, plan, cycle, start)
    return None


# ---- Payment ----------------------------------------------------------------------------------------------------

def mark_paid(invoice, *, via, reference='', by=None):
    """Record payment. A period invoice starts the paid period (renewing the subscription)."""
    if invoice.status == 'paid':
        return invoice
    if invoice.status == 'void':
        raise ValueError('This invoice was cancelled.')
    paid_note = f'{invoice.number} paid by {via.replace("_", " ")}' + (f', ref. {reference}' if reference else '')
    with transaction.atomic():
        invoice.status, invoice.paid_at, invoice.paid_via, invoice.payment_reference = 'paid', timezone.now(), via, reference[:120]
        invoice.save(update_fields=['status', 'paid_at', 'paid_via', 'payment_reference'])
        sub = Subscription.objects.select_related('plan').filter(school=invoice.school).first()
        if sub is not None and invoice.kind == 'period':
            if invoice.plan_id and sub.plan_id != invoice.plan_id and not sub.pending_plan_id:
                sub.plan, sub.billing_cycle = invoice.plan, invoice.billing_cycle
            if sub.status in ('trialing', 'read_only', 'past_due') or sub.effective_status() == 'read_only':
                # The paid period starts when the invoice's period does (paying early keeps the rest of the trial).
                start = timezone.make_aware(datetime.combine(invoice.period_start, time.min))
                sub.current_period_end = start if start > timezone.now() else None
            service.renew(sub, by=by, note=paid_note)
        elif sub is not None and invoice.kind == 'proration':
            service.log(invoice.school, 'paid', paid_note, by)
            _apply_upgrade(sub, invoice, by)
        else:
            service.log(invoice.school, 'paid', paid_note, by)
    return invoice


def _apply_upgrade(sub, invoice, by=None):
    """The upgrade difference is paid: switch plans, if the period it was worked out for is still running."""
    end = _local_date(sub.current_period_end)
    if not invoice.plan_id or end != invoice.period_end or end < timezone.localdate():
        return
    old = sub.plan
    sub.plan, sub.billing_cycle, sub.pending_plan, sub.pending_cycle = invoice.plan, invoice.billing_cycle, None, ''
    sub.save()
    service.log(sub.school, 'plan_changed', f'Plan changed from {old.name} to {sub.plan.name} ({sub.billing_cycle})', by)
    # A renewal invoice already sent was priced for the old plan.
    if PlatformInvoice.objects.filter(school=sub.school, kind='period', status='open').exists():
        _only_period_invoice(sub.school, sub.plan, sub.billing_cycle, end, by=by)


def void(invoice, by=None):
    if invoice.status == 'paid':
        raise ValueError('A paid invoice cannot be cancelled.')
    invoice.status = 'void'
    invoice.save(update_fields=['status'])
    service.log(invoice.school, 'void', f'{invoice.number} cancelled', by)


def bank_details() -> str:
    return os.environ.get('PLATFORM_BANK_DETAILS', '').strip()


# ---- Reminders and the daily run --------------------------------------------------------------------------------

def _recipients(school, invoice):
    from services.core.tenants.models import TenantMembership

    emails = [invoice.bill_to.get('email')] if invoice.bill_to.get('email') else []
    if not emails:
        emails = list(TenantMembership.objects.filter(school=school, role='admin', is_active=True).values_list('user__email', flat=True))
    return [e for e in emails if e]


def remind(invoice, today=None) -> str | None:
    """Send the reminder that is due for an open invoice (at most one per stage). Returns the stage sent."""
    today = today or timezone.localdate()
    if invoice.status != 'open' or invoice.kind == 'proration':  # an unpaid upgrade just doesn't happen
        return None
    due_stage = None
    for key, offset, subject in REMINDERS:
        if (today - invoice.due_date).days >= offset and key not in (invoice.reminders or []):
            due_stage = (key, subject)
    if due_stage is None:
        return None
    key, subject = due_stage
    to = _recipients(invoice.school, invoice)
    if to:
        body = (f'Invoice {invoice.number} for {invoice.plan_name} ({invoice.period_start:%d %b %Y} – {invoice.period_end:%d %b %Y}): '
                f'{invoice.currency} {invoice.total}, due {invoice.due_date:%d %b %Y}.\n\n'
                'Pay it in the app under Settings → Plan & billing.\n'
                + ('If it is not paid within 7 days of the due date, the school becomes read-only until it is.\n' if key != 'late7' else
                   'The school becomes read-only if it is not paid now. Nothing is deleted.\n')
                + (f'\nBank transfer details:\n{bank_details()}\n' if bank_details() else ''))
        try:
            send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, to, connection=get_connection(settings.FALLBACK_EMAIL_BACKEND), fail_silently=True)
        except Exception:
            pass
    invoice.reminders = [*(invoice.reminders or []), key]
    invoice.save(update_fields=['reminders'])
    return key


def run(today=None) -> dict:
    """Daily: issue the invoices coming due and send the reminders that are due."""
    today = today or timezone.localdate()
    issued, reminded = 0, 0
    for sub in Subscription.objects.select_related('plan', 'pending_plan', 'school').exclude(status='suspended'):
        before = PlatformInvoice.objects.filter(school=sub.school).count()
        upcoming(sub, today)
        issued += PlatformInvoice.objects.filter(school=sub.school).count() - before
    for inv in PlatformInvoice.objects.filter(status='open', kind='proration', period_end__lt=today).select_related('school'):
        inv.status = 'void'
        inv.save(update_fields=['status'])
        service.log(inv.school, 'void', f'{inv.number} cancelled: the period it upgraded has ended')
    for inv in PlatformInvoice.objects.filter(status='open').select_related('school'):
        if remind(inv, today):
            reminded += 1
    return {'issued': issued, 'reminded': reminded}
