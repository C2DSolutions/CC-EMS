"""Move the US sample school's dates so a demo loaded today looks current.

The pack in sample-data/us-school/ is written as if today were ``ANCHOR``. When the demo school is loaded, the files are
read as usual and their dates moved in memory (the files themselves never change):

* day-to-day records (attendance, behaviour, exams, leave, events) move by whole weeks, so weekdays stay weekdays;
* money (fees, invoices, payments, payslips) moves by whole months, so "this month" and "last month" have figures;
* public holidays keep their real dates, except any that fall in the weeks that now hold attendance;
* dates about a person's past (birth, joining, admission, vaccinations) are left alone.
"""
from __future__ import annotations

import calendar
from datetime import date, timedelta

from .specs import KINDS

ANCHOR = date(2026, 10, 2)          # the Friday the sample data was written for
MONTH_NAMES = list(calendar.month_name)


def _monday(d):
    return d - timedelta(days=d.weekday())


def _add_months(d, months):
    year, month = divmod(d.year * 12 + d.month - 1 + months, 12)
    return date(year, month + 1, min(d.day, calendar.monthrange(year, month + 1)[1]))


def shift(files, today):
    """``files`` is {kind: rows} as ``loader.read_pack`` returns it (first row of each is the header). Returns a moved copy."""
    weeks = _monday(today) - _monday(ANCHOR)
    months = (today.year - ANCHOR.year) * 12 + today.month - ANCHOR.month
    out = {kind: [list(r) for r in rows] for kind, rows in files.items()}

    def records(kind):
        """The data rows of a kind, each with a {column key: position} lookup."""
        rows = out.get(kind) or []
        if not rows:
            return [], {}
        labels = {label: key for key, label, *_ in KINDS[kind]['columns']}
        at = {labels.get(str(h).replace('*', '').strip()): i for i, h in enumerate(rows[0])}
        return rows[1:], at

    def move(row, at, key, how):
        i = at.get(key)
        if i is not None and i < len(row) and row[i]:
            row[i] = how(date.fromisoformat(str(row[i])[:10])).isoformat()

    def by_week(d):
        return d + weeks

    def by_week_until_today(d):
        return min(d + weeks, today)

    def by_month(d):
        return _add_months(d, months)

    def by_month_until_today(d):
        return min(_add_months(d, months), today)

    def apply(kind, how, *keys):
        rows, at = records(kind)
        for row in rows:
            for key in keys:
                move(row, at, key, how)

    # Registers and incidents: a day that has not happened yet is dropped.
    window_start = today
    for kind in ('attendance', 'staff_attendance', 'behaviour_incidents'):
        apply(kind, by_week, 'date')
        rows, at = records(kind)
        if rows:
            window_start = min([window_start] + [date.fromisoformat(r[at['date']]) for r in rows])
            out[kind] = [out[kind][0]] + [r for r in rows if r[at['date']] <= today.isoformat()]

    apply('observations', by_week_until_today, 'date')
    apply('exams', by_week, 'exam_date')
    apply('leave_requests', by_week, 'start_date', 'end_date')
    apply('job_openings', by_week, 'closes_on')
    apply('credentials', by_week, 'expires_on')

    # The school year stays on its real dates unless the weeks we filled fall outside it (a demo loaded in the summer).
    years, at = records('academic_years')
    move_year = any(window_start.isoformat() < r[at['start_date']] or today.isoformat() > r[at['end_date']] for r in years)
    if move_year:
        apply('academic_years', by_week, 'start_date', 'end_date')
        apply('terms', by_week, 'start_date', 'end_date')

    events, at = records('calendar_events')
    if events:
        kept = [out['calendar_events'][0]]
        for row in events:
            holiday = row[at['kind']] == 'holiday'
            if not holiday or move_year:
                move(row, at, 'start_date', by_week)
                move(row, at, 'end_date', by_week)
            if holiday and row[at['start_date']] <= today.isoformat() and row[at['end_date']] >= window_start.isoformat():
                continue            # it would close a day that has a register
            kept.append(row)
        out['calendar_events'] = kept

    # Money.
    apply('fee_structure', by_month, 'due_date')
    apply('balances', by_month, 'due_date')
    apply('payslips', by_month, 'month')
    apply('payslips', by_month_until_today, 'payment_date')
    apply('payments', by_month_until_today, 'payment_date')
    renamed = {}
    invoices, at = records('invoices')
    for row in invoices:
        old = date.fromisoformat(row[at['issue_date']])
        new = by_month(old)
        number = row[at['invoice_number']]
        renamed[number] = number.replace(f'-{old.year}-{old.month:02d}-', f'-{new.year}-{new.month:02d}-')
        row[at['invoice_number']] = renamed[number]
        row[at['description']] = row[at['description']].replace(f'{MONTH_NAMES[old.month]} {old.year}', f'{MONTH_NAMES[new.month]} {new.year}')
        move(row, at, 'issue_date', by_month)
        move(row, at, 'due_date', by_month)
    payments, at = records('payments')
    for row in payments:
        row[at['invoice']] = renamed.get(row[at['invoice']], row[at['invoice']])
    return out
