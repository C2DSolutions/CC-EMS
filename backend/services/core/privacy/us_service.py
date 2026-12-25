"""US student-privacy rules in one place: who holds FERPA rights, directory information, the disclosure log and COPPA's age check."""
from __future__ import annotations

from datetime import date

from django.apps import apps
from django.utils import timezone

from services.core.accounts.decorators import get_user_role

from .us_models import DIRECTORY_FIELDS, DisclosureRecord, StudentPrivacyFlags, USPrivacySettings

ELIGIBLE_AGE = 18      # FERPA rights pass from the parent to the student
COPPA_AGE = 13

# Plain statements shown to schools and families. They describe what the product does, not a legal status.
COMMITMENTS = [
    'Student information is used only to run the school\'s own services for that school.',
    'No student information is sold, rented or used for advertising, and no profile of a student is built for anything but the school\'s purposes.',
    'Student information is not shared with anyone outside the school\'s service providers listed on the sub-processor page.',
    'On a school\'s request, or when its contract ends, its student data is exported and deleted.',
    'The school stays in control: it decides what directory information is released, who can see records, and how long records are kept.',
]

US_STATES = ['AL', 'AK', 'AZ', 'AR', 'CA', 'CO', 'CT', 'DE', 'DC', 'FL', 'GA', 'HI', 'ID', 'IL', 'IN', 'IA', 'KS', 'KY', 'LA', 'ME', 'MD', 'MA', 'MI',
             'MN', 'MS', 'MO', 'MT', 'NE', 'NV', 'NH', 'NJ', 'NM', 'NY', 'NC', 'ND', 'OH', 'OK', 'OR', 'PA', 'RI', 'SC', 'SD', 'TN', 'TX', 'UT', 'VT',
             'VA', 'WA', 'WV', 'WI', 'WY']
FACE_BANNED_STATES = {'NY'}                 # New York bans facial recognition in schools (Education Law 2-d, 2023)
FACE_CONSENT_LAW_STATES = {'IL', 'TX', 'WA'}   # biometric-privacy laws: written consent and a retention rule are required

PPRA_TOPICS = [
    ('political', 'Political affiliations or beliefs of the student or parents'),
    ('mental', 'Mental or psychological problems of the student or family'),
    ('sex', 'Sex behavior or attitudes'),
    ('illegal', 'Illegal, anti-social, self-incriminating or demeaning behavior'),
    ('appraisals', 'Critical appraisals of close family relationships'),
    ('privileged', 'Legally recognised privileged relationships (lawyers, doctors, clergy)'),
    ('religion', 'Religious practices, affiliations or beliefs'),
    ('income', 'Income (other than to decide eligibility for a program)'),
]


def age_of(student, on: date | None = None):
    dob = getattr(student, 'date_of_birth', None)
    if not dob:
        return None
    on = on or timezone.localdate()
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


def settings_for(school) -> USPrivacySettings:
    obj, _ = USPrivacySettings.objects.get_or_create(school=school)
    return obj


def flags_for(student) -> StudentPrivacyFlags | None:
    return StudentPrivacyFlags.objects.filter(student=student).first()


def rights_holder(student) -> str:
    """'student' once the student is 18 or older (unless the school recorded a dependent student whose parent keeps the rights); else 'parent'."""
    age = age_of(student)
    flags = flags_for(student)
    if age is not None and age >= ELIGIBLE_AGE and not (flags and flags.parent_keeps_rights):
        return 'student'
    return 'parent'


def may_exercise(user, student) -> bool:
    """Whether this signed-in family member holds the FERPA rights for this student right now."""
    return get_user_role(user) == rights_holder(student)


def directory_fields(school) -> list[str]:
    cfg = settings_for(school)
    valid = {k for k, _ in DIRECTORY_FIELDS}
    return [f for f in (cfg.directory_fields or []) if f in valid] if cfg.directory_enabled else []


def opted_out_ids(school) -> set:
    return set(StudentPrivacyFlags.objects.filter(school=school, directory_opt_out=True).values_list('student_id', flat=True))


def directory_rows(school) -> tuple[list[str], list[dict]]:
    """The released fields and one row per student who has not opted out. Nothing outside the chosen fields is ever included."""
    fields = directory_fields(school)
    if not fields:
        return [], []
    out_ids = opted_out_ids(school)
    Student = apps.get_model('education_students', 'Student')
    rows = []
    for s in Student.objects.filter(is_active=True).select_related('current_class').order_by('full_name'):
        if s.pk in out_ids:
            continue
        row = {}
        for f in fields:
            if f == 'name':
                row[f] = s.full_name
            elif f == 'grade_level':
                row[f] = s.current_class.name if s.current_class_id else ''
            elif f in ('email', 'phone', 'address'):
                row[f] = getattr(s, f, '') or ''
            elif f == 'date_of_birth':
                row[f] = s.date_of_birth.isoformat() if s.date_of_birth else ''
            elif f == 'enrollment_status':
                row[f] = 'enrolled'
        rows.append(row)
    return fields, rows


def log_disclosure(school, student, *, recipient, basis, records, explanation='', by=None, automatic=False) -> DisclosureRecord:
    return DisclosureRecord.objects.create(school=school, student=student, recipient=recipient[:255], basis=basis, records=records[:500],
                                           explanation=explanation, recorded_by=by, automatic=automatic)


def log_bulk_disclosure(school, students, **kw) -> int:
    n = 0
    for s in students:
        log_disclosure(school, s, **kw)
        n += 1
    return n


def under_13(school):
    """Active students younger than 13 today, with their age."""
    Student = apps.get_model('education_students', 'Student')
    out = []
    for s in Student.objects.filter(is_active=True).exclude(date_of_birth=None).select_related('current_class'):
        a = age_of(s)
        if a is not None and a < COPPA_AGE:
            out.append((s, a))
    return out


def coppa_blocks(user, school) -> bool:
    """True when a signed-in student under 13 must not use optional services because the school has not authorised collection."""
    if get_user_role(user) != 'student' or school is None:
        return False
    if settings_for(school).coppa_authorised:
        return False
    Student = apps.get_model('education_students', 'Student')
    s = Student.objects.filter(email=user.email).first()
    a = age_of(s) if s else None
    return a is not None and a < COPPA_AGE


def face_blocked(school) -> str:
    """A reason when face recognition may not be turned on at this school; '' when it may."""
    state = settings_for(school).us_state
    if state in FACE_BANNED_STATES:
        return 'New York does not allow facial recognition in schools, so it cannot be turned on for a school in New York.'
    return ''


def tell(user, title, message):
    """An in-app notice to one person (best effort: never blocks the action that caused it)."""
    from services.core.user_notifications.utils import create_user_notification

    return create_user_notification(user, title, message, 'system') if user else None


def tell_family(student, title, message) -> int:
    """A notice to the student's parent logins. Returns how many were told."""
    n = 0
    for profile in student.parents.select_related('user'):
        if tell(profile.user, title, message):
            n += 1
    return n


def tell_all_families(title, message) -> int:
    """A notice to every parent login at the current school (the annual FERPA notice)."""
    ParentProfile = apps.get_model('core_accounts', 'ParentProfile')
    n = 0
    for p in ParentProfile.objects.filter(linked_students__isnull=False).select_related('user').distinct():
        if tell(p.user, title, message):
            n += 1
    return n


def student_login_blocked(student, school) -> bool:
    """COPPA: a student under 13 gets no sign-in of their own until the school has authorised educational collection."""
    if school is None:      # a record attached to no school has no school to authorise it (and no settings to read)
        return False
    a = age_of(student)
    return a is not None and a < COPPA_AGE and not settings_for(school).coppa_authorised
