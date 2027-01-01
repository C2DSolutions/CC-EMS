"""The family dashboard shows only real records: nothing is invented for an account with no student, or for missing marks."""
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from tests.test_two_school_ids_and_logins import _signup, _student

URL = '/api/v1/auth/parent/dashboard/'


@pytest.fixture
def school(db):
    return _signup('Alder Academy', 'head@alder.test')[1]


def test_an_account_with_no_student_gets_no_profile(school):
    res = school.get(URL)
    assert res.status_code == 404, res.content
    assert res.json() == {'error': 'No student is linked to this account.'}


def test_a_new_student_has_no_made_up_class_attendance_or_grade(school):
    assert _student(school, 'Amy Alder', 'amy@alder.test').status_code == 201
    user, _ = get_user_model().objects.get_or_create(email='amy@alder.test')
    api = APIClient()
    api.force_authenticate(user)
    res = api.get(URL)
    assert res.status_code == 200, res.content
    body = res.json()
    assert body['student_name'] == 'Amy Alder'
    assert [body[k] for k in ('class', 'section', 'attendance_percentage', 'gpa')] == [None] * 4
    assert body['fee_balance'] == 0
