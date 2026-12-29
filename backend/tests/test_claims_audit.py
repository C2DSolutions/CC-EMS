"""Probes for publicly made claims (docs/claims_verification_CC-EMS.md). Each test states the claim as it was made."""
import datetime
import hashlib
from unittest import mock

import pytest
from django.apps import apps
from django.contrib.auth import get_user_model

from services.core.audit.models import AuditLog
from services.core.tenants.context import use_tenant
from tests.safety_helpers import api, link_parent, make_student, make_user, student_login, two_schools

RISK = '/api/v1/auth/analytics/batch-risk-assessment/'
# Known gap in the audit log, not fixed yet. strict: when it is fixed the test passes, and this mark must then come off.
AUDIT_GAP = pytest.mark.xfail(strict=True, reason='Gap 1 in docs/claims_verification_CC-EMS.md')


@pytest.fixture
def world(db):
    a, b = two_schools()
    admin = make_user(a, 'head@a.test', 'admin')
    # 'ai_insights' is off by default and hides the older analytics routes. Once it is on (server-wide), they are reachable.
    apps.get_model('core_features', 'FeatureFlag').objects.update_or_create(
        name='ai_insights', tenant=None, defaults={'is_enabled': True, 'rollout_percentage': 100})
    with use_tenant(a):
        AcademicYear = apps.get_model('education_academics', 'AcademicYear')
        Term = apps.get_model('education_academics', 'Term')
        year = AcademicYear.objects.create(tenant=a, name='2026-27', start_date=datetime.date(2026, 8, 1),
                                           end_date=datetime.date(2027, 6, 30), is_active=True)
        term = Term.objects.create(tenant=a, academic_year=year, name='S1', start_date=datetime.date(2026, 8, 1),
                                   end_date=datetime.date(2027, 1, 15), order=1)
        cls = apps.get_model('education_academics', 'SchoolClass').objects.create(tenant=a, name='Grade 8', code='G8', grade_level=8)
    kid = make_student(a, full_name='Ava Chen', current_class=cls)
    other = make_student(a, full_name='Ben Diaz', current_class=cls)
    parent = make_user(a, 'mum@a.test', 'parent')
    link_parent(parent, kid)
    return {'a': a, 'b': b, 'admin': admin, 'parent': parent, 'kid': kid, 'other': other, 'term': term, 'cls': cls}


# -- Role-based access -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('who', ['parent', 'student'])
def test_families_cannot_run_the_whole_school_risk_assessment(world, who):
    user = world['parent'] if who == 'parent' else student_login(world['a'], 'pupil@a.test')
    r = api(user).post(RISK)
    assert r.status_code == 403, f'{who} got {r.status_code}: {str(r.json())[:300]}'


def test_the_risk_assessment_stays_inside_one_school(world):
    make_student(world['b'], full_name='Zed Outsider')
    r = api(world['admin']).post(RISK)
    assert r.status_code == 200 and 'Ava Chen' in str(r.json())
    assert 'Zed Outsider' not in str(r.json())


# -- Per-school AI switch ----------------------------------------------------------------------------------------------

def _off(world):
    assert api(world['admin']).put('/api/v1/ai/settings/', {'ai_enabled': False}, format='json').status_code == 200


def _calls(world):
    return {
        'report comment': ('/api/v1/auth/gradebook/ai-comment/', {'student': str(world['kid'].id), 'term': str(world['term'].id)}),
        'lesson plan': ('/api/v1/ai/lesson-plan/', {'subject': 'Math', 'grade': '8', 'topic': 'Ratios'}),
        'parent message': ('/api/v1/ai/parent-message/', {'student': str(world['kid'].id), 'template': 'custom', 'details': 'Good work'}),
        'rubric': ('/api/v1/ai/rubric/', {'title': 'Essay'}),
        'risk assessment': (RISK, {}),
    }


@pytest.mark.parametrize('name', ['report comment', 'lesson plan', 'parent message', 'rubric'])
def test_switching_ai_off_stops_the_ai_provider_being_used(world, name):
    _off(world)
    url, body = _calls(world)[name]
    provider = mock.Mock(provider='fake')
    with mock.patch('services.ai.llm.get_llm_client', return_value=provider), \
            mock.patch('services.analytics.ai_views.get_llm_client', return_value=provider), \
            mock.patch('services.ai.teacher_tools.get_llm_client', return_value=provider):
        r = api(world['admin']).post(url, body, format='json')
    assert r.status_code == 403, f'{name} still answered {r.status_code}: {str(r.json())[:200]}'
    assert not provider.method_calls


def test_switching_ai_off_stops_the_older_risk_assessment(world):
    _off(world)
    r = api(world['admin']).post(RISK)
    assert r.status_code == 403, f'still answered {r.status_code}: {str(r.json())[:200]}'


# -- Audit log ---------------------------------------------------------------------------------------------------------

@AUDIT_GAP
def test_a_change_made_outside_the_api_is_logged(world):
    with use_tenant(world['a']):
        before = AuditLog.objects.count()
        world['kid'].full_name = 'Ava C. Chen'
        world['kid'].save()
    assert AuditLog.objects.count() > before


@AUDIT_GAP
def test_the_log_says_whose_report_comment_changed(world):
    r = api(world['admin']).post('/api/v1/auth/gradebook/comments/', {
        'student': str(world['kid'].id), 'term': str(world['term'].id), 'comment': 'Works hard.'}, format='json')
    assert r.status_code == 200
    row = AuditLog.objects.filter(resource_type__icontains='gradebook/comments').latest('timestamp')
    assert str(world['kid'].id) in f'{row.resource_id} {row.new_data} {row.changes}', f'logged only: {row.resource_type} {row.new_data}'


@AUDIT_GAP
def test_an_ai_drafted_comment_is_recorded_with_its_text(world):
    r = api(world['admin']).post('/api/v1/auth/gradebook/ai-comment/', {
        'student': str(world['kid'].id), 'term': str(world['term'].id)}, format='json')
    assert r.status_code == 200
    text = r.json()['comment']
    assert any(text in str(row.new_data) for row in AuditLog.objects.all()), 'no log entry holds the drafted text'


# -- AI reaching families ----------------------------------------------------------------------------------------------

def test_a_parent_does_not_receive_unreviewed_risk_scores(world):
    StudentRisk = apps.get_model('analytics', 'StudentRisk')
    StudentRisk.objects.create(student=world['kid'], risk_level='critical', risk_score=91,
                               factors={'dropout_risk': 91.0, 'fee_default_risk': 77.0})
    r = api(world['parent']).get('/api/v1/ai/student-predictions/')
    assert r.status_code == 403 or r.json() == [], f'parent received: {str(r.json())[:250]}'


def test_a_parent_sees_only_their_own_child(world):
    r = api(world['parent']).get('/api/v1/auth/portal/children/')
    assert r.status_code == 200
    body = str(r.json())
    assert 'Ava Chen' in body and 'Ben Diaz' not in body
    assert api(world['parent']).get(f"/api/v1/auth/gradebook/students/{world['other'].id}/grades/").status_code in (403, 404)


# -- Other places risk information could reach families ------------------------------------------------------------------

def _absent(world, student, days=10):
    Record = apps.get_model('education_attendance', 'AttendanceRecord')
    with use_tenant(world['a']):
        for i in range(1, days + 1):
            Record.objects.create(tenant=world['a'], student=student, date=datetime.date.today() - datetime.timedelta(days=i),
                                  status='absent')


@pytest.mark.parametrize('who', ['parent', 'student'])
@pytest.mark.parametrize('url', ['/api/v1/auth/analytics/at-risk-students/', '/api/v1/auth/analytics/ai-insights/',
                                 '/api/v1/auth/attendance/at-risk/', '/api/v1/auth/analytics/student/{kid}/'])
def test_families_get_no_risk_information(world, who, url):
    from django.core.cache import cache
    cache.clear()
    _absent(world, world['kid'])
    _absent(world, world['other'])
    user = world['parent'] if who == 'parent' else student_login(world['a'], 'pupil2@a.test')
    r = api(user).get(url.format(kid=world['kid'].id))
    assert r.status_code == 403, f'{who} got {r.status_code}: {str(r.json())[:200]}'


@pytest.mark.parametrize('name', ['report comment', 'lesson plan'])
def test_switching_ai_off_also_stops_the_template_drafts(world, name):
    _off(world)
    url, body = _calls(world)[name]
    r = api(world['admin']).post(url, body, format='json')
    assert r.status_code == 403, f'{name} still answered {r.status_code}'


def test_a_saved_translation_is_not_shown_while_translation_is_off(world):
    provider = mock.Mock(provider='fake')
    Announcement = apps.get_model('education_communication', 'Announcement')
    Cache = apps.get_model('education_communication', 'TranslationCache')
    with use_tenant(world['a']):
        note = Announcement.objects.create(tenant=world['a'], title='Trip', body='Friday.', audience='all')
        Cache.objects.create(tenant=world['a'], text_hash=hashlib.sha256(b'Trip\nFriday.').hexdigest(), language='es', translated_text='Viernes.')
    url = f'/api/v1/auth/communication/announcements/{note.pk}/translate/'
    with mock.patch('services.ai.llm.get_llm_client', return_value=provider):
        assert api(world['admin']).post(url, {'target_language': 'es'}, format='json').json()['translated_text'] == 'Viernes.'
        _off(world)
        assert api(world['admin']).post(url, {'target_language': 'es'}, format='json').status_code == 403


@pytest.mark.parametrize('url', ['/api/v1/ai/student-predictions/', '/api/v1/auth/attendance/analytics/',
                                 '/api/v1/auth/attendance/at-risk/', '/api/v1/auth/analytics/student/{kid}/'])
def test_teachers_still_see_risk_information(world, url):
    with use_tenant(world['a']):
        apps.get_model('education_academics', 'Teacher').objects.create(
            tenant=world['a'], full_name='Tess Teacher', email='tess@a.test', employee_id='T1', joining_date='2020-01-01',
            monthly_salary=50000, national_id='12345-6789', phone='555-0100')
    teacher = get_user_model().objects.get(email='tess@a.test')
    r = api(teacher).get(url.format(kid=world['kid'].id))
    assert r.status_code != 403, str(r.json())[:200]
