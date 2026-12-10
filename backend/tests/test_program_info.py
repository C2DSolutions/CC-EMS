"""Program and demographic data for federal and state reporting: who may see it, validation, audit and small-group suppression."""
import pytest

from services.core.audit.models import AuditLog
from services.core.privacy import subject
from services.core.tenants.models import TenantMembership
from services.education.students.models import StudentProgramInfo
from tests.conftest import UserFactory
from tests.test_privacy import _client, pv  # noqa: F401  (the Hillside School fixture)

S = '/api/v1/students'


def _url(pv, who='amy'):
    return f'{S}/{pv[who].pk}/program-info/'


@pytest.mark.django_db
def test_an_administrator_saves_and_reads_program_data_and_it_is_audited(pv):
    body = {'hispanic_latino': True, 'race': ['white', 'american_indian'], 'english_learner': True, 'home_language': 'Spanish', 'has_iep': True,
            'lunch_status': 'free'}
    r = pv['office'].put(_url(pv), body, format='json')
    assert r.status_code == 200 and r.json()['race'] == ['white', 'american_indian']
    got = pv['office'].get(_url(pv)).json()
    assert got['english_learner'] is True and got['lunch_status'] == 'free' and any(c['key'] == 'mena' for c in got['race_choices'])
    assert AuditLog.objects.filter(resource_type='students.program_info', action='UPDATE').exists()
    assert AuditLog.objects.filter(resource_type='students.program_info', action='VIEW').exists()


@pytest.mark.django_db
def test_unknown_race_values_are_refused(pv):
    assert pv['office'].put(_url(pv), {'race': ['martian']}, format='json').status_code == 400


@pytest.mark.django_db
def test_teachers_and_families_cannot_see_or_change_it(pv):
    pv['office'].put(_url(pv), {'has_iep': True}, format='json')
    for who in ('teacher', 'parent'):
        assert pv[who].get(_url(pv)).status_code in (403, 404)
        assert pv[who].put(_url(pv), {'has_iep': False}, format='json').status_code in (403, 404)
    assert StudentProgramInfo.objects.get(student=pv['amy']).has_iep is True


@pytest.mark.django_db
def test_a_counsellor_can_read_but_not_write(pv):
    from tests.safety_helpers import make_user

    c = _client(make_user(pv['s'], 'counsellor@hillside.test', 'counsellor'))
    assert c.get(_url(pv)).status_code == 200
    assert c.put(_url(pv), {'has_iep': True}, format='json').status_code == 403


@pytest.mark.django_db
def test_the_report_hides_groups_smaller_than_ten(pv):
    pv['office'].put(_url(pv), {'has_iep': True, 'english_learner': True}, format='json')
    rep = pv['office'].get(f'{S}/program-report/').json()
    rows = {r['group']: r['count'] for r in rep['rows']}
    assert rows['Students enrolled'] == 2                                   # the total is not a sensitive group
    assert rows['IEP (students with disabilities)'] == '<10' and rows['English learners'] == '<10'
    assert rows['Foster care'] == 0                                         # nobody: zero cannot identify a child
    csv = pv['office'].get(f'{S}/program-report/?export=csv').content.decode()
    assert 'IEP (students with disabilities),<10' in csv
    assert pv['parent'].get(f'{S}/program-report/').status_code == 403


@pytest.mark.django_db
def test_a_large_enough_group_is_counted(pv):
    from tests.conftest import StudentFactory

    kw = dict(father_name='', mother_name='', guardian_name='', guardian_phone='', email='')
    for i in range(10):
        s = StudentFactory(tenant=pv['s'], full_name=f'Kid {i}', **kw)
        StudentProgramInfo.objects.create(tenant=pv['s'], student=s, has_504=True)
    rows = {r['group']: r['count'] for r in pv['office'].get(f'{S}/program-report/').json()['rows']}
    assert rows['Section 504 plan'] == 10


@pytest.mark.django_db
def test_the_data_is_part_of_a_copy_of_a_students_data(pv):
    pv['office'].put(_url(pv), {'has_iep': True}, format='json')
    tables = subject.export_student(pv['amy'])['tables']
    assert any('programinfo' in k.lower() for k in tables)


@pytest.mark.django_db
def test_another_school_cannot_read_it(pv):
    from tests.conftest import SchoolFactory

    other = SchoolFactory(name='Elsewhere', tenant_code='ELS')
    admin = UserFactory(email='office@elsewhere.test')
    TenantMembership.objects.create(user=admin, school=other, role='admin', is_primary=True)
    pv['office'].put(_url(pv), {'has_iep': True}, format='json')
    assert _client(admin).get(_url(pv)).status_code in (403, 404)


def test_us_attendance_reasons_exist_and_fit_the_column():
    from services.education.attendance.models import REASONS, AttendanceRecord

    keys = dict(REASONS)
    for k in ('in_school_suspension', 'court', 'college_visit', 'field_trip', 'military', 'homeless_transition'):
        assert k in keys
    assert max(len(k) for k in keys) <= AttendanceRecord._meta.get_field('reason').max_length
