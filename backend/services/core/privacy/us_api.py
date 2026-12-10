"""US student privacy API (FERPA, COPPA, state laws). /api/v1/privacy/us/

Administrators set the school's directory information, record disclosures, decide amendment requests and authorise COPPA use.
Families (the parent, or the student once 18) inspect the record, opt out of the directory, ask for corrections and see disclosures.
"""
from __future__ import annotations

import csv
import json

from django.apps import apps
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from services.core.accounts.decorators import get_user_role

from . import subject, us_service as us
from .api import _admin, _audit_privacy, _local, _name, _students
from .us_models import DIRECTORY_FIELDS, AmendmentRequest, DisclosureRecord, StudentPrivacyFlags

BAD = status.HTTP_400_BAD_REQUEST
DENIED = status.HTTP_403_FORBIDDEN


def _student_for_admin(school, pk):
    Student = apps.get_model('education_students', 'Student')
    try:
        return Student.objects.filter(pk=pk).first()
    except Exception:  # a malformed id
        return None


def _amendment(a):
    return {'id': str(a.id), 'student': a.student.full_name, 'student_id': a.student.student_id, 'student_pk': str(a.student_id),
            'record': a.record_description, 'requested_change': a.requested_change, 'status': a.status, 'status_label': a.get_status_display(),
            'due_date': a.due_date.isoformat(), 'overdue': a.overdue, 'decision_note': a.decision_note, 'family_statement': a.family_statement,
            'requester': _name(a.requester), 'created_at': _local(a.created_at), 'decided_at': _local(a.decided_at),
            'hearing_at': _local(a.hearing_at), 'hearing_officer': a.hearing_officer}


def _disclosure(d):
    return {'id': str(d.id), 'student': d.student.full_name, 'student_id': d.student.student_id, 'recipient': d.recipient, 'basis': d.basis,
            'basis_label': d.get_basis_display(), 'records': d.records, 'explanation': d.explanation, 'when': _local(d.disclosed_at),
            'by': _name(d.recorded_by), 'automatic': d.automatic}


# ---- School administrators -------------------------------------------------------------------------------------

@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def school_settings(request):
    """Directory information choices, the annual notice date and the COPPA authorisation, plus the fixed commitments."""
    denied = _admin(request)
    if denied:
        return denied
    school = request.tenant
    cfg = us.settings_for(school)
    if request.method == 'POST':
        d = request.data or {}
        valid = {k for k, _ in DIRECTORY_FIELDS}
        if 'us_state' in d:
            st = str(d['us_state'] or '').upper()
            if st and st not in us.US_STATES:
                return Response({'error': 'Choose a two-letter US state code.'}, status=BAD)
            cfg.us_state = st
        if 'directory_enabled' in d:
            cfg.directory_enabled = bool(d['directory_enabled'])
        if 'directory_fields' in d:
            fields = d['directory_fields']
            if not isinstance(fields, list) or any(f not in valid for f in fields):
                return Response({'error': 'Choose from the listed directory fields.'}, status=BAD)
            cfg.directory_fields = fields
        if d.get('annual_notice_sent'):
            cfg.annual_notice_at = timezone.now()
        told = None
        if d.get('annual_notice_send'):
            cfg.annual_notice_at = timezone.now()
            told = us.tell_all_families(
                f'Annual notice of your rights under FERPA ({request.tenant.name})',
                'You may look at your child\'s education record, ask for a correction, opt out of directory information and see who the record was shared with. '
                'Open Privacy & consent to use these rights. A public page lists the student data the school holds.')
        if 'coppa_contact' in d:
            cfg.coppa_contact = str(d['coppa_contact'] or '')[:255]
        if 'coppa_authorised' in d:
            if d['coppa_authorised']:
                if not (cfg.coppa_contact or str(d.get('coppa_contact') or '').strip()):
                    return Response({'error': 'Name the person a parent can contact about a child\'s data before authorising.'}, status=BAD)
                cfg.coppa_authorised_at = cfg.coppa_authorised_at or timezone.now()
                cfg.coppa_authorised_by = request.user
            else:
                cfg.coppa_authorised_at = None
                cfg.coppa_authorised_by = None
        if cfg.directory_enabled and not cfg.directory_fields:
            return Response({'error': 'Choose at least one directory field, or turn directory information off.'}, status=BAD)
        cfg.save()
    return Response({
        'notice_sent_to': told if request.method == 'POST' else None,
        'school_code': school.tenant_code, 'us_state': cfg.us_state, 'states': us.US_STATES, 'face_banned': cfg.us_state in us.FACE_BANNED_STATES,
        'face_needs_written_consent': cfg.us_state in us.FACE_CONSENT_LAW_STATES,
        'directory_enabled': cfg.directory_enabled, 'directory_fields': cfg.directory_fields,
        'fields': [{'key': k, 'label': v} for k, v in DIRECTORY_FIELDS],
        'annual_notice_at': _local(cfg.annual_notice_at), 'coppa_authorised': cfg.coppa_authorised,
        'coppa_authorised_at': _local(cfg.coppa_authorised_at), 'coppa_contact': cfg.coppa_contact,
        'commitments': us.COMMITMENTS, 'opted_out': len(us.opted_out_ids(school)),
        'ppra_topics': [{'key': k, 'label': v} for k, v in us.PPRA_TOPICS],
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def directory(request):
    """The directory list as it may be released: only the chosen fields, nobody who opted out. ``?export=csv`` downloads it."""
    denied = _admin(request)
    if denied:
        return denied
    fields, rows = us.directory_rows(request.tenant)
    labels = dict(DIRECTORY_FIELDS)
    if request.GET.get('export') == 'csv':
        resp = HttpResponse(content_type='text/csv')
        resp['Content-Disposition'] = 'attachment; filename="directory.csv"'
        w = csv.writer(resp)
        w.writerow([labels[f] for f in fields])
        for r in rows:
            w.writerow([r[f] for f in fields])
        return resp
    return Response({'fields': [{'key': f, 'label': labels[f]} for f in fields], 'rows': rows, 'enabled': bool(fields)})


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def students(request):
    """Each student's directory opt-out and, for students 18 or older, who holds the rights. POST changes one student's flags."""
    denied = _admin(request)
    if denied:
        return denied
    school = request.tenant
    Student = apps.get_model('education_students', 'Student')
    if request.method == 'POST':
        d = request.data or {}
        s = _student_for_admin(school, d.get('student'))
        if s is None:
            return Response({'error': 'Student not found.'}, status=status.HTTP_404_NOT_FOUND)
        f, _ = StudentPrivacyFlags.objects.get_or_create(student=s, defaults={'school': school})
        if 'directory_opt_out' in d:
            f.directory_opt_out = bool(d['directory_opt_out'])
        if 'parent_keeps_rights' in d:
            f.parent_keeps_rights = bool(d['parent_keeps_rights'])
        f.updated_by = request.user
        f.save()
    flags = {x.student_id: x for x in StudentPrivacyFlags.objects.filter(school=school)}
    q = (request.GET.get('q') or '').strip().lower()
    out = []
    for s in Student.objects.filter(is_active=True).order_by('full_name'):
        if q and q not in s.full_name.lower() and q not in s.student_id.lower():
            continue
        f = flags.get(s.pk)
        age = us.age_of(s)
        out.append({'id': str(s.pk), 'student_id': s.student_id, 'name': s.full_name, 'age': age,
                    'directory_opt_out': bool(f and f.directory_opt_out), 'parent_keeps_rights': bool(f and f.parent_keeps_rights),
                    'rights_holder': us.rights_holder(s)})
    only = request.GET.get('only')
    if only == 'opted_out':
        out = [r for r in out if r['directory_opt_out']]
    elif only == 'adult':
        out = [r for r in out if r['age'] is not None and r['age'] >= us.ELIGIBLE_AGE]
    return Response({'students': out[:500], 'total': len(out)})


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def disclosures(request):
    """The FERPA disclosure log. POST adds an entry for a release to someone outside the school."""
    denied = _admin(request)
    if denied:
        return denied
    school = request.tenant
    if request.method == 'POST':
        d = request.data or {}
        s = _student_for_admin(school, d.get('student'))
        if s is None:
            return Response({'error': 'Choose the student.'}, status=BAD)
        recipient, records = str(d.get('recipient') or '').strip(), str(d.get('records') or '').strip()
        if not recipient or not records or d.get('basis') not in dict(DisclosureRecord.BASES):
            return Response({'error': 'Say who received it, which records, and the legal basis.'}, status=BAD)
        if d['basis'] == 'other' and not str(d.get('explanation') or '').strip():
            return Response({'error': 'Explain the basis when you choose "Other".'}, status=BAD)
        rec = us.log_disclosure(school, s, recipient=recipient, basis=d['basis'], records=records, explanation=str(d.get('explanation') or ''),
                                by=request.user)
        return Response({'disclosure': _disclosure(rec)}, status=status.HTTP_201_CREATED)
    qs = DisclosureRecord.objects.filter(school=school).select_related('student', 'recorded_by')
    if request.GET.get('student'):
        qs = qs.filter(student_id=request.GET['student'])
    return Response({'disclosures': [_disclosure(x) for x in qs[:500]], 'bases': [{'key': k, 'label': v} for k, v in DisclosureRecord.BASES]})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def amendments(request):
    denied = _admin(request)
    if denied:
        return denied
    qs = AmendmentRequest.objects.filter(school=request.tenant).select_related('student', 'requester')
    return Response({'requests': [_amendment(a) for a in qs[:500]], 'open': qs.filter(status='open').count(),
                     'overdue': sum(1 for a in qs.filter(status='open') if a.overdue)})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def amendment_decide(request, pk):
    """Amend the record or deny the request. A denial needs a reason; the family is then told it may ask for a hearing."""
    denied = _admin(request)
    if denied:
        return denied
    a = AmendmentRequest.objects.filter(school=request.tenant, pk=pk).select_related('student', 'requester').first()
    if a is None:
        return Response({'error': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
    d = request.data or {}
    decision, note = d.get('decision'), str(d.get('note') or '').strip()
    if decision not in ('amended', 'denied', 'closed'):
        return Response({'error': 'Choose amended, denied or closed.'}, status=BAD)
    if decision in ('amended', 'denied') and len(note) < 5:
        return Response({'error': 'Say what was changed, or why the request was denied.'}, status=BAD)
    a.status, a.decision_note, a.decided_by, a.decided_at = decision, note, request.user, timezone.now()
    a.save()
    if decision in ('amended', 'denied'):
        words = ('The school has amended the record.' if decision == 'amended' else
                 'The school did not amend the record. You may ask for a hearing and add a statement that stays with the record.')
        us.tell(a.requester, f'Your request about {a.student.full_name}\'s record', f'{words} Reason: {note}')
    return Response({'request': _amendment(a)})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def amendment_hearing(request, pk):
    """Set the date of the hearing and who conducts it. The family is told. The hearing official must have no direct interest in the outcome."""
    from django.utils.dateparse import parse_datetime

    denied = _admin(request)
    if denied:
        return denied
    a = AmendmentRequest.objects.filter(school=request.tenant, pk=pk).select_related('student', 'requester').first()
    if a is None:
        return Response({'error': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
    if a.status != 'hearing':
        return Response({'error': 'The family has not asked for a hearing on this request.'}, status=BAD)
    d = request.data or {}
    when, officer = parse_datetime(str(d.get('when') or '')), str(d.get('officer') or '').strip()
    if when is None or not officer:
        return Response({'error': 'Give the date and time, and the name of the official who will hear it.'}, status=BAD)
    if timezone.is_naive(when):
        when = timezone.make_aware(when)
    if when <= timezone.now():
        return Response({'error': 'The hearing must be in the future.'}, status=BAD)
    a.hearing_at, a.hearing_officer = when, officer[:255]
    a.save(update_fields=['hearing_at', 'hearing_officer'])
    us.tell(a.requester, f'Hearing about {a.student.full_name}\'s record',
            f'Your hearing is on {timezone.localtime(when):%d %b %Y at %H:%M}, with {officer}. You may bring a person of your choice.')
    return Response({'request': _amendment(a)})


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def coppa_report(request):
    """Students under 13, whether the school has authorised collection, and what is collected (a COPPA review sheet)."""
    denied = _admin(request)
    if denied:
        return denied
    cfg = us.settings_for(request.tenant)
    kids = us.under_13(request.tenant)
    return Response({
        'authorised': cfg.coppa_authorised, 'authorised_at': _local(cfg.coppa_authorised_at), 'contact': cfg.coppa_contact,
        'count': len(kids),
        'students': [{'id': str(s.pk), 'student_id': s.student_id, 'name': s.full_name, 'age': a, 'class': s.current_class.name if s.current_class_id else ''}
                     for s, a in kids[:500]],
        'collected': ['Name, date of birth and class', 'Attendance, marks and behaviour notes', 'Parent and guardian contact details',
                      'Health notes the family gives the school', 'Use of the AI assistant (only if the school allows it)'],
        'blocked_without_authorisation': ['The AI assistant for student sign-ins'],
        'retention': 'Set by the school under Settings > Security > Retention. A parent can ask to see or delete a child\'s data at any time.',
    })


# ---- Families --------------------------------------------------------------------------------------------------

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my(request):
    """For each child the family may see: who holds the rights, the directory choice, amendment requests and who received the record."""
    school = getattr(request, 'tenant', None)
    if school is None:
        return Response({'children': []})
    cfg = us.settings_for(school)
    out = []
    for s in _students(request.user):
        f = us.flags_for(s)
        holder = us.rights_holder(s)
        out.append({
            'id': str(s.pk), 'name': s.full_name, 'student_id': s.student_id, 'age': us.age_of(s), 'rights_holder': holder,
            'you_hold_rights': get_user_role(request.user) == holder,
            'directory_opt_out': bool(f and f.directory_opt_out),
            'amendments': [_amendment(a) for a in AmendmentRequest.objects.filter(student=s).select_related('student', 'requester')],
            'disclosures': [_disclosure(x) for x in DisclosureRecord.objects.filter(student=s).select_related('student', 'recorded_by')[:100]],
        })
    return Response({
        'children': out, 'directory_enabled': cfg.directory_enabled,
        'directory_fields': [dict(DIRECTORY_FIELDS)[k] for k in us.directory_fields(school)],
        'annual_notice_at': _local(cfg.annual_notice_at), 'amendment_days': AmendmentRequest.RESPONSE_DAYS,
        'coppa_contact': cfg.coppa_contact, 'commitments': us.COMMITMENTS,
    })


def _owned(request, pk):
    """(student, error response). The student must be the caller's own child (or self) and the caller must hold the FERPA rights now."""
    s = _students(request.user).filter(pk=pk).first()
    if s is None:
        return None, Response({'error': 'You can only act for yourself or your own children.'}, status=DENIED)
    if not us.may_exercise(request.user, s):
        who = 'the student, now that they are 18,' if us.rights_holder(s) == 'student' else 'the parent'
        return None, Response({'error': f'Under FERPA these rights belong to {who}. Please ask them, or ask the school office.'}, status=DENIED)
    return s, None


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def my_directory_choice(request):
    s, err = _owned(request, (request.data or {}).get('student'))
    if err:
        return err
    f, _ = StudentPrivacyFlags.objects.get_or_create(student=s, defaults={'school': request.tenant})
    f.directory_opt_out = bool((request.data or {}).get('opt_out'))
    f.updated_by = request.user
    f.save()
    return Response({'directory_opt_out': f.directory_opt_out})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def my_amendment(request):
    """Ask the school to change a record. Or, on a denied request, ask for a hearing or add a statement of disagreement."""
    d = request.data or {}
    if d.get('request'):
        a = AmendmentRequest.objects.filter(pk=d['request'], school=request.tenant).select_related('student', 'requester').first()
        if a is None:
            return Response({'error': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
        s, err = _owned(request, a.student_id)
        if err:
            return err
        if a.status != 'denied' and a.status != 'hearing':
            return Response({'error': 'Only a denied request can be taken further.'}, status=BAD)
        if d.get('hearing'):
            a.status = 'hearing'
        statement = str(d.get('statement') or '').strip()
        if statement:
            a.family_statement = statement[:4000]
        a.save()
        return Response({'request': _amendment(a)})
    s, err = _owned(request, d.get('student'))
    if err:
        return err
    record, change = str(d.get('record') or '').strip(), str(d.get('change') or '').strip()
    if not record or len(change) < 5:
        return Response({'error': 'Say which record, and what should change.'}, status=BAD)
    a = AmendmentRequest.objects.create(school=request.tenant, student=s, requester=request.user, record_description=record[:300],
                                        requested_change=change[:4000])
    return Response({'request': _amendment(a), 'message': f'Request received. The school will answer by {a.due_date:%d %b %Y}.'},
                    status=status.HTTP_201_CREATED)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_record(request, pk):
    """The right to inspect: a copy of the whole education record as a JSON file. The family's own download is logged."""
    s, err = _owned(request, pk)
    if err:
        return err
    data = subject.export_student(s)
    _audit_privacy(request, 'export', s, {'tables': len(data['tables']), 'by': 'family inspection'})
    resp = HttpResponse(json.dumps(data, indent=2, ensure_ascii=False), content_type='application/json')
    resp['Content-Disposition'] = f'attachment; filename="education-record-{s.student_id}.json"'
    return resp


# ---- Public transparency page (state student-privacy laws) ----------------------------------------------------------

# What the product holds, by category. Written from the models, so a school can publish it as its list of student data (Illinois SOPPA).
DATA_INVENTORY = [
    ('Identity and enrollment', 'Name, student ID, date of birth, gender, class, admission date, previous school', 'Run the school and its records'),
    ('Contact and family', 'Parent and guardian names, phone numbers, email, home address, household links', 'Reach families; show the right child to the right parent'),
    ('Attendance', 'Daily and period attendance, absence reasons, late arrivals', 'Attendance records and alerts to families'),
    ('Academic', 'Classes, subjects, timetable, marks, exam results, homework, report cards', 'Teaching, grading and reporting'),
    ('Behaviour and support', 'Behaviour notes, learning support and counselling notes, interventions', 'Student support'),
    ('Health', 'Allergies, medical conditions, nurse visits, emergency contacts', 'Student safety'),
    ('Fees and payments', 'Invoices, payments and receipts (card details are held by the payment provider, not the school system)', 'Collect school fees'),
    ('Messages and notices', 'Messages sent to families and delivery records', 'Communicate with families'),
    ('AI features (only if the school turns them on)', 'Questions typed to the assistant and risk flags; contact details, SSN, birth date and health details are masked before text reaches an AI provider', 'Help staff; never decides alone'),
    ('Face recognition (only if allowed and the family agrees)', 'A face template for attendance, deleted when consent is withdrawn', 'Attendance'),
    ('Sign-in and security', 'Account email, sign-in history, audit log of who viewed or changed records', 'Keep records safe and accountable'),
]

PARENTS_BILL_OF_RIGHTS = [
    'A student\'s personally identifiable information cannot be sold or released for any commercial or marketing purpose.',
    'Parents have the right to inspect and review the complete contents of their child\'s education record.',
    'State and federal laws protect the confidentiality of personally identifiable information, and safeguards such as encryption, firewalls and password protection must be in place when it is stored or transferred.',
    'Parents have the right to complaints about possible breaches and unauthorized disclosures of student data, and to have them addressed. Complaints go to the school first; New York families may also write to the State Education Department\'s Chief Privacy Officer.',
    'A complete list of all student data elements collected is available to the public (below).',
    'Parents have the right to be notified if a breach or unauthorized release of their child\'s data occurs.',
]


@api_view(['GET'])
@permission_classes([AllowAny])
@authentication_classes([])
def public_notice(request, code):
    """What student data a school holds, who handles it, and what families may do. Public, no sign-in. Written for parents, state auditors
    and the New York 'Parents' Bill of Rights' and Illinois SOPPA publication duties."""
    from services.core.tenants.models import School

    from .models import DataHandlingEntry, SubProcessor

    school = School.objects.filter(tenant_code__iexact=code, is_active=True).first()
    if school is None:
        return Response({'error': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
    cfg = us.settings_for(school)
    return Response({
        'school': school.name, 'state': cfg.us_state, 'commitments': us.COMMITMENTS,
        'directory': {'enabled': cfg.directory_enabled, 'fields': [dict(DIRECTORY_FIELDS)[k] for k in us.directory_fields(school)]},
        'inventory': [{'category': c, 'data': d, 'purpose': p} for c, d, p in DATA_INVENTORY],
        'school_register': [{'name': e.name, 'data': e.data_items, 'purpose': e.purpose, 'retention': e.retention, 'shared_with': e.shared_with}
                            for e in DataHandlingEntry.objects.filter(school=school, is_active=True)],
        'service_providers': [{'name': p.name, 'purpose': p.purpose, 'data': p.data, 'location': p.location, 'optional': p.optional} for p in SubProcessor.objects.all()],
        'parents_bill_of_rights': PARENTS_BILL_OF_RIGHTS if cfg.us_state in ('NY', '') else [],
        'rights': ['Look at your child\'s education record (FERPA)', 'Ask for a correction, and a hearing if it is refused (FERPA)',
                   'Opt out of directory information (FERPA)', 'See who the record was shared with (FERPA)',
                   'Ask to see or delete a child\'s data if the child is under 13 (COPPA)', 'Opt your child out of surveys on protected topics (PPRA)'],
        'contact': cfg.coppa_contact, 'updated': _local(cfg.updated_at),
    })


# State deadlines vary and change, so only two common ones are stated, with the reminder to confirm with counsel.
BREACH_RULES = [
    {'state': 'NY', 'rule': 'Education Law 2-d', 'detail': 'A vendor tells the school within 7 days of discovery. The school tells affected parents within 60 days of discovery.'},
    {'state': 'IL', 'rule': 'SOPPA', 'detail': 'An operator tells the school as soon as practicable and no later than 30 days. The school tells affected parents within 30 days of confirming the breach.'},
]


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def breach_template(request):
    """A plain-language breach notice for families, filled in with the school's name and contact, and the rules we know about for its state."""
    denied = _admin(request)
    if denied:
        return denied
    school = request.tenant
    cfg = us.settings_for(school)
    contact = cfg.coppa_contact or '[school privacy contact]'
    text = (
        f"Subject: Notice about a security incident involving student information at {school.name}\n\n"
        "Dear parent or guardian,\n\n"
        "We are writing to tell you about a security incident that may have involved your child's information.\n\n"
        "What happened: [what happened and the date it was discovered]\n"
        "What information was involved: [for example, names, class, contact details]\n"
        "What we are doing: [steps taken to stop the incident and protect information]\n"
        "What you can do: [for example, watch for unusual messages and report them to us]\n\n"
        f"If you have questions, please contact {contact}.\n\n"
        f"Sincerely,\n{school.name}\n")
    return Response({'template': text, 'state': cfg.us_state, 'rules': [r for r in BREACH_RULES if not cfg.us_state or r['state'] == cfg.us_state],
                     'all_rules': BREACH_RULES,
                     'note': 'Deadlines differ by state and change. Confirm the exact deadline and who must be told with your lawyer before sending.'})
