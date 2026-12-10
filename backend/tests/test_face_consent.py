"""Face recognition needs a parent's or guardian's consent per child, and a "no" deletes the stored face (US readiness)."""
import pytest

from services.core.privacy import service as privacy
from services.core.privacy.models import ConsentType
from services.core.tenants.context import use_tenant
from services.education.attendance.models import StudentFaceEncoding
from tests.test_privacy import V, pv  # noqa: F401  (the Hillside School fixture)


@pytest.mark.django_db
def test_the_question_only_exists_once_the_school_turns_face_recognition_on(pv):
    assert not ConsentType.objects.filter(school=pv['s'], key=privacy.FACE_CONSENT_KEY).exists()
    t = privacy.face_consent_type(pv['s'])
    assert t.subject == 'student' and t.is_active and 'attendance' in t.description
    assert privacy.face_consent_type(pv['s']).pk == t.pk                     # asked once, not duplicated
    assert privacy.face_consent(pv['s'], [str(pv['amy'].pk)]) == {str(pv['amy'].pk): None}   # not asked yet = no


@pytest.mark.django_db
def test_a_parent_says_yes_then_no_and_the_stored_face_is_deleted(pv):
    t = privacy.face_consent_type(pv['s'])
    amy = pv['amy']
    with use_tenant(pv['s']):
        StudentFaceEncoding.objects.create(tenant=pv['s'], student=amy, encoding=[0.1] * 128)
    r = pv['parent'].post(f'{V}/consent/', {'type': str(t.pk), 'student': str(amy.pk), 'granted': True}, format='json')
    assert r.status_code == 201 and privacy.face_consent(pv['s'], [str(amy.pk)])[str(amy.pk)] is True
    assert StudentFaceEncoding.objects.filter(student=amy).exists()
    pv['parent'].post(f'{V}/consent/', {'type': str(t.pk), 'student': str(amy.pk), 'granted': False}, format='json')
    assert privacy.face_consent(pv['s'], [str(amy.pk)])[str(amy.pk)] is False
    assert not StudentFaceEncoding.objects.filter(student=amy).exists()


@pytest.mark.django_db
def test_a_parent_cannot_answer_for_another_family(pv):
    t = privacy.face_consent_type(pv['s'])
    r = pv['parent'].post(f'{V}/consent/', {'type': str(t.pk), 'student': str(pv['ben'].pk), 'granted': True}, format='json')
    assert r.status_code == 403 and privacy.face_consent(pv['s'], [str(pv['ben'].pk)])[str(pv['ben'].pk)] is None
