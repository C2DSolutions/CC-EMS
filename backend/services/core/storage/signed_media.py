"""Private uploaded files on local disk.

Uploads (student documents, admission files, exports, photos) must not be readable by anyone who guesses a path.
Every link handed out by the storage carries an expiry time and a signature made with SECRET_KEY, and `serve_media`
refuses anything else. With S3/R2 storage the bucket's own signed links do this job instead.
"""
from __future__ import annotations

import mimetypes
import time
from urllib.parse import unquote

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.http import FileResponse, Http404, HttpResponseForbidden
from django.utils._os import safe_join
from django.utils.crypto import constant_time_compare, salted_hmac
from django.views.decorators.http import require_safe

# Types a browser may show in place. Everything else is downloaded, so an uploaded HTML or SVG file cannot run
# script on this site.
INLINE_TYPES = {'image/jpeg', 'image/png', 'image/gif', 'image/webp', 'application/pdf'}


def _signature(name: str, expires: int) -> str:
    return salted_hmac('signed-media', f'{name}:{expires}', algorithm='sha256').hexdigest()


class SignedFileSystemStorage(FileSystemStorage):
    def url(self, name, expire=None):
        url = super().url(name)
        ttl = int(expire or getattr(settings, 'STORAGE_SIGNED_URL_EXPIRY', 3600))
        # Rounded so the same file keeps the same link for a while and the browser can cache it.
        expires = (int(time.time()) // ttl + 2) * ttl
        # Signed relative to MEDIA_URL, so storages rooted in a subfolder (reports/, public/) match too.
        relative = unquote(url[len(settings.MEDIA_URL):])
        return f'{url}?e={expires}&s={_signature(relative, expires)}'


@require_safe
def serve_media(request, path):
    try:
        expires = int(request.GET.get('e', ''))
    except ValueError:
        return HttpResponseForbidden('This link is not valid.')
    if expires < time.time() or not constant_time_compare(request.GET.get('s', ''), _signature(path, expires)):
        return HttpResponseForbidden('This link is not valid or has expired.')
    try:
        handle = open(safe_join(str(settings.MEDIA_ROOT), path), 'rb')
    except (OSError, ValueError):
        raise Http404('File not found.')
    content_type = mimetypes.guess_type(path)[0] or 'application/octet-stream'
    response = FileResponse(handle, content_type=content_type, as_attachment=content_type not in INLINE_TYPES)
    response['Cache-Control'] = 'private, max-age=3600'
    response['X-Content-Type-Options'] = 'nosniff'
    return response
