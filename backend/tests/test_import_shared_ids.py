"""Two schools whose files use the same student and employee numbers (they are sign-in names, so they must stay unique)."""
import pytest

from services.core.tenants.context import use_tenant
from services.core.tenants.models import TenantMembership
from services.education.academics.models import SchoolClass, Teacher
from services.education.finance.models import Invoice
from services.education.students.models import Student
from tests.conftest import SchoolFactory, UserFactory
from tests.test_imports import URL, _client, csv_file

STAFF = 'Name,Email,Employee number,Manager\nHead Person,head@{d}.test,EMP-001,\nNew Teacher,new@{d}.test,,EMP-001\n'
STUDENTS = 'Name,Class,Student number\nSam Lee,Grade 1,1001\n'
BALANCES = 'Student number,Amount\n1001,150\n'


def _school(code, domain):
    school = SchoolFactory(tenant_code=code)
    admin = UserFactory(email=f'office@{domain}.test')
    TenantMembership.objects.create(user=admin, school=school, role='admin', is_primary=True)
    with use_tenant(school):
        SchoolClass.objects.create(tenant=school, name='Grade 1', code=f'{code}-G1')
    return school, _client(admin)


def _import(client, kind, body):
    res = client.post(f'{URL}/{kind}/import/', {'file': csv_file(body)}, format='multipart').json()
    assert 'added' in res, res
    return res


@pytest.mark.django_db
def test_second_school_can_load_the_same_numbers():
    first, one = _school('AAA', 'one')
    second, two = _school('BBB', 'two')
    for client, domain in ((one, 'one'), (two, 'two')):
        assert _import(client, 'staff', STAFF.format(d=domain))['added'] == 2
        assert _import(client, 'students', STUDENTS)['added'] == 1
        assert _import(client, 'balances', BALANCES)['added'] == 1

    with use_tenant(second):
        # the number another school already has gets this school's code; the second row's manager still resolves
        head = Teacher.objects.get(full_name='Head Person')
        assert head.employee_id == 'BBB-EMP-001'
        assert Teacher.objects.get(full_name='New Teacher').manager == head
        assert Student.objects.get(full_name='Sam Lee').student_id == 'BBB-1001'
        assert Invoice.objects.get().student.student_id == 'BBB-1001'
    with use_tenant(first):
        assert Student.objects.get(full_name='Sam Lee').student_id == '1001'       # the first school's numbers are untouched

    # loading the same file again finds the same people instead of adding them twice
    assert _import(two, 'students', STUDENTS)['added'] == 0
    assert _import(two, 'staff', STAFF.format(d='two'))['added'] == 0
    with use_tenant(second):
        assert Student.objects.count() == 1 and Teacher.objects.count() == 2
