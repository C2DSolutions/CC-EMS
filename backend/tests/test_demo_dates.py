"""The US demo school is moved to the day it is loaded, so "today", "this week" and "this month" are not empty."""
from datetime import date, timedelta
from pathlib import Path

import pytest

from services.core.tenants.context import use_tenant
from services.core.tenants.models import School
from services.education.imports import demo_dates, loader

PACK = Path(__file__).resolve().parents[2] / 'sample-data' / 'us-school'

# A winter-break Tuesday, the 1st of a month, a Saturday, mid-summer, and a day before the sample was written.
DAYS = [date(2026, 12, 29), date(2027, 3, 1), date(2027, 1, 16), date(2027, 7, 20), date(2026, 9, 1)]


def _column(files, kind, label):
    header = [h.replace('*', '').strip() for h in files[kind][0]]
    return [row[header.index(label)] for row in files[kind][1:]]


@pytest.mark.parametrize('today', DAYS)
def test_the_dates_follow_today(today):
    files, _ = loader.read_pack(PACK)
    moved = demo_dates.shift(files, today)
    attendance = [date.fromisoformat(d) for d in _column(moved, 'attendance', 'Date')]
    assert max(attendance) <= today and today - max(attendance) <= timedelta(days=2)
    assert all(d.weekday() < 5 for d in attendance)
    paid = [date.fromisoformat(d) for d in _column(moved, 'payments', 'Date paid')]
    assert max(paid) <= today
    months = {(d.year, d.month) for d in paid}
    last = today.replace(day=1) - timedelta(days=1)
    assert {(today.year, today.month), (last.year, last.month)} <= months
    assert set(_column(moved, 'payments', 'Invoice number')) <= set(_column(moved, 'invoices', 'Invoice number'))
    assert _column(files, 'students', 'Date of birth') == _column(moved, 'students', 'Date of birth')


@pytest.mark.django_db
@pytest.mark.parametrize('today', DAYS)
def test_the_moved_pack_loads_with_no_problems(today):
    school = School.objects.create(tenant_code='SPK', name='Pack Test School', subdomain='pack-test', is_active=True)
    results = loader.load(PACK, school, 'update', adjust=lambda f: demo_dates.shift(f, today))
    assert {k: v['error'] for k, v in results.items() if v['error']} == {}
    with use_tenant(school):
        from services.education.attendance.models import AttendanceRecord as Attendance
        assert Attendance.objects.filter(date__gte=today - timedelta(days=2), date__lte=today).exists()


@pytest.mark.django_db
def test_the_dashboard_has_figures_for_today(monkeypatch):
    """What an administrator's first screen asks for, on the demo school loaded today."""
    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from django.utils import timezone
    from rest_framework.test import APIClient

    monkeypatch.setenv('APP_ENV', 'staging')
    call_command('setup_demo')
    api = APIClient()
    api.force_authenticate(get_user_model().objects.get(email='admin@code.com'))
    board = api.get('/api/v1/auth/analytics/executive-dashboard/').json()
    stats = api.get('/api/v1/attendance/dashboard-stats/').json()
    print('REVENUE', board['revenue_trends']['current_month'], board['revenue_trends']['last_month'])
    print('WEEK', board['attendance_trends']['this_week_rate'], 'TODAY', stats['students']['present'], '/', stats['students']['total'],
          'STAFF', stats['employees']['present'], '/', stats['employees']['total'])
    assert board['revenue_trends']['current_month'] > 0 and board['revenue_trends']['last_month'] > 0
    assert board['attendance_trends']['this_week_rate'] > 0
    if timezone.localdate().weekday() < 5:
        assert stats['students']['total'] == 83 and stats['employees']['present'] > 0
