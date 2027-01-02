"""Changing your own password and sign-in email from Account settings."""
import re
import time

import pytest
from django.core import mail
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from services.core.tenants.models import TenantMembership
from tests.conftest import SchoolFactory, UserFactory

ME = '/api/v1/auth/me/'
CHANGE_PASSWORD = '/api/v1/auth/settings/change-password/'
CONFIRM = '/api/v1/security/email-change/confirm/'
LOGIN = '/api/v1/auth/login/'
REFRESH = '/api/v1/auth/token/refresh/'
PASSWORD = 'Old-password-1'


def _client(user):
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(user).access_token}')
    return c


@pytest.fixture
def acc(db, settings):
    settings.EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
    settings.FRONTEND_ORIGINS = 'https://app.example.test'
    cache.clear()
    school = SchoolFactory(name='Hillside School')
    amy = UserFactory(email='amy@hillside.test', password=PASSWORD)
    TenantMembership.objects.create(user=amy, school=school, role='teacher', is_primary=True)
    return dict(amy=amy, client=_client(amy))


def _token(msg):
    return re.search(r'https://app\.example\.test/confirm-email-change\?token=(\S+)', msg.body).group(1)


def _ask(acc, email='new@hillside.test', password=PASSWORD):
    return acc['client'].put(ME, {'email': email, 'current_password': password}, format='json')


def _email(acc):
    acc['amy'].refresh_from_db()
    return acc['amy'].email


@pytest.mark.django_db
def test_me_never_pretends_to_change_the_password(acc):
    r = acc['client'].put(ME, {'email': 'amy@hillside.test', 'password': 'Brand-new-pass-7'}, format='json')
    assert r.status_code == 400
    assert APIClient().post(LOGIN, {'email': 'amy@hillside.test', 'password': PASSWORD}, format='json').status_code == 200


@pytest.mark.django_db
def test_change_password_takes_effect(acc):
    r = acc['client'].post(CHANGE_PASSWORD, {'old_password': PASSWORD, 'new_password': 'Brand-new-pass-7'}, format='json')
    assert r.status_code == 200
    assert APIClient().post(LOGIN, {'email': 'amy@hillside.test', 'password': 'Brand-new-pass-7'}, format='json').status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize('password', ['', 'Wrong-password-1'])
def test_email_change_needs_the_current_password(acc, password):
    r = _ask(acc, password=password)
    assert r.status_code == 400 and _email(acc) == 'amy@hillside.test' and not mail.outbox


@pytest.mark.django_db
def test_wrong_password_guesses_are_limited(acc):
    for _ in range(5):
        assert _ask(acc, password='Wrong-password-1').status_code == 400
    assert _ask(acc).status_code == 429


@pytest.mark.django_db
def test_email_changes_only_after_the_new_address_confirms(acc):
    acc['amy'].firebase_uid = 'google-of-old-address'
    acc['amy'].save(update_fields=['firebase_uid'])
    r = _ask(acc, email='New@Hillside.test')
    assert r.status_code == 200 and r.json()['pending_email'] == 'new@hillside.test'
    assert r.json()['email'] == _email(acc) == 'amy@hillside.test'
    assert [m.to for m in mail.outbox] == [['new@hillside.test'], ['amy@hillside.test']]
    assert 'token=' not in mail.outbox[1].body  # the old address cannot confirm
    token = _token(mail.outbox[0])
    assert APIClient().post(CONFIRM, {'token': token + 'x'}, format='json').status_code == 400
    assert APIClient().post(CONFIRM, {'token': token}, format='json').status_code == 200
    assert _email(acc) == 'new@hillside.test' and acc['amy'].firebase_uid is None
    assert APIClient().post(LOGIN, {'email': 'new@hillside.test', 'password': PASSWORD}, format='json').status_code == 200
    assert APIClient().post(CONFIRM, {'token': token}, format='json').status_code == 400  # works once


@pytest.mark.django_db
def test_changing_the_password_cancels_a_pending_email_change(acc):
    _ask(acc)
    token = _token(mail.outbox[0])
    acc['client'].post(CHANGE_PASSWORD, {'old_password': PASSWORD, 'new_password': 'Brand-new-pass-7'}, format='json')
    assert APIClient().post(CONFIRM, {'token': token}, format='json').status_code == 400
    assert _email(acc) == 'amy@hillside.test'


@pytest.mark.django_db
def test_email_in_use_or_invalid_is_refused(acc):
    UserFactory(email='taken@hillside.test')
    assert _ask(acc, email='TAKEN@hillside.test').status_code == 400
    assert _ask(acc, email='not-an-address').status_code == 400
    assert not mail.outbox and _email(acc) == 'amy@hillside.test'


@pytest.mark.django_db
def test_email_stays_when_no_mail_can_be_sent(acc, settings):
    settings.EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
    r = acc['client'].put(ME, {'email': 'new@hillside.test', 'current_password': PASSWORD, 'full_name': 'Amy New'},
                          format='json')
    assert r.status_code == 503 and _email(acc) == 'amy@hillside.test' and acc['amy'].first_name != 'Amy'


@pytest.mark.django_db
def test_other_profile_fields_need_no_password(acc):
    r = acc['client'].put(ME, {'email': 'AMY@hillside.test', 'full_name': 'Amy Khan'}, format='json')
    assert r.status_code == 200 and _email(acc) == 'amy@hillside.test' and acc['amy'].last_name == 'Khan'


@pytest.mark.django_db
def test_changing_the_password_signs_out_other_devices(acc):
    other = _client(acc['amy'])
    old_refresh = str(RefreshToken.for_user(acc['amy']))
    time.sleep(1.1)  # sign-out times are whole seconds
    r = acc['client'].post(CHANGE_PASSWORD, {'old_password': PASSWORD, 'new_password': 'Brand-new-pass-7'}, format='json')
    assert r.status_code == 200
    assert other.get(ME).status_code == 401
    assert APIClient().post(REFRESH, {'refresh': old_refresh}, format='json').status_code == 401
    mine = APIClient()
    mine.credentials(HTTP_AUTHORIZATION=f"Bearer {r.json()['access']}")
    assert mine.get(ME).status_code == 200
    assert APIClient().post(REFRESH, {'refresh': r.json()['refresh']}, format='json').status_code == 200
