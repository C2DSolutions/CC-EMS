"""Who may open a school's files, and that being an administrator of one school gives nothing in another."""
import pytest
from django.contrib.auth import get_user_model

from services.core.accounts.decorators import get_user_role
from services.core.storage.models import StoredFile
from services.core.storage.permissions import can_access_file
from services.core.tenants.context import clear_current_tenant, set_current_tenant
from services.core.tenants.models import School, TenantMembership

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _no_school_left_behind():
    yield
    clear_current_tenant()


def _school(code):
    return School.objects.create(tenant_code=code, name=code, subdomain=code.lower(), is_active=True)


def _person(email, *memberships):
    user = get_user_model().objects.create_user(email=email, password='x-Long-Pass-9182', full_name=email)
    for school, role in memberships:
        TenantMembership.objects.create(user=user, school=school, role=role)
    return user


def test_admin_of_another_school_is_not_admin_here():
    one, two = _school('ONE'), _school('TWO')
    person = _person('both@x.test', (one, 'admin'), (two, 'staff'))
    set_current_tenant(one)
    assert get_user_role(person) == 'admin'
    set_current_tenant(two)
    assert get_user_role(person) == 'staff'


@pytest.mark.parametrize('role, allowed', [('admin', True), ('accountant', True), ('staff', False), ('teacher', False)])
def test_who_opens_somebody_elses_file(role, allowed):
    school = _school('ONE')
    owner = _person('owner@x.test', (school, 'staff'))
    other = _person('other@x.test', (school, role))
    set_current_tenant(school)
    stored = StoredFile.objects.create(tenant_code='one', storage_key='tenant/one/uploads/a.pdf', bucket_type='media',
                                       original_name='a.pdf', uploaded_by=owner)
    assert can_access_file(other, stored) is allowed
    assert can_access_file(owner, stored)
