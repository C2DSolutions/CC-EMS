"""One school's people must never list, open or plant files in another school."""
from importlib import import_module

import pytest
from django.apps import apps
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from services.core.storage.models import StoredFile
from services.core.tenants.signup import create_school_with_admin

pytestmark = pytest.mark.django_db

BY_KEY = '/api/v1/storage/download-url/'
UPLOAD = '/api/v1/storage/upload/'
PASSWORD = 'Sturdy-Pass-91x'


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


def _school(name, email):
    school, _ = create_school_with_admin(school_name=name, admin_email=email, admin_name=name + ' Head', password=PASSWORD)
    api = APIClient()
    res = api.post('/api/v1/auth/login/', {'email': email, 'password': PASSWORD}, format='json')
    assert res.status_code == 200, res.content
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['access']}")
    return school, api


@pytest.fixture
def two_schools():
    return _school('Alpha School', 'head@alpha.test'), _school('Beta School', 'head@beta.test')


def _upload(api, **extra):
    data = {'file': SimpleUploadedFile('report.pdf', b'%PDF private', content_type='application/pdf'), **extra}
    return api.post(UPLOAD, data, format='multipart')


def test_another_schools_admin_cannot_open_a_file(two_schools):
    (_, alpha), (_, beta) = two_schools
    saved = _upload(alpha).json()

    assert beta.get(BY_KEY, {'storage_key': saved['storage_key']}).status_code == 403
    assert beta.get(f"/api/v1/storage/files/{saved['file_id']}/download-url/").status_code == 404
    assert alpha.get(BY_KEY, {'storage_key': saved['storage_key']}).status_code == 200
    assert alpha.get(f"/api/v1/storage/files/{saved['file_id']}/download-url/").status_code == 200


def test_the_request_cannot_choose_which_school_a_file_is_filed_under(two_schools):
    (_, alpha), (beta_school, _) = two_schools
    res = _upload(alpha, tenant_code=beta_school.subdomain)

    assert res.status_code == 200, res.content
    assert not res.json()['storage_key'].startswith(f'tenant/{beta_school.subdomain}/')


@pytest.mark.parametrize('bucket', ['backups', 'public', 'anything'])
def test_uploads_only_go_to_private_media_or_reports(two_schools, bucket):
    (_, alpha), _ = two_schools

    assert _upload(alpha, bucket_type=bucket).status_code == 400
    assert not StoredFile.objects.exists()


def test_files_saved_before_the_change_are_given_their_school(two_schools):
    (alpha, _), (beta, _) = two_schools
    head = alpha.memberships.get().user

    def old(key, **extra):
        return StoredFile.objects.create(storage_key=key, original_name='f.pdf', **{'tenant_code': 'default', **extra})

    by_uploader = old('a.pdf', uploaded_by=head, tenant_code=beta.subdomain)     # the old code let the request name the school
    by_path = old('b.pdf', tenant_code=beta.subdomain)
    unknown = old('c.pdf')
    import_module('services.core.storage.migrations.0003_assign_file_schools').assign(apps, None)

    assert [StoredFile.objects.get(pk=f.pk).tenant_id for f in (by_uploader, by_path, unknown)] == [alpha.pk, beta.pk, None]
