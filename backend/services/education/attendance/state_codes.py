"""Attendance codes for state reports (US). Each school maps its own reasons to the codes its state asks for, then downloads a coded file.

No state's code list is built in: the codes differ by state and change, so the school enters the ones its state portal expects.
Until a reason has a code, the file shows the reason's name.
"""
from __future__ import annotations

import csv
from datetime import date

from django.http import HttpResponse
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from services.core.accounts.decorators import is_admin
from services.core.tenants.context import get_current_tenant
from services.education.students.access import audit_write

from .models import REASONS, AttendanceRecord

STATUSES = [('present', 'Present'), ('absent', 'Absent'), ('late', 'Tardy'), ('excused', 'Excused absence'), ('holiday', 'Holiday'),
            ('early_dismissal', 'Early dismissal')]
MAX_CODE = 12


def _cfg(school) -> dict:
    return (school.settings_json or {}).get('attendance_state_codes') or {}


def code_for(cfg: dict, status_key: str, reason: str) -> str:
    """The reason's code if there is one, else the status's code, else ''."""
    return (cfg.get('reasons') or {}).get(reason or '', '') or (cfg.get('statuses') or {}).get(status_key, '')


@api_view(['GET', 'PUT'])
@permission_classes([IsAuthenticated])
def state_codes(request):
    if not is_admin(request.user):
        return Response({'error': 'Only school administrators can set attendance codes.'}, status=status.HTTP_403_FORBIDDEN)
    school = get_current_tenant()
    if request.method == 'PUT':
        d = request.data or {}
        valid_reasons, valid_statuses = {k for k, _ in REASONS}, {k for k, _ in STATUSES}
        out = {'reasons': {}, 'statuses': {}}
        for name, valid in (('reasons', valid_reasons), ('statuses', valid_statuses)):
            for k, v in (d.get(name) or {}).items():
                v = str(v or '').strip()
                if k not in valid:
                    return Response({'error': f'Unknown {name[:-1]}: {k}'}, status=status.HTTP_400_BAD_REQUEST)
                if len(v) > MAX_CODE:
                    return Response({'error': f'A code is at most {MAX_CODE} characters.'}, status=status.HTTP_400_BAD_REQUEST)
                if v:
                    out[name][k] = v
        school.settings_json = {**(school.settings_json or {}), 'attendance_state_codes': out}
        school.save(update_fields=['settings_json'])
        audit_write(request, 'UPDATE', 'attendance/state-codes', None, {'reasons': len(out['reasons']), 'statuses': len(out['statuses'])})
    cfg = _cfg(school)
    return Response({'reasons': [{'key': k, 'label': v, 'code': (cfg.get('reasons') or {}).get(k, '')} for k, v in REASONS],
                     'statuses': [{'key': k, 'label': v, 'code': (cfg.get('statuses') or {}).get(k, '')} for k, v in STATUSES]})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def state_report(request):
    """A CSV of attendance between ``from`` and ``to`` (dates), one row per student per day, with the school's state code."""
    if not is_admin(request.user):
        return Response({'error': 'Only school administrators can download this.'}, status=status.HTTP_403_FORBIDDEN)
    try:
        start, end = date.fromisoformat(request.GET.get('from', '')), date.fromisoformat(request.GET.get('to', ''))
    except ValueError:
        return Response({'error': 'Give from and to dates like 2026-09-01.'}, status=status.HTTP_400_BAD_REQUEST)
    if end < start or (end - start).days > 366:
        return Response({'error': 'Choose a range of at most one year.'}, status=status.HTTP_400_BAD_REQUEST)
    cfg = _cfg(get_current_tenant())
    reasons = dict(REASONS)
    resp = HttpResponse(content_type='text/csv')
    resp['Content-Disposition'] = f'attachment; filename="attendance-{start}-{end}.csv"'
    w = csv.writer(resp)
    w.writerow(['Student ID', 'Student', 'Date', 'Status', 'Excused', 'Reason', 'State code'])
    for r in AttendanceRecord.objects.filter(date__gte=start, date__lte=end).select_related('student').order_by('date', 'student__student_id'):
        w.writerow([r.student.student_id, r.student.full_name, r.date.isoformat(), r.status, 'yes' if (r.is_excused or r.status == 'excused') else 'no',
                    reasons.get(r.reason, ''), code_for(cfg, r.status, r.reason)])
    audit_write(request, 'EXPORT', 'attendance/state-report', None, {'from': str(start), 'to': str(end)})
    return resp
