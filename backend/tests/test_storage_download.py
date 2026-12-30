"""Asking for a download link by storage path must not open other people's files or the backups."""
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from services.core.storage.models import StoredFile
from services.core.tenants.models import School, TenantMembership

pytestmark = pytest.mark.django_db

BY_KEY = '/api/v1/storage/download-url/'


@pytest.fixture
def school():
    return School.objects.create(tenant_code='DLS', name='Download School', subdomain='download', is_active=True)


def _person(school, role, email):
    user = get_user_model().objects.create_user(email=email, password='x-Long-Pass-9182', full_name=role)
    TenantMembership.objects.create(user=user, school=school, role=role, is_primary=True)
    api = APIClient()
    api.force_authenticate(user)
    return user, api


def _record(key, bucket='media', **extra):
    return StoredFile.objects.create(tenant_code='download', storage_key=key, bucket_type=bucket, original_name='f.pdf', **extra)


@pytest.mark.parametrize('role', ['parent', 'student', 'teacher', 'admin'])
def test_a_path_with_no_record_is_refused(school, role):
    _, api = _person(school, role, f'{role}@dl.test')
    r = api.get(BY_KEY, {'storage_key': 'student-documents/2026/12/medical.pdf'})
    assert r.status_code == 403 and 'url' not in r.json()


@pytest.mark.parametrize('role', ['parent', 'admin'])
@pytest.mark.parametrize('asked', ['backups', 'media', None])
def test_backups_are_never_handed_out(school, role, asked):
    _, api = _person(school, role, f'{role}@dl.test')
    stored = _record('db/2026-12-30.sql.gz', bucket='backups')
    params = {'storage_key': stored.storage_key, **({'bucket_type': asked} if asked else {})}
    assert api.get(BY_KEY, params).status_code == 403
    assert api.get(f'/api/v1/storage/files/{stored.id}/download-url/').status_code == 403


def test_someone_elses_recorded_file_is_refused(school):
    owner, _ = _person(school, 'parent', 'owner@dl.test')
    _, other = _person(school, 'parent', 'other@dl.test')
    stored = _record('tenant/download/uploads/a_report.pdf', uploaded_by=owner)
    assert other.get(BY_KEY, {'storage_key': stored.storage_key}).status_code == 403


def test_your_own_file_still_opens_and_the_request_cannot_choose_the_storage_area(school):
    owner, api = _person(school, 'parent', 'owner@dl.test')
    stored = _record('tenant/download/uploads/a_report.pdf', uploaded_by=owner)
    r = api.get(BY_KEY, {'storage_key': stored.storage_key, 'bucket_type': 'public'})
    assert r.status_code == 200
    assert '/media/tenant/download/uploads/a_report.pdf?' in r.json()['url']     # not the public area
