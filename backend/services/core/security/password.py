"""Forgotten passwords and email verification (P3)."""
from __future__ import annotations

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from . import mailer, policy

RESET_LIMIT = 5  # per email address and per IP address, per hour
VERIFY_SALT = 'email-verification'
VERIFY_DAYS = 3
CHANGE_SALT = 'email-change'
CHANGE_HOURS = 24


def app_origin(request) -> str:
    """Where links in emails should point: the app the request came from (if it is ours), else the first known one."""
    from services.education.integrations.api import allowed_origins, safe_origin

    origin = safe_origin(request.headers.get('Origin', '') or (request.data.get('origin') if hasattr(request, 'data') else ''))
    if origin:
        return origin
    known = allowed_origins()
    return known[0] if known else 'http://localhost:5173'


def _limited(key: str) -> bool:
    count = cache.get(key, 0)
    if count >= RESET_LIMIT:
        return True
    cache.set(key, count + 1, 3600)
    return False


def request_reset(request, email: str) -> None:
    """Email a reset link if the account exists. Says nothing about whether it does (the caller answers the same)."""
    email = (email or '').strip().lower()
    ip = policy.client_ip(request) or 'unknown'
    if _limited(f'pwreset:email:{email}') or _limited(f'pwreset:ip:{ip}'):
        return
    user = get_user_model().objects.filter(email__iexact=email, is_active=True).first()
    if user is None:
        return
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    link = f'{app_origin(request)}/reset-password?uid={uid}&token={token}'
    school = policy.user_school(user)
    text, html = mailer.layout('Reset your password', [
        f'Hello {user.full_name or ""}'.strip() + ',',
        'Someone (hopefully you) asked to reset the password for this account. Use the button below to choose a new one. '
        'The link works once and expires in a few days.',
        'If you did not ask for this, you can ignore this email; your password stays the same.',
    ], button=('Choose a new password', link), school_name=getattr(school, 'name', ''))
    mailer.send('password_reset', [user.email], 'Reset your password', text, html, school=school)


def user_from_uid(uid: str):
    try:
        pk = force_str(urlsafe_base64_decode(uid))
        return get_user_model().objects.filter(pk=pk, is_active=True).first()
    except Exception:
        return None


def confirm_reset(uid: str, token: str, password: str) -> tuple[bool, str]:
    user = user_from_uid(uid)
    if user is None or not default_token_generator.check_token(user, token):
        return False, 'This reset link is not valid any more. Ask for a new one.'
    problems = policy.password_problems(password, user)
    if problems:
        return False, ' '.join(problems)
    user.set_password(password)
    user.save(update_fields=['password'])
    policy.unlock(user)
    policy.revoke_sessions(user)  # anyone signed in with the old password is signed out
    notify_changed(user)
    return True, 'Your password has been changed. Sign in with the new one.'


def notify_changed(user) -> None:
    school = policy.user_school(user)
    text, html = mailer.layout('Your password was changed', [
        f'The password for {user.email} was just changed.',
        'If this was you, there is nothing to do. If it was not, reset your password straight away with "Forgot password?" '
        'on the sign-in page, and tell the school office.',
    ], school_name=getattr(school, 'name', ''))
    mailer.send('password_changed', [user.email], 'Your password was changed', text, html, school=school)


def send_verification(request, user) -> bool:
    token = signing.TimestampSigner(salt=VERIFY_SALT).sign(f'{user.pk}:{user.email.lower()}')
    link = f'{app_origin(request)}/verify-email?token={token}'
    school = policy.user_school(user)
    text, html = mailer.layout('Confirm your email address', [
        f'Please confirm that {user.email} is your email address, so the school can reach you (for example to reset your password).',
    ], button=('Confirm my email', link), school_name=getattr(school, 'name', ''))
    return mailer.send('verify_email', [user.email], 'Confirm your email address', text, html, school=school)


def confirm_verification(token: str) -> tuple[bool, str]:
    try:
        value = signing.TimestampSigner(salt=VERIFY_SALT).unsign(token, max_age=VERIFY_DAYS * 86400)
    except signing.SignatureExpired:
        return False, 'This link has expired. Send a new one from Account settings.'
    except signing.BadSignature:
        return False, 'This link is not valid.'
    pk, email = value.split(':', 1)
    user = get_user_model().objects.filter(pk=pk).first()
    if user is None or user.email.lower() != email:
        return False, 'This link is for an email address that has since changed.'
    if not user.email_verified:
        user.email_verified = True
        user.save(update_fields=['email_verified'])
    return True, 'Thank you, your email address is confirmed.'


# ---- Changing the sign-in address -------------------------------------------------------------------------------
# The address is what people sign in with and where reset links go, so it only changes after (1) the current
# password and (2) a link opened from the new address. The old address is told both times.


def can_deliver_mail() -> bool:
    """False when mail only goes to the server console, so a link we promise would never arrive."""
    backend = settings.EMAIL_BACKEND
    if backend.endswith('TenantEmailBackend'):
        from services.core.tenants.context import get_current_tenant
        from services.education.integrations.email_backend import school_smtp

        if school_smtp(get_current_tenant())[0] is not None:
            return True
        backend = settings.FALLBACK_EMAIL_BACKEND
    return not backend.endswith(('console.EmailBackend', 'dummy.EmailBackend'))


def request_email_change(request, user, new_email: str, current_password: str) -> tuple[int, str]:
    """(HTTP status, message). 200 means a confirmation link went to the new address; nothing has changed yet."""
    key = f'emailchange:{user.pk}'
    if cache.get(key, 0) >= RESET_LIMIT:
        return 429, 'Too many attempts. Try again in an hour.'
    if not user.has_usable_password():
        return 400, 'Set a password first with "Forgot password?" on the sign-in page, then change your email.'
    if not current_password:
        return 400, 'Enter your current password to change your email.'
    if not user.check_password(current_password):
        cache.set(key, cache.get(key, 0) + 1, 3600)
        return 400, 'Current password is incorrect.'
    try:
        validate_email(new_email)
    except ValidationError:
        return 400, 'Enter a valid email address.'
    if get_user_model().objects.filter(email__iexact=new_email).exclude(pk=user.pk).exists():
        return 400, 'Another account already uses that email address.'
    if not can_deliver_mail():
        return 503, 'Your email address cannot be changed yet: this system is not set up to send email.'
    cache.set(key, cache.get(key, 0) + 1, 3600)  # also limits how many links one account can send

    # The password fingerprint cancels the link if the password is changed or reset in the meantime.
    token = signing.dumps({'u': str(user.pk), 'o': user.email.lower(), 'n': new_email,
                           'h': user.get_session_auth_hash()}, salt=CHANGE_SALT)
    link = f'{app_origin(request)}/confirm-email-change?token={token}'
    school = policy.user_school(user)
    name = getattr(school, 'name', '')
    text, html = mailer.layout('Confirm your new email address', [
        f'Someone asked to use {new_email} to sign in, instead of {user.email}.',
        f'The link works for {CHANGE_HOURS} hours. If this was not you, ignore this email; nothing changes.',
    ], button=('Confirm this address', link), school_name=name)
    if not mailer.send('email_change', [new_email], 'Confirm your new email address', text, html, school=school):
        return 503, 'The email could not be sent. Try again later.'
    text, html = mailer.layout('A change of email address was requested', [
        f'Someone signed in to your account asked to change its address from {user.email} to {new_email}.',
        'If this was not you, change your password now and tell the school office.',
    ], school_name=name)
    mailer.send('email_change_notice', [user.email], 'A change of email address was requested', text, html, school=school)
    return 200, f'We sent a link to {new_email}. Your email changes when you open it.'


def confirm_email_change(token: str) -> tuple[bool, str]:
    try:
        data = signing.loads(token, salt=CHANGE_SALT, max_age=CHANGE_HOURS * 3600)
    except signing.SignatureExpired:
        return False, 'This link has expired. Ask for the change again in Account settings.'
    except signing.BadSignature:
        return False, 'This link is not valid.'
    User = get_user_model()
    user = User.objects.filter(pk=data['u'], is_active=True).first()
    if user is None or user.email.lower() != data['o'] or user.get_session_auth_hash() != data['h']:
        return False, 'This link is not valid any more.'
    old, new = user.email, data['n']
    if User.objects.filter(email__iexact=new).exclude(pk=user.pk).exists():
        return False, 'Another account already uses that email address.'
    user.email = new
    user.email_verified = True
    user.firebase_uid = None  # unlink the Google account of the old address
    user.save(update_fields=['email', 'email_verified', 'firebase_uid'])
    school = policy.user_school(user)
    text, html = mailer.layout('Your sign-in email was changed', [
        f'Your account now signs in with {new} instead of {old}.',
        'If this was not you, tell the school office straight away.',
    ], school_name=getattr(school, 'name', ''))
    mailer.send('email_changed', [old], 'Your sign-in email was changed', text, html, school=school)
    return True, f'Done. Sign in with {new} from now on.'
