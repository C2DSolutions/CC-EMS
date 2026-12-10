"""OneRoster zip import: classes, teachers and students through the school's own importer."""
import io
import zipfile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from services.education.academics.models import SchoolClass, Teacher
from services.education.students.models import Student
from tests.test_privacy import pv  # noqa: F401  (the Hillside School fixture)

URL = '/api/v1/auth/records/oneroster/import/'

CLASSES = ('sourcedId,status,dateLastModified,title,grades,courseSourcedId,classCode,classType,location,schoolSourcedId,termSourcedIds,subjects,subjectCodes,periods\n'
           'c1,active,2026-08-01,Grade 3 Homeroom,03,,G3H,homeroom,,sch,,,,\n'
           'c2,active,2026-08-01,Algebra,03,,ALG,scheduled,,sch,,,,\n')
USERS = ('sourcedId,status,dateLastModified,enabledUser,orgSourcedIds,role,username,userIds,givenName,familyName,middleName,identifier,email,sms,phone,agentSourcedIds,grades,password\n'
         't1,active,2026-08-01,true,sch,teacher,tmoss,,Tara,Moss,,EMP-77,tara.moss@hillside.test,,555-0100,,,\n'
         't2,active,2026-08-01,true,sch,teacher,noemail,,Noel,Mail,,EMP-78,,,,,,\n'
         's1,active,2026-08-01,true,sch,student,ada,,Ada,Lovelace,,OR-1001,ada@pupils.test,,,,03,\n'
         's2,active,2026-08-01,true,sch,student,alan,,Alan,Turing,,OR-1002,,,,,03,\n'
         's3,active,2026-08-01,true,sch,student,lost,,Lena,Lost,,OR-1003,,,,,03,\n'
         's4,tobedeleted,2026-08-01,true,sch,student,gone,,Gone,Away,,OR-1004,,,,,03,\n'
         'a1,active,2026-08-01,true,sch,administrator,boss,,Ann,Boss,,,,,,,,\n')
ENROLLMENTS = ('sourcedId,status,dateLastModified,classSourcedId,schoolSourcedId,userSourcedId,role,primary,beginDate,endDate\n'
               'e1,active,2026-08-01,c1,sch,s1,student,false,,\n'
               'e2,active,2026-08-01,c1,sch,s2,student,false,,\n'
               'e3,active,2026-08-01,c2,sch,s2,student,false,,\n'
               'e4,active,2026-08-01,c1,sch,t1,teacher,true,,\n')


def _zip(**over):
    files = {'classes.csv': CLASSES, 'users.csv': USERS, 'enrollments.csv': ENROLLMENTS, **over}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        for n, t in files.items():
            if t is not None:
                z.writestr(n, t)
    return SimpleUploadedFile('oneroster.zip', buf.getvalue(), content_type='application/zip')


@pytest.mark.django_db
def test_preview_counts_what_would_come_in_and_what_is_left_out_and_saves_nothing(pv):
    before = Student.objects.count()
    r = pv['office'].post(URL, {'file': _zip()}, format='multipart')
    assert r.status_code == 200, r.content
    d = r.json()
    assert d['committed'] is False and d['counts'] == {'classes': 1, 'teachers': 1, 'students': 2}
    assert d['skipped'] == {'teachers_without_email': 1, 'students_without_class': 1, 'other_roles': 1}     # the deleted row is ignored
    assert any('no email' in w for w in d['warnings']) and 'Parents and guardians' in d['not_read']
    assert Student.objects.count() == before and not SchoolClass.objects.filter(name='Grade 3 Homeroom').exists()


@pytest.mark.django_db
def test_commit_adds_the_class_the_teacher_and_the_students_in_their_homeroom(pv):
    r = pv['office'].post(URL, {'file': _zip(), 'commit': '1'}, format='multipart')
    assert r.status_code == 200, r.content
    res = r.json()['results']
    assert res['classes']['added'] == 1 and res['staff']['added'] == 1 and res['students']['added'] == 2
    cls = SchoolClass.objects.get(name='Grade 3 Homeroom')
    assert set(Student.objects.filter(current_class=cls).values_list('full_name', flat=True)) == {'Ada Lovelace', 'Alan Turing'}
    assert Student.objects.get(full_name='Ada Lovelace').student_id == 'OR-1001'
    assert Teacher.objects.filter(email='tara.moss@hillside.test').exists()


@pytest.mark.django_db
def test_importing_the_same_zip_twice_adds_nothing_new(pv):
    pv['office'].post(URL, {'file': _zip(), 'commit': '1'}, format='multipart')
    again = pv['office'].post(URL, {'file': _zip(), 'commit': '1'}, format='multipart').json()['results']
    assert again['classes']['added'] == 0 and again['staff']['added'] == 0 and again['students']['added'] == 0
    assert Student.objects.filter(full_name='Ada Lovelace').count() == 1


@pytest.mark.django_db
def test_bad_files_are_refused_with_a_reason(pv):
    assert pv['office'].post(URL, {}, format='multipart').status_code == 400
    bad = pv['office'].post(URL, {'file': SimpleUploadedFile('x.zip', b'not a zip')}, format='multipart')
    assert bad.status_code == 400 and 'not a zip' in bad.json()['error']
    nousers = pv['office'].post(URL, {'file': _zip(**{'users.csv': None})}, format='multipart')
    assert nousers.status_code == 400 and 'users.csv' in nousers.json()['error']


@pytest.mark.django_db
def test_only_a_school_administrator_may_import(pv):
    for who in ('teacher', 'parent'):
        assert pv[who].post(URL, {'file': _zip(), 'commit': '1'}, format='multipart').status_code == 403
