"""Uploaded files are only served through signed, unexpired links."""
import pytest
from django.http import Http404
from django.test import RequestFactory

from services.core.storage.signed_media import SignedFileSystemStorage, serve_media


@pytest.fixture
def storage(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.MEDIA_URL = '/media/'
    (tmp_path / 'docs').mkdir()
    (tmp_path / 'docs' / 'birth cert.pdf').write_bytes(b'%PDF secret')
    (tmp_path / 'docs' / 'page.html').write_bytes(b'<script></script>')
    return SignedFileSystemStorage(location=tmp_path, base_url='/media/')


def get(url, path):
    return serve_media(RequestFactory().get(url), path=path)


def test_signed_link_serves_the_file(storage):
    response = get(storage.url('docs/birth cert.pdf'), 'docs/birth cert.pdf')
    assert response.status_code == 200
    assert b''.join(response.streaming_content) == b'%PDF secret'


def test_link_without_signature_is_refused(storage):
    assert get('/media/docs/birth%20cert.pdf', 'docs/birth cert.pdf').status_code == 403


def test_signature_of_one_file_does_not_open_another(storage):
    assert get(storage.url('docs/page.html'), 'docs/birth cert.pdf').status_code == 403


def test_expired_link_is_refused(storage, monkeypatch):
    url = storage.url('docs/birth cert.pdf', expire=60)
    monkeypatch.setattr('time.time', lambda: 10 ** 11)
    assert get(url, 'docs/birth cert.pdf').status_code == 403


def test_html_is_downloaded_not_displayed(storage):
    response = get(storage.url('docs/page.html'), 'docs/page.html')
    assert response['Content-Disposition'].startswith('attachment')


def test_missing_file_is_404(storage):
    with pytest.raises(Http404):
        get(storage.url('docs/none.pdf'), 'docs/none.pdf')
