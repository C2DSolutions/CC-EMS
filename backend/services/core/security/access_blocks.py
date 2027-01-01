"""Features a school's administrator has switched off, for a whole group (all students...) or for one person.

Kept in School.settings_json['access_blocks']: {"groups": {"student": ["results"]}, "people": {"<user id>": ["library"]}}.
Enforced on every signed-in API request (reading too); the bundled portal summaries drop the same features.
Administrators and the platform owner are never restricted.
"""
from __future__ import annotations

import re

from rest_framework.exceptions import PermissionDenied

# key: (label, API paths after /api/v1/ and any auth/ or education/)
FEATURES = {
    'attendance': ('Attendance', r'attendance/'),
    'results': ('Results, grades and progress', r'exams/(?!quizzes)|gradebook/|portal/[^/]+/progress/'),
    'assignments': ('Assignments and homework', r'portal/[^/]+/(assignments|homework)/|(academics/)?homework'),
    'quizzes': ('Quizzes', r'exams/quizzes/'),
    'timetable': ('Timetable', r'timetable|academics/students/[^/]+/schedule/'),
    'behaviour': ('Behaviour and skills', r'behaviour/'),
    'fees': ('Fees and invoices', r'finance|invoices|payments|fee-structures'),
    'documents': ('Documents and certificates', r'portal/[^/]+/documents/|portal/documents/|students/certificates/'),
    'library': ('Library', r'library/'),
    'transport': ('Transport', r'transport/'),
    'cafeteria': ('Cafeteria', r'cafeteria/'),
    'messages': ('Messages', r'messaging/|messages/|communication/(conversations|messages|inbox|threads)'),
    'ai': ('AI assistant', r'ai/'),
}
GROUPS = {'student': 'Students', 'parent': 'Parents', 'teacher': 'Teachers', 'staff': 'Other staff'}


def group_of(role) -> str | None:
    """The switch group for a role; None for administrators, who are never restricted."""
    if role == 'admin':
        return None
    return role if role in ('student', 'parent', 'teacher') else 'staff'


def saved(school) -> dict:
    data = (getattr(school, 'settings_json', None) or {}).get('access_blocks') or {}
    return {'groups': dict(data.get('groups') or {}), 'people': dict(data.get('people') or {})}


def save(school, *, group=None, user_id=None, blocked=()):
    data = saved(school)
    where, key = ('groups', group) if group else ('people', str(user_id))
    keys = [k for k in FEATURES if k in set(blocked)]
    if keys:
        data[where][key] = keys
    else:
        data[where].pop(key, None)
    school.settings_json = {**(school.settings_json or {}), 'access_blocks': data}
    school.save(update_fields=['settings_json', 'updated_at'])
    return data


def _role(user, school):
    """The role the office sees for this person in Security -> People: the school membership wins over their records."""
    from services.core.accounts.decorators import get_user_role
    from services.core.tenants.models import TenantMembership

    role = get_user_role(user)
    if role == 'admin':
        return role
    member = TenantMembership.objects.filter(school=school, user=user, is_active=True).values_list('role', flat=True).first()
    return member or role


def blocked_for(user, school) -> set[str]:
    """The features switched off for this person in this school."""
    if school is None or getattr(user, 'is_superuser', False):
        return set()
    data = saved(school)
    if not data['groups'] and not data['people']:
        return set()
    group = group_of(_role(user, school))
    if group is None:
        return set()
    return set(data['groups'].get(group, [])) | set(data['people'].get(str(user.pk), []))


def _path(path: str) -> str:
    from .role_policy import api_path

    return api_path(path)


def check(request, user, school):
    """Refuse a request for a feature that is switched off for this person."""
    blocked = blocked_for(user, school)
    if not blocked:
        return
    path = _path(request.path)
    for key in blocked:
        label, pattern = FEATURES.get(key, ('', None))
        if pattern and re.match(pattern, path):
            raise PermissionDenied(f'Your school has switched off “{label}” for your account. Ask the school office.')
