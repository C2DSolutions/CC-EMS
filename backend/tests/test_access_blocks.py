"""Features a school's administrator switches off for a group or for one person."""
import pytest
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from services.core.tenants.models import TenantMembership
from services.core.tenants.context import use_tenant
from services.education.academics.models import SchoolClass
from tests.conftest import SchoolFactory, StudentFactory, UserFactory

URL = '/api/v1/security/access-blocks/'


def _client(user):
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(user).access_token}')
    return c


@pytest.fixture
def school(db):
    s = SchoolFactory(name='Hillside School')
    people = {}
    for name, role in (('admin', 'admin'), ('teacher', 'teacher'), ('other', 'teacher')):
        user = UserFactory(email=f'{name}@hillside.test')
        TenantMembership.objects.create(user=user, school=s, role=role, is_primary=True)
        people[name] = user
    return s, people


@pytest.mark.django_db
def test_switching_a_feature_off_for_a_group_and_for_one_person(school):
    s, p = school
    admin, teacher, other = _client(p['admin']), _client(p['teacher']), _client(p['other'])
    assert teacher.get('/api/v1/auth/library/books/').status_code == 200
    assert teacher.get(URL).status_code == 403
    assert admin.put(URL, {'group': 'teacher', 'blocked': ['library']}, format='json').status_code == 200
    r = teacher.get('/api/v1/auth/library/books/')
    assert r.status_code == 403 and 'switched off' in r.json()['detail']
    assert admin.get('/api/v1/auth/library/books/').status_code == 200  # administrators keep everything
    assert teacher.get('/api/v1/billing/subscription/').json()['blocked'] == ['library']
    admin.put(URL, {'group': 'teacher', 'blocked': []}, format='json')
    # One person only.
    admin.put(URL, {'user': str(p['teacher'].pk), 'blocked': ['library']}, format='json')
    assert teacher.get('/api/v1/auth/library/books/').status_code == 403
    assert other.get('/api/v1/auth/library/books/').status_code == 200
    admin.put(URL, {'user': str(p['teacher'].pk), 'blocked': []}, format='json')
    assert teacher.get('/api/v1/auth/library/books/').status_code == 200


@pytest.mark.django_db
def test_bad_requests_are_refused(school):
    s, p = school
    admin = _client(p['admin'])
    assert admin.put(URL, {'group': 'teacher', 'blocked': ['everything']}, format='json').status_code == 400
    assert admin.put(URL, {'group': 'admin', 'blocked': ['library']}, format='json').status_code == 400
    assert admin.put(URL, {'user': str(p['admin'].pk), 'blocked': ['library']}, format='json').status_code == 400
    stranger = UserFactory(email='x@elsewhere.test')
    assert admin.put(URL, {'user': str(stranger.pk), 'blocked': ['library']}, format='json').status_code == 404


def test_each_feature_covers_its_own_addresses_only():
    import re

    from services.core.security.access_blocks import FEATURES
    from services.core.security.role_policy import api_path

    def covered(url):
        return sorted(k for k, (_, pattern) in FEATURES.items() if re.match(pattern, api_path(url)))

    assert covered('/api/v1/auth/exams/report-card/5/') == ['results']
    assert covered('/api/v1/auth/exams/quizzes/mine/') == ['quizzes']
    assert covered('/api/v1/auth/portal/5/progress/') == ['results']
    assert covered('/api/v1/auth/portal/5/assignments/') == ['assignments']
    assert covered('/api/v1/auth/finance/invoices/5/receipt/') == ['fees']
    assert covered('/api/v1/invoices/') == ['fees']
    assert covered('/api/v1/auth/education/behaviour/ratings/') == ['behaviour']
    for open_to_all in ('/api/v1/billing/invoices/', '/api/v1/auth/portal/5/overview/', '/api/v1/auth/portal/children/',
                        '/api/v1/auth/students/', '/api/v1/security/rules/', '/api/v1/auth/login/'):
        assert covered(open_to_all) == [], open_to_all


@pytest.mark.django_db
def test_the_dashboard_summary_leaves_out_what_is_switched_off(school):
    s, p = school
    user = UserFactory(email='pupil@hillside.test')
    TenantMembership.objects.create(user=user, school=s, role='student', is_primary=True)
    with use_tenant(s):
        g1 = SchoolClass.objects.create(tenant=s, name='Grade 1', code='G1')
    pupil = StudentFactory(tenant=s, current_class=g1, email=user.email, father_name='', mother_name='', guardian_name='',
                           guardian_phone='')
    me, admin = _client(user), _client(p['admin'])
    url = f'/api/v1/auth/portal/{pupil.pk}/overview/'
    assert me.get(url).json()['hidden'] == []
    admin.put(URL, {'group': 'student', 'blocked': ['fees', 'results']}, format='json')
    data = me.get(url).json()
    assert data['hidden'] == ['fees', 'results'] and data['grades']['average'] is None and data['fees']['next_due'] is None
    assert me.get(f'/api/v1/auth/portal/{pupil.pk}/progress/').status_code == 403
