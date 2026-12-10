"""US state attendance codes: the school maps its reasons to its state's codes and downloads a coded file."""
from datetime import date

import pytest

from services.education.attendance.models import AttendanceRecord
from tests.test_privacy import pv  # noqa: F401  (the Hillside School fixture)

URL = '/api/v1/auth/attendance'


@pytest.mark.django_db
def test_codes_start_empty_validate_and_persist(pv):
    d = pv['office'].get(f'{URL}/state-codes/').json()
    assert all(r['code'] == '' for r in d['reasons']) and any(r['key'] == 'in_school_suspension' for r in d['reasons'])
    assert pv['office'].put(f'{URL}/state-codes/', {'reasons': {'martian': 'X'}}, format='json').status_code == 400
    assert pv['office'].put(f'{URL}/state-codes/', {'reasons': {'illness': 'X' * 40}}, format='json').status_code == 400
    ok = pv['office'].put(f'{URL}/state-codes/', {'reasons': {'illness': 'EXC-I'}, 'statuses': {'late': 'T'}}, format='json').json()
    assert {r['key']: r['code'] for r in ok['reasons']}['illness'] == 'EXC-I' and {r['key']: r['code'] for r in ok['statuses']}['late'] == 'T'
    assert pv['office'].get(f'{URL}/state-codes/').json()['statuses'][2]['code'] == 'T'


@pytest.mark.django_db
def test_only_the_office_may_set_codes_or_download(pv):
    assert pv['parent'].put(f'{URL}/state-codes/', {}, format='json').status_code == 403
    assert pv['teacher'].get(f'{URL}/state-report/?from=2026-09-01&to=2026-09-30').status_code == 403


@pytest.mark.django_db
def test_the_file_uses_the_reason_code_then_the_status_code_then_nothing(pv):
    pv['office'].put(f'{URL}/state-codes/', {'reasons': {'illness': 'EXC-I'}, 'statuses': {'late': 'T'}}, format='json')
    mk = lambda student, day, **kw: AttendanceRecord.objects.create(tenant=pv['s'], student=student, date=day, **kw)  # noqa: E731
    mk(pv['amy'], date(2026, 9, 2), status='absent', is_excused=True, reason='illness')
    mk(pv['amy'], date(2026, 9, 3), status='late')
    mk(pv['ben'], date(2026, 9, 2), status='absent', reason='family')
    mk(pv['ben'], date(2026, 10, 2), status='absent', reason='illness')          # outside the range
    r = pv['office'].get(f'{URL}/state-report/?from=2026-09-01&to=2026-09-30')
    assert r.status_code == 200 and 'text/csv' in r['Content-Type']
    lines = r.content.decode().strip().splitlines()
    assert lines[0] == 'Student ID,Student,Date,Status,Excused,Reason,State code' and len(lines) == 4
    by = {(l.split(',')[1], l.split(',')[2]): l for l in lines[1:]}
    assert by[('Amy Pupil', '2026-09-02')].endswith(',yes,Illness,EXC-I')
    assert by[('Amy Pupil', '2026-09-03')].endswith(',no,,T')
    assert by[('Ben Other', '2026-09-02')].endswith(',no,Family matter,')


@pytest.mark.django_db
def test_the_report_needs_a_sensible_range(pv):
    assert pv['office'].get(f'{URL}/state-report/').status_code == 400
    assert pv['office'].get(f'{URL}/state-report/?from=2026-09-30&to=2026-09-01').status_code == 400
    assert pv['office'].get(f'{URL}/state-report/?from=2020-01-01&to=2026-09-01').status_code == 400
