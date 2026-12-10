"""US student-privacy records: FERPA (directory information, disclosure log, amendment requests) and COPPA (school authorisation).

Explicit school fields, like the rest of the privacy app. Imported by ``models.py`` so Django finds them.
"""
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

# What a school may list as "directory information" (34 CFR 99.3). Each maps to a Student field the code can read.
DIRECTORY_FIELDS = [
    ('name', 'Name'),
    ('grade_level', 'Grade level and class'),
    ('email', 'Email address'),
    ('phone', 'Phone number'),
    ('address', 'Home address'),
    ('date_of_birth', 'Date of birth'),
    ('enrollment_status', 'Enrollment status'),
]


class USPrivacySettings(models.Model):
    """One row per school: what counts as directory information, and the school's COPPA authorisation."""
    school = models.OneToOneField('core_tenants.School', on_delete=models.CASCADE, related_name='us_privacy')
    us_state = models.CharField(max_length=2, blank=True, help_text='Two-letter US state the school is in; state student-privacy rules depend on it')
    directory_enabled = models.BooleanField(default=False, help_text='The school discloses directory information at all')
    directory_fields = models.JSONField(default=list, blank=True)
    annual_notice_at = models.DateTimeField(null=True, blank=True, help_text='When the annual FERPA notice was last published to families')
    coppa_authorised_at = models.DateTimeField(null=True, blank=True)
    coppa_authorised_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    coppa_contact = models.CharField(max_length=255, blank=True, help_text='Who a parent contacts to review or delete a child\'s data')
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def coppa_authorised(self):
        return self.coppa_authorised_at is not None


class StudentPrivacyFlags(models.Model):
    """Per student: the directory-information opt-out, and whether a parent keeps FERPA rights after the student turns 18."""
    school = models.ForeignKey('core_tenants.School', on_delete=models.CASCADE, related_name='student_privacy_flags')
    student = models.OneToOneField('education_students.Student', on_delete=models.CASCADE, related_name='privacy_flags')
    directory_opt_out = models.BooleanField(default=False)
    parent_keeps_rights = models.BooleanField(default=False, help_text='A student 18 or older who is still a dependent: the parent keeps the FERPA rights')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)


class DisclosureRecord(models.Model):
    """The record of disclosures that FERPA (34 CFR 99.32) requires: who got a student's record, why, and on what legal ground."""
    BASES = [
        ('transfer', 'Another school the student is enrolling in'),
        ('audit', 'Audit or evaluation by an authorised representative'),
        ('financial_aid', 'Financial aid'),
        ('study', 'Study for the school'),
        ('health_safety', 'Health or safety emergency'),
        ('court_order', 'Court order or subpoena'),
        ('juvenile', 'Juvenile justice system'),
        ('consent', 'Written consent of the parent or eligible student'),
        ('contractor', 'Service provider acting as a school official'),
        ('other', 'Other (explain)'),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey('core_tenants.School', on_delete=models.CASCADE, related_name='disclosure_records')
    student = models.ForeignKey('education_students.Student', on_delete=models.CASCADE, related_name='disclosure_records')
    recipient = models.CharField(max_length=255)
    basis = models.CharField(max_length=14, choices=BASES)
    records = models.CharField(max_length=500, help_text='Which records or fields were released')
    explanation = models.TextField(blank=True)
    disclosed_at = models.DateTimeField(default=timezone.now)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    automatic = models.BooleanField(default=False, help_text='Written by the system when a roster or directory was exported')

    class Meta:
        ordering = ['-disclosed_at']


class AmendmentRequest(models.Model):
    """A request to amend a record believed to be inaccurate or misleading (34 CFR 99.20 to 99.22). The school decides within 45 days."""
    STATUSES = [('open', 'Received'), ('amended', 'Amended'), ('denied', 'Denied'), ('hearing', 'Hearing requested'), ('closed', 'Closed')]
    RESPONSE_DAYS = 45

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey('core_tenants.School', on_delete=models.CASCADE, related_name='amendment_requests')
    student = models.ForeignKey('education_students.Student', on_delete=models.CASCADE, related_name='amendment_requests')
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='amendment_requests')
    record_description = models.CharField(max_length=300, help_text='Which record or entry')
    requested_change = models.TextField()
    status = models.CharField(max_length=10, choices=STATUSES, default='open')
    due_date = models.DateField()
    decision_note = models.TextField(blank=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='+')
    decided_at = models.DateTimeField(null=True, blank=True)
    family_statement = models.TextField(blank=True, help_text='Statement of disagreement the parent adds; kept with the record')
    hearing_at = models.DateTimeField(null=True, blank=True, help_text='When the hearing is held (99.22)')
    hearing_officer = models.CharField(max_length=255, blank=True, help_text='An official with no direct interest in the outcome')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['status', 'due_date']

    def save(self, *args, **kwargs):
        if not self.due_date:
            self.due_date = timezone.localdate() + timedelta(days=self.RESPONSE_DAYS)
        super().save(*args, **kwargs)

    @property
    def overdue(self):
        return self.status == 'open' and self.due_date < timezone.localdate()
