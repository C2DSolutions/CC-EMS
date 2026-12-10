"""FERPA (directory information, disclosure log, amendments, rights at 18, inspection) and COPPA (school authorisation)."""
from datetime import date, timedelta

import pytest
from django.utils import timezone

from services.core.privacy import us_service as us
from services.core.privacy.models import AmendmentRequest, DisclosureRecord, StudentPrivacyFlags
from services.core.tenants.models import TenantMembership
from tests.conftest import UserFactory
from tests.test_privacy import V, _client, pv  # noqa: F401  (the Hillside School fixture)

U = f'{V}/us'


def _born(student, years, extra_days=0):
    t = timezone.localdate()
    student.date_of_birth = date(t.year - years, t.month, min(t.day, 28)) - timedelta(days=extra_days)
    student.save()


def _student_login(pv, student):
    u = UserFactory(email=f'{student.student_id.lower()}@pupils.test')
    student.email = u.email
    student.save()
    TenantMembership.objects.create(user=u, school=pv['s'], role='student')
    return _client(u)


@pytest.mark.django_db
def test_directory_is_off_until_the_school_chooses_fields_and_never_lists_an_opt_out(pv):
    assert pv['office'].get(f'{U}/directory/').json() == {'fields': [], 'rows': [], 'enabled': False}
    bad = pv['office'].post(f'{U}/settings/', {'directory_enabled': True}, format='json')
    assert bad.status_code == 400                                        # on with nothing chosen
    assert pv['office'].post(f'{U}/settings/', {'directory_enabled': True, 'directory_fields': ['ssn']}, format='json').status_code == 400
    ok = pv['office'].post(f'{U}/settings/', {'directory_enabled': True, 'directory_fields': ['name', 'grade_level']}, format='json')
    assert ok.status_code == 200
    d = pv['office'].get(f'{U}/directory/').json()
    assert sorted(r['name'] for r in d['rows']) == ['Amy Pupil', 'Ben Other']
    assert set(d['rows'][0]) == {'name', 'grade_level'}                  # nothing outside the chosen fields
    # Amy's parent opts out: she disappears from the list.
    r = pv['parent'].post(f'{U}/my/directory/', {'student': str(pv['amy'].pk), 'opt_out': True}, format='json')
    assert r.status_code == 200 and r.json()['directory_opt_out'] is True
    assert [x['name'] for x in pv['office'].get(f'{U}/directory/').json()['rows']] == ['Ben Other']
    csv = pv['office'].get(f'{U}/directory/?export=csv')
    assert csv.status_code == 200 and b'Ben Other' in csv.content and b'Amy' not in csv.content


@pytest.mark.django_db
def test_only_the_school_office_changes_directory_settings(pv):
    assert pv['parent'].post(f'{U}/settings/', {'directory_enabled': False}, format='json').status_code == 403
    assert pv['teacher'].get(f'{U}/settings/').status_code == 403
    assert pv['parent'].get(f'{U}/disclosures/').status_code == 403


@pytest.mark.django_db
def test_a_parent_cannot_opt_out_another_family(pv):
    r = pv['parent'].post(f'{U}/my/directory/', {'student': str(pv['ben'].pk), 'opt_out': True}, format='json')
    assert r.status_code == 403 and not StudentPrivacyFlags.objects.filter(student=pv['ben']).exists()


@pytest.mark.django_db
def test_rights_pass_to_the_student_at_18_unless_the_school_records_a_dependent(pv):
    amy = pv['amy']
    _born(amy, 17)
    assert us.rights_holder(amy) == 'parent'
    _born(amy, 18)
    assert us.rights_holder(amy) == 'student'
    r = pv['parent'].post(f'{U}/my/directory/', {'student': str(amy.pk), 'opt_out': True}, format='json')
    assert r.status_code == 403 and 'belong to the student' in r.json()['error']
    amy_login = _student_login(pv, amy)
    assert amy_login.post(f'{U}/my/directory/', {'student': str(amy.pk), 'opt_out': True}, format='json').status_code == 200
    # The office records that Amy is a dependent: the parent holds the rights again.
    s = pv['office'].post(f'{U}/students/', {'student': str(amy.pk), 'parent_keeps_rights': True}, format='json')
    assert s.status_code == 200
    assert pv['parent'].post(f'{U}/my/directory/', {'student': str(amy.pk), 'opt_out': False}, format='json').status_code == 200
    adults = pv['office'].get(f'{U}/students/?only=adult').json()['students']
    assert [a['name'] for a in adults] == ['Amy Pupil'] and adults[0]['rights_holder'] == 'parent'


@pytest.mark.django_db
def test_an_amendment_request_runs_on_a_45_day_clock_and_a_denial_needs_a_reason_and_leads_to_a_hearing(pv):
    amy = pv['amy']
    r = pv['parent'].post(f'{U}/my/amendments/', {'student': str(amy.pk), 'record': 'Behaviour note, 3 March', 'change': 'It was another pupil.'}, format='json')
    assert r.status_code == 201
    rid = r.json()['request']['id']
    a = AmendmentRequest.objects.get(pk=rid)
    assert (a.due_date - timezone.localdate()).days == 45
    assert pv['parent'].post(f'{U}/my/amendments/', {'student': str(amy.pk), 'record': '', 'change': 'x'}, format='json').status_code == 400
    assert pv['parent'].post(f'{U}/amendments/{rid}/decide/', {'decision': 'denied', 'note': 'Not allowed'}, format='json').status_code == 403
    lst = pv['office'].get(f'{U}/amendments/').json()
    assert lst['open'] == 1 and lst['requests'][0]['student'] == 'Amy Pupil'
    d = f'{U}/amendments/{rid}/decide/'
    assert pv['office'].post(d, {'decision': 'denied', 'note': ''}, format='json').status_code == 400
    assert pv['office'].post(d, {'decision': 'denied', 'note': 'The note matches the incident report.'}, format='json').json()['request']['status'] == 'denied'
    # The family may ask for a hearing and attach a statement of disagreement, which stays with the record.
    h = pv['parent'].post(f'{U}/my/amendments/', {'request': rid, 'hearing': True, 'statement': 'I disagree with this note.'}, format='json').json()['request']
    assert h['status'] == 'hearing' and h['family_statement'] == 'I disagree with this note.'


@pytest.mark.django_db
def test_an_open_amendment_past_its_date_is_flagged_overdue(pv):
    a = AmendmentRequest.objects.create(school=pv['s'], student=pv['amy'], record_description='x', requested_change='y')
    AmendmentRequest.objects.filter(pk=a.pk).update(due_date=timezone.localdate() - timedelta(days=1))
    assert pv['office'].get(f'{U}/amendments/').json()['overdue'] == 1


@pytest.mark.django_db
def test_another_family_cannot_touch_an_amendment_request(pv):
    a = AmendmentRequest.objects.create(school=pv['s'], student=pv['ben'], record_description='x', requested_change='y', status='denied')
    r = pv['parent'].post(f'{U}/my/amendments/', {'request': str(a.pk), 'hearing': True}, format='json')
    assert r.status_code == 403


@pytest.mark.django_db
def test_disclosures_are_logged_by_the_office_and_seen_by_the_family(pv):
    amy = pv['amy']
    body = {'student': str(amy.pk), 'recipient': 'Lakeside High School', 'basis': 'transfer', 'records': 'Transcript and immunisation record'}
    assert pv['office'].post(f'{U}/disclosures/', body, format='json').status_code == 201
    assert pv['office'].post(f'{U}/disclosures/', {**body, 'basis': 'other'}, format='json').status_code == 400   # "other" needs an explanation
    assert pv['office'].post(f'{U}/disclosures/', {**body, 'recipient': ''}, format='json').status_code == 400
    mine = pv['parent'].get(f'{U}/my/').json()['children']
    assert [c['name'] for c in mine] == ['Amy Pupil']
    assert mine[0]['disclosures'][0]['recipient'] == 'Lakeside High School'


@pytest.mark.django_db
def test_a_family_sees_only_its_own_childs_disclosures(pv):
    DisclosureRecord.objects.create(school=pv['s'], student=pv['ben'], recipient='Court', basis='court_order', records='Attendance')
    assert pv['parent'].get(f'{U}/my/').json()['children'][0]['disclosures'] == []


@pytest.mark.django_db
def test_a_roster_download_with_contacts_is_logged_and_skips_opted_out_families(pv):
    StudentPrivacyFlags.objects.create(school=pv['s'], student=pv['amy'], directory_opt_out=True)
    r = pv['office'].get('/api/v1/auth/records/oneroster/?preview=1&contacts=1')
    assert r.status_code == 200
    pv['office'].get('/api/v1/auth/records/oneroster/?contacts=1')
    logged = DisclosureRecord.objects.filter(school=pv['s'], automatic=True)
    assert [d.student.full_name for d in logged] == ['Ben Other']        # Amy opted out, so her contacts were not released


@pytest.mark.django_db
def test_a_family_can_download_the_whole_record_and_it_is_audited(pv):
    from services.core.audit.models import AuditLog

    r = pv['parent'].get(f'{U}/my/record/{pv["amy"].pk}/')
    assert r.status_code == 200 and b'Amy Pupil' in r.content
    assert AuditLog.objects.filter(resource_type='privacy.export', resource_id=pv['amy'].pk).exists()
    assert pv['parent'].get(f'{U}/my/record/{pv["ben"].pk}/').status_code == 403


@pytest.mark.django_db
def test_coppa_report_lists_under_13s_and_authorisation_needs_a_contact(pv):
    _born(pv['amy'], 9)
    _born(pv['ben'], 14)
    rep = pv['office'].get(f'{U}/coppa/').json()
    assert rep['count'] == 1 and rep['students'][0]['name'] == 'Amy Pupil' and rep['authorised'] is False
    assert pv['office'].post(f'{U}/settings/', {'coppa_authorised': True}, format='json').status_code == 400
    ok = pv['office'].post(f'{U}/settings/', {'coppa_authorised': True, 'coppa_contact': 'privacy@hillside.test'}, format='json').json()
    assert ok['coppa_authorised'] is True and ok['coppa_contact'] == 'privacy@hillside.test'
    assert pv['office'].post(f'{U}/settings/', {'coppa_authorised': False}, format='json').json()['coppa_authorised'] is False


@pytest.mark.django_db
def test_a_student_under_13_cannot_use_the_ai_until_the_school_authorises(pv):
    _born(pv['amy'], 10)
    _student_login(pv, pv['amy'])
    assert us.coppa_blocks(_user_of(pv['amy']), pv['s'])
    pv['office'].post(f'{U}/settings/', {'coppa_authorised': True, 'coppa_contact': 'privacy@hillside.test'}, format='json')
    assert not us.coppa_blocks(_user_of(pv['amy']), pv['s'])


def _user_of(student):
    from services.core.accounts.models import User

    return User.objects.get(email=student.email)


@pytest.mark.django_db
def test_a_student_age_13_or_more_is_not_blocked(pv):
    _born(pv['ben'], 13)
    _student_login(pv, pv['ben'])
    assert not us.coppa_blocks(_user_of(pv['ben']), pv['s'])


@pytest.mark.django_db
def test_another_school_sees_none_of_this(pv):
    from tests.conftest import SchoolFactory

    other = SchoolFactory(name='Elsewhere', tenant_code='ELS')
    admin = UserFactory(email='office@elsewhere.test')
    TenantMembership.objects.create(user=admin, school=other, role='admin', is_primary=True)
    DisclosureRecord.objects.create(school=pv['s'], student=pv['amy'], recipient='X', basis='audit', records='y')
    c = _client(admin)
    assert c.get(f'{U}/disclosures/').json()['disclosures'] == []
    assert c.get(f'{U}/students/').json()['total'] == 0


# ---- State laws ---------------------------------------------------------------------------------------------------

@pytest.mark.django_db
def test_the_public_page_needs_no_sign_in_and_lists_what_is_held_and_who_handles_it(pv):
    from rest_framework.test import APIClient

    pv['office'].post(f'{U}/settings/', {'us_state': 'NY', 'directory_enabled': True, 'directory_fields': ['name'], 'coppa_contact': 'privacy@hillside.test'}, format='json')
    r = APIClient().get(f'{U}/public/hss/')
    assert r.status_code == 200
    d = r.json()
    assert d['school'] == 'Hillside School' and d['directory']['fields'] == ['Name']
    assert any(i['category'].startswith('Health') for i in d['inventory'])
    assert len(d['parents_bill_of_rights']) == 6 and d['contact'] == 'privacy@hillside.test'
    assert any(p['name'] == 'Render' for p in d['service_providers'])
    assert any('sold' in c for c in d['commitments'])
    assert APIClient().get(f'{U}/public/nope/').status_code == 404


@pytest.mark.django_db
def test_the_bill_of_rights_is_shown_for_new_york_only(pv):
    from rest_framework.test import APIClient

    pv['office'].post(f'{U}/settings/', {'us_state': 'TX'}, format='json')
    assert APIClient().get(f'{U}/public/hss/').json()['parents_bill_of_rights'] == []


@pytest.mark.django_db
def test_a_bad_state_code_is_refused(pv):
    assert pv['office'].post(f'{U}/settings/', {'us_state': 'ZZ'}, format='json').status_code == 400


@pytest.mark.django_db
def test_face_recognition_cannot_be_turned_on_in_new_york(pv):
    pv['office'].post(f'{U}/settings/', {'us_state': 'NY'}, format='json')
    r = pv['office'].put('/api/v1/ai/settings/', {'features': {'ai_face_attendance': True}}, format='json')
    assert r.status_code == 400 and 'New York' in r.json()['error']
    s = pv['office'].get(f'{U}/settings/').json()
    assert s['face_banned'] is True
    pv['office'].post(f'{U}/settings/', {'us_state': 'IL'}, format='json')
    assert pv['office'].get(f'{U}/settings/').json()['face_needs_written_consent'] is True


@pytest.mark.django_db
def test_the_breach_notice_template_names_the_school_and_the_state_rule(pv):
    pv['office'].post(f'{U}/settings/', {'us_state': 'IL', 'coppa_contact': 'privacy@hillside.test'}, format='json')
    d = pv['office'].get(f'{U}/breach-template/').json()
    assert 'Hillside School' in d['template'] and 'privacy@hillside.test' in d['template']
    assert [r['state'] for r in d['rules']] == ['IL'] and 'lawyer' in d['note']
    assert pv['parent'].get(f'{U}/breach-template/').status_code == 403


# ---- Hearing, notices, annual notice, under-13 sign-ins ---------------------------------------------------------------

def _notices(user):
    from services.core.user_notifications.models import Notification

    return list(Notification.objects.filter(recipient=user).values_list('title', 'message'))


def _parent_user(pv):
    from services.core.accounts.models import User

    return User.objects.get(email='mum@family.test')


@pytest.mark.django_db
def test_the_family_is_told_when_a_request_is_decided(pv):
    a = AmendmentRequest.objects.create(school=pv['s'], student=pv['amy'], requester=_parent_user(pv), record_description='Note', requested_change='Fix it')
    pv['office'].post(f'{U}/amendments/{a.pk}/decide/', {'decision': 'denied', 'note': 'It matches the report.'}, format='json')
    titles = _notices(_parent_user(pv))
    assert any("Amy Pupil's record" in t and 'ask for a hearing' in m and 'matches the report' in m for t, m in titles)


@pytest.mark.django_db
def test_a_hearing_needs_a_family_request_a_future_date_and_an_official_and_tells_the_family(pv):
    a = AmendmentRequest.objects.create(school=pv['s'], student=pv['amy'], requester=_parent_user(pv), record_description='Note', requested_change='Fix it',
                                        status='denied')
    url = f'{U}/amendments/{a.pk}/hearing/'
    when = (timezone.now() + timedelta(days=10)).replace(microsecond=0).isoformat()
    assert pv['office'].post(url, {'when': when, 'officer': 'Dr Hale'}, format='json').status_code == 400      # no hearing was asked for
    AmendmentRequest.objects.filter(pk=a.pk).update(status='hearing')
    assert pv['office'].post(url, {'when': when, 'officer': ''}, format='json').status_code == 400
    past = (timezone.now() - timedelta(days=1)).replace(microsecond=0).isoformat()
    assert pv['office'].post(url, {'when': past, 'officer': 'Dr Hale'}, format='json').status_code == 400
    assert pv['parent'].post(url, {'when': when, 'officer': 'Dr Hale'}, format='json').status_code == 403
    r = pv['office'].post(url, {'when': when, 'officer': 'Dr Hale'}, format='json')
    assert r.status_code == 200 and r.json()['request']['hearing_officer'] == 'Dr Hale'
    assert any('Hearing about Amy Pupil' in t and 'Dr Hale' in m for t, m in _notices(_parent_user(pv)))
    mine = pv['parent'].get(f'{U}/my/').json()['children'][0]['amendments'][0]
    assert mine['hearing_officer'] == 'Dr Hale' and mine['hearing_at']


@pytest.mark.django_db
def test_the_annual_notice_reaches_every_family_and_is_dated(pv):
    r = pv['office'].post(f'{U}/settings/', {'annual_notice_send': True}, format='json').json()
    assert r['notice_sent_to'] == 1 and r['annual_notice_at']
    assert any('Annual notice' in t for t, _ in _notices(_parent_user(pv)))
    assert pv['parent'].post(f'{U}/settings/', {'annual_notice_send': True}, format='json').status_code == 403


@pytest.mark.django_db
def test_a_login_for_an_under_13_student_waits_for_the_schools_authorisation(pv):
    _born(pv['amy'], 9)
    url = f'/api/v1/auth/credentials/student/{pv["amy"].pk}/reset/?who=student'
    r = pv['office'].post(url)
    assert r.status_code == 403 and 'COPPA' in r.json()['error']
    pv['office'].post(f'{U}/settings/', {'coppa_authorised': True, 'coppa_contact': 'privacy@hillside.test'}, format='json')
    assert pv['office'].post(url).status_code != 403          # allowed once authorised (404 is fine: no account exists yet)
    _born(pv['ben'], 14)
    assert pv['office'].post(f'/api/v1/auth/credentials/student/{pv["ben"].pk}/reset/?who=student').status_code != 403
