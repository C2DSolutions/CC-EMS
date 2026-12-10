"""A parent with children in two schools can switch between them, and each school shows only its own children."""
import pytest

from tests.safety_helpers import api, link_parent, make_student, make_user, two_schools


@pytest.fixture
def family(db):
    a, b = two_schools()
    parent = make_user(a, 'pat.parent@family.test', 'parent')
    older = make_student(a, full_name='Olive Older')
    younger = make_student(b, full_name='Yusuf Younger')
    link_parent(parent, older)
    link_parent(parent, younger)
    stranger = make_student(b, full_name='Sam Stranger')
    return dict(a=a, b=b, parent=parent, older=older, younger=younger, stranger=stranger)


def _children(client, school=None):
    headers = {'HTTP_X_TENANT_ID': str(school.pk)} if school is not None else {}
    r = client.get('/api/v1/privacy/me/', **headers)
    assert r.status_code == 200, r.content
    return {c['name'] for c in r.json()['children']}


def test_both_schools_are_offered_with_the_current_one_marked(family):
    data = api(family['parent']).get('/api/v1/tenants/mine/').json()
    assert {t['name'] for t in data['tenants']} == {family['a'].name, family['b'].name}
    assert data['current'] == str(family['a'].pk)


def test_each_school_shows_only_its_own_children(family):
    c = api(family['parent'])
    assert _children(c) == {'Olive Older'}                        # the first school by default
    assert _children(c, family['a']) == {'Olive Older'}
    assert _children(c, family['b']) == {'Yusuf Younger'}         # never Sam, who is not theirs


def test_a_school_without_their_child_is_refused(family):
    from tests.safety_helpers import SchoolFactory

    elsewhere = SchoolFactory(name='Elsewhere Elementary')
    r = api(family['parent']).get('/api/v1/privacy/me/', HTTP_X_TENANT_ID=str(elsewhere.pk))
    assert r.status_code == 403
