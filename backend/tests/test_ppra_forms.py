"""PPRA: a form that asks students about protected topics needs advance notice and a plain way to opt out."""
from datetime import timedelta

import pytest
from django.utils import timezone

from tests.test_privacy import _client, pv  # noqa: F401  (the Hillside School fixture)

F = '/api/v1/auth/forms'


def _draft(pv, **over):
    body = {'title': 'Wellbeing survey', 'body': 'Your child will be asked how they feel about school.', 'questions': [], 'audience': 'everyone',
            'ppra_topics': ['mental'], **over}
    r = pv['office'].post(f'{F}/templates/', body, format='json')
    assert r.status_code == 201, r.content
    return r.json()['id']


@pytest.mark.django_db
def test_unknown_topics_are_refused(pv):
    r = pv['office'].post(f'{F}/templates/', {'title': 'x', 'body': 'y', 'questions': [], 'audience': 'everyone', 'ppra_topics': ['weather']}, format='json')
    assert r.status_code == 400 and 'ppra_topics' in r.json()


@pytest.mark.django_db
def test_a_protected_topic_survey_cannot_go_out_without_two_weeks_notice(pv):
    soon = (timezone.localdate() + timedelta(days=3)).isoformat()
    tid = _draft(pv, due_date=soon)
    r = pv['office'].post(f'{F}/templates/{tid}/publish/')
    assert r.status_code == 400 and '14 days' in r.json()['error']
    none = _draft(pv)
    assert pv['office'].post(f'{F}/templates/{none}/publish/').status_code == 400          # no due date at all
    ok = _draft(pv, due_date=(timezone.localdate() + timedelta(days=20)).isoformat())
    assert pv['office'].post(f'{F}/templates/{ok}/publish/').status_code == 200


@pytest.mark.django_db
def test_an_ordinary_form_is_not_held_to_the_notice_rule(pv):
    tid = _draft(pv, ppra_topics=[], due_date=(timezone.localdate() + timedelta(days=1)).isoformat())
    assert pv['office'].post(f'{F}/templates/{tid}/publish/').status_code == 200


@pytest.mark.django_db
def test_the_family_is_told_the_topics_and_can_decline_without_penalty(pv):
    tid = _draft(pv, due_date=(timezone.localdate() + timedelta(days=20)).isoformat())
    pv['office'].post(f'{F}/templates/{tid}/publish/')
    mine = pv['parent'].get(f'{F}/my/').json()
    rows = mine['results'] if isinstance(mine, dict) and 'results' in mine else mine
    aid = rows[0]['id']
    detail = pv['parent'].get(f'{F}/my/{aid}/').json()
    assert detail['ppra_topics'] == ['Mental or psychological problems of the student or family']
    r = pv['parent'].post(f'{F}/my/{aid}/sign/', {'decision': 'declined', 'signer_name': 'Mum Family', 'agree': False, 'answers': {}}, format='json')
    assert r.status_code == 201 and r.json()['status'] == 'declined'
