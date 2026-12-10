"""Student program and demographic data for federal and state reporting, and the small-group-safe report built from it.

Administrators read and write; the counsellor reads. Teachers, families and everyone else get nothing here. Every read and write is audited.
"""
from __future__ import annotations

import csv

from django.http import HttpResponse
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from services.core.accounts.decorators import get_user_role

from .access import audit_read, audit_write
from .models import RACE_CHOICES, Student, StudentProgramInfo
from .households import find_student

# Reports that would show a group smaller than this hide the number, so a child cannot be picked out (the usual state rule is 10).
MIN_GROUP = 10


class AdminOrCounsellorRead(BasePermission):
    message = 'Program and demographic information is for administrators (and the counsellor, to read).'

    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated):
            return False
        role = get_user_role(u)
        if role == 'admin':
            return True
        return role == 'counsellor' and request.method in ('GET', 'HEAD', 'OPTIONS')


class ProgramInfoSerializer(serializers.ModelSerializer):
    class Meta:
        model = StudentProgramInfo
        exclude = ['tenant', 'student']
        read_only_fields = ['id', 'updated_at']

    def validate_race(self, value):
        valid = {k for k, _ in RACE_CHOICES}
        if not isinstance(value, list) or any(v not in valid for v in value):
            raise serializers.ValidationError('Choose from the listed race categories.')
        return list(dict.fromkeys(value))


def _student(request, sid):
    from django.http import Http404

    s = find_student(sid)
    # The permission class already limits this to administrators and the counsellor; the school filter is applied by the tenant manager.
    if not s:
        raise Http404('Student not found')
    return s


@api_view(['GET', 'PUT', 'PATCH'])
@permission_classes([AdminOrCounsellorRead])
def student_program_info(request, id):
    student = _student(request, id)
    info = StudentProgramInfo.objects.filter(student=student).first()
    if request.method == 'GET':
        audit_read(request, 'students.program_info', student.pk)
        data = ProgramInfoSerializer(info).data if info else ProgramInfoSerializer().data
        return Response({**data, 'race_choices': [{'key': k, 'label': v} for k, v in RACE_CHOICES]})
    ser = ProgramInfoSerializer(info, data=request.data, partial=True)
    ser.is_valid(raise_exception=True)
    ser.save(student=student, tenant_id=student.tenant_id)
    audit_write(request, 'UPDATE', 'students.program_info', student.pk, {'fields': sorted(request.data.keys())})
    return Response(ser.data)


def _hide(n: int):
    return n if n >= MIN_GROUP or n == 0 else f'<{MIN_GROUP}'


@api_view(['GET'])
@permission_classes([AdminOrCounsellorRead])
def program_report(request):
    """Counts by group for state and federal reports. A group under 10 students is shown as "<10". ``?export=csv`` downloads it."""
    total = Student.objects.filter(is_active=True).count()
    infos = list(StudentProgramInfo.objects.filter(student__is_active=True))
    race_labels = dict(RACE_CHOICES)
    rows = [('Students enrolled', total), ('Hispanic or Latino', sum(1 for i in infos if i.hispanic_latino is True))]
    for k, label in RACE_CHOICES:
        rows.append((f'Race: {label}', sum(1 for i in infos if i.race == [k])))
    rows.append(('Race: two or more', sum(1 for i in infos if len(i.race) > 1)))
    rows += [('Race and ethnicity not reported', total - sum(1 for i in infos if i.race or i.hispanic_latino is not None)),
             ('English learners', sum(1 for i in infos if i.english_learner)), ('IEP (students with disabilities)', sum(1 for i in infos if i.has_iep)),
             ('Section 504 plan', sum(1 for i in infos if i.has_504)), ('Free lunch', sum(1 for i in infos if i.lunch_status == 'free')),
             ('Reduced-price lunch', sum(1 for i in infos if i.lunch_status == 'reduced')), ('Homeless (McKinney-Vento)', sum(1 for i in infos if i.homeless)),
             ('Foster care', sum(1 for i in infos if i.foster_care)), ('Military-connected', sum(1 for i in infos if i.military_connected)),
             ('Migrant', sum(1 for i in infos if i.migrant))]
    out = [{'group': g, 'count': (n if g == 'Students enrolled' else _hide(n))} for g, n in rows]
    audit_read(request, 'students.program_report')
    if request.GET.get('export') == 'csv':
        resp = HttpResponse(content_type='text/csv')
        resp['Content-Disposition'] = 'attachment; filename="program-report.csv"'
        w = csv.writer(resp)
        w.writerow(['Group', 'Students'])
        for r in out:
            w.writerow([r['group'], r['count']])
        return resp
    return Response({'rows': out, 'min_group': MIN_GROUP, 'note': f'Groups smaller than {MIN_GROUP} are hidden so no child can be identified.'})
