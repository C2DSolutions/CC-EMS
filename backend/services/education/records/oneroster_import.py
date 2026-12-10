"""OneRoster roster import (1EdTech OneRoster 1.1 and 1.2 CSV bulk files, zipped): classes, teachers and students.

A district or learning platform sends a zip with ``classes.csv``, ``users.csv`` and ``enrollments.csv``. This converts them into rows for the
school's own data-pack importer (kinds ``classes``, ``staff`` and ``students``) so the same checks, plan limits and "add what is new, skip what
exists" rules apply. Parents, grades, results and demographics files are not read. A preview shows what would happen; the commit is one transaction.
"""
from __future__ import annotations

import csv
import io
import zipfile

from django.db import transaction
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from services.core.tenants.context import get_current_tenant
from services.education.imports import api as import_api
from services.education.imports import engine
from services.education.imports.specs import KINDS
from services.education.students.access import audit_write

from .standards_views import SchoolAdmin

MAX_ZIP = 20 * 1024 * 1024
MAX_UNPACKED = 60 * 1024 * 1024


def _read_zip(raw: bytes) -> dict[str, list[dict]]:
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as exc:
        raise ValueError('This is not a zip file. Upload the OneRoster zip (classes.csv, users.csv, enrollments.csv).') from exc
    if sum(i.file_size for i in z.infolist()) > MAX_UNPACKED:
        raise ValueError('The zip unpacks to more than 60 MB. Send a smaller file.')
    out = {}
    for name in ('classes', 'users', 'enrollments'):
        member = next((n for n in z.namelist() if n.lower().rsplit('/', 1)[-1] == f'{name}.csv'), None)
        if member is None:
            out[name] = []
            continue
        text = z.read(member).decode('utf-8-sig', errors='replace')
        out[name] = [r for r in csv.DictReader(io.StringIO(text)) if (r.get('status') or 'active').strip().lower() != 'tobedeleted']
    if not out['users']:
        raise ValueError('users.csv is missing or empty. A OneRoster zip needs at least users.csv.')
    return out


def _rows(kind: str, dicts: list[dict]) -> list[list]:
    """A header row of the kind's own labels, then one row per dict (keyed by the kind's column keys)."""
    cols = KINDS[kind]['columns']
    return [[label for _k, label, _r, _a in cols]] + [[d.get(k, '') for k, _l, _r, _a in cols] for d in dicts]


def convert(files: dict[str, list[dict]]) -> tuple[dict[str, list[list]], dict]:
    warnings, classes_in = [], files['classes']
    homerooms = [c for c in classes_in if (c.get('classType') or '').lower() == 'homeroom']
    chosen = homerooms or classes_in
    class_title = {c['sourcedId']: (c.get('title') or '').strip() for c in chosen if c.get('title')}
    class_rows = [{'name': c['title'].strip(), 'grade_level': ((c.get('grades') or '').split(',')[0].strip().lstrip('0') or ''), 'code': (c.get('classCode') or '')[:20]}
                  for c in chosen if (c.get('title') or '').strip()]

    by_user: dict[str, str] = {}
    for e in files['enrollments']:
        if (e.get('role') or '').lower() == 'student' and e.get('classSourcedId') in class_title and e.get('userSourcedId') not in by_user:
            by_user[e['userSourcedId']] = class_title[e['classSourcedId']]

    staff_rows, student_rows, skipped = [], [], {'teachers_without_email': 0, 'students_without_class': 0, 'other_roles': 0}
    for u in files['users']:
        role = (u.get('role') or '').strip().lower()
        name = ' '.join(x for x in ((u.get('givenName') or '').strip(), (u.get('familyName') or '').strip()) if x)
        if role == 'teacher':
            if not (u.get('email') or '').strip():
                skipped['teachers_without_email'] += 1
                continue
            staff_rows.append({'full_name': name, 'email': u['email'].strip(), 'phone': (u.get('phone') or u.get('sms') or '').strip(),
                               'employee_id': (u.get('identifier') or '').strip(), 'role': 'Teacher'})
        elif role == 'student':
            klass = by_user.get(u.get('sourcedId'))
            if not klass:
                skipped['students_without_class'] += 1
                continue
            student_rows.append({'full_name': name, 'class': klass, 'student_id': (u.get('identifier') or '').strip(),
                                 'email': (u.get('email') or '').strip(), 'phone': (u.get('sms') or u.get('phone') or '').strip()})
        else:
            skipped['other_roles'] += 1
    if skipped['teachers_without_email']:
        warnings.append(f"{skipped['teachers_without_email']} teacher(s) have no email address, which becomes their sign-in, so they were left out.")
    if skipped['students_without_class']:
        warnings.append(f"{skipped['students_without_class']} student(s) are not enrolled in a homeroom class and were left out.")
    if not homerooms and classes_in:
        warnings.append('No class has the type "homeroom", so every class was used as a class students belong to.')
    rows = {'classes': _rows('classes', class_rows), 'staff': _rows('staff', staff_rows), 'students': _rows('students', student_rows)}
    return rows, {'counts': {'classes': len(class_rows), 'teachers': len(staff_rows), 'students': len(student_rows)}, 'skipped': skipped, 'warnings': warnings,
                  'not_read': ['Parents and guardians', 'Grades, results and line items', 'Demographics']}


@api_view(['POST'])
@permission_classes([SchoolAdmin])
@parser_classes([MultiPartParser, FormParser])
def import_roster(request):
    """Preview (default) or ``commit=1`` a OneRoster zip. Classes first, then teachers, then students; all or nothing."""
    upload = request.FILES.get('file')
    if upload is None:
        return Response({'error': 'Choose the OneRoster zip file.'}, status=status.HTTP_400_BAD_REQUEST)
    if upload.size > MAX_ZIP:
        return Response({'error': 'The file is larger than 20 MB.'}, status=status.HTTP_400_BAD_REQUEST)
    try:
        rows, report = convert(_read_zip(upload.read()))
    except ValueError as exc:
        return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    if request.data.get('commit') not in ('1', 'true', True):
        return Response({**report, 'committed': False})
    school = get_current_tenant()
    results = {}
    try:
        with transaction.atomic():
            for kind in ('classes', 'staff', 'students'):
                if len(rows[kind]) < 2:
                    results[kind] = {'added': 0, 'skipped': 0, 'failed': 0, 'problems': []}
                    continue
                result, message = engine.check_rows(kind, KINDS[kind], rows[kind], school, 'add')
                if message:
                    raise ValueError(f'{kind}: {message}')
                engine.apply_plan_limit(kind, school, result['rows'])
                engine.apply_rows(KINDS[kind], result)
                run = import_api.record_run_for(school, request.user, kind, upload.name, result['rows'], 'add')
                results[kind] = {'added': run.added, 'skipped': run.skipped, 'failed': run.failed, 'problems': engine.problems_of(result['rows'])[:50]}
    except (ValueError, engine.ApplyError) as exc:
        return Response({'error': f'Nothing was imported: {str(exc)[:300]}'}, status=status.HTTP_400_BAD_REQUEST)
    audit_write(request, 'CREATE', 'education/records/oneroster-import', None, {'file': upload.name, 'results': {k: v['added'] for k, v in results.items()}})
    return Response({**report, 'committed': True, 'results': results})
