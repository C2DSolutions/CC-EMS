"""Give files uploaded before StoredFile.tenant their school. A file whose school cannot be told stays unassigned (platform owner only)."""
from django.db import migrations


def _uploader_schools(apps, user):
    """Every school the uploader belongs to."""
    Membership = apps.get_model('core_tenants', 'TenantMembership')
    Student = apps.get_model('education_students', 'Student')
    Teacher = apps.get_model('education_academics', 'Teacher')
    found = set(Membership.objects.filter(user_id=user.pk).values_list('school_id', flat=True))
    if user.email:
        found |= set(Student.objects.filter(email__iexact=user.email).values_list('tenant_id', flat=True))
        found |= set(Teacher.objects.filter(email__iexact=user.email).values_list('tenant_id', flat=True))
    found |= set(Student.objects.filter(parents__user_id=user.pk).values_list('tenant_id', flat=True))
    found.discard(None)
    return found


def _school_of(apps, record):
    related = {'education_students.Student': ('education_students', 'Student', 'tenant_id'),
               'education_finance.Invoice': ('education_finance', 'Invoice', 'student__tenant_id')}.get(record.related_model)
    if related and record.related_id:
        app, name, path = related
        school_id = apps.get_model(app, name).objects.filter(pk=record.related_id).values_list(path, flat=True).first()
        if school_id:
            return school_id
    if record.uploaded_by_id:
        found = _uploader_schools(apps, record.uploaded_by)
        return found.pop() if len(found) == 1 else None
    # No uploader (made by the system): the school named in the storage path.
    School = apps.get_model('core_tenants', 'School')
    code = record.tenant_code
    if code.lower() == 'default':      # what the old code wrote when it did not know the school
        return None
    return (School.objects.filter(subdomain__iexact=code).values_list('pk', flat=True).first()
            or School.objects.filter(tenant_code__iexact=code).values_list('pk', flat=True).first())


def assign(apps, schema_editor):
    StoredFile = apps.get_model('core_storage', 'StoredFile')
    for record in StoredFile.objects.filter(tenant__isnull=True).iterator():
        school_id = _school_of(apps, record)
        if school_id:
            StoredFile.objects.filter(pk=record.pk).update(tenant_id=school_id)


class Migration(migrations.Migration):

    dependencies = [
        ('core_storage', '0002_storedfile_tenant'),
        ('core_tenants', '0003_assign_unowned_rows'),
        ('core_accounts', '0007_us_defaults'),
        ('education_students', '0017_student_program_info'),
        ('education_academics', '0032_mext_standards'),
        ('education_finance', '0016_us_defaults'),
    ]

    operations = [migrations.RunPython(assign, migrations.RunPython.noop)]
