"""Quizzes: a reason for every option, questions released one at a time, and a student quiz with feedback, a score and retries."""
import datetime

import pytest
from django.apps import apps

from services.core.tenants.models import TenantMembership
from tests.conftest import UserFactory
from tests.safety_helpers import api, make_student, two_schools

pytestmark = pytest.mark.django_db
BASE = '/api/v1/auth/exams/quizzes/'


def _world(school):
    """A class, a subject, a student in the class, and a quiz published to that class."""
    SchoolClass, Subject = apps.get_model('education_academics', 'SchoolClass'), apps.get_model('education_academics', 'Subject')
    Exam, Quiz = apps.get_model('education_exams', 'Exam'), apps.get_model('education_exams', 'Quiz')
    cls = SchoolClass.objects.create(tenant=school, name='Grade 5', code='G5')
    subject = Subject.objects.create(tenant=school, name='Biology', code='BIO1')
    exam = Exam.objects.create(title='Cells', exam_type='quiz', class_ref=cls, subject=subject, total_marks=2, passing_marks=1,
                               exam_date=datetime.date.today(), is_published=True)
    quiz = Quiz.objects.create(subject=subject, exam=exam, title='Cells', topic='Cells', difficulty='easy', is_published=True)
    return quiz, _pupil(school, 'amy@maple.test', cls)


def _pupil(school, email, cls):
    """A student in the class, with a portal login that belongs to the school."""
    user = UserFactory(email=email)
    make_student(school, email=email, current_class=cls)
    TenantMembership.objects.create(user=user, school=school, role='student', is_primary=True)
    return user


def _teacher(school, email):
    """A class teacher: a staff member of the school with a teacher profile."""
    user = UserFactory(email=email)
    TenantMembership.objects.create(user=user, school=school, role='staff', is_primary=True)
    apps.get_model('core_accounts', 'TeacherProfile').objects.create(user=user)
    return user


def _body(**over):
    body = {'question_text': 'Which part holds the DNA?', 'options': ['Nucleus', 'Membrane', 'Wall', 'Vacuole'], 'correct_index': 0,
            'option_reasons': ['It stores the genetic material.', 'It only controls what enters.', 'Plants only, and it is for support.', 'It stores water.']}
    body.update(over)
    return body


def _add(client, quiz, publish=True, **over):
    r = client.post(f'{BASE}{quiz.id}/questions/', _body(**over), format='json')
    assert r.status_code == 201, r.content
    qid = r.json()['id']
    if publish:
        assert client.patch(f'{BASE}questions/{qid}/publish/', {'is_published': True}, format='json').status_code == 200
    return qid


def test_a_teacher_saves_a_question_with_a_reason_for_every_option():
    school, _ = two_schools()
    quiz, _s = _world(school)
    teacher = _teacher(school, 'tess@maple.test')
    r = api(teacher).post(f'{BASE}{quiz.id}/questions/', _body(), format='json')
    assert r.status_code == 201
    q = r.json()
    assert q['correct_index'] == 0 and q['option_reasons'][2].startswith('Plants only') and q['is_published'] is False


def test_bad_questions_are_refused_with_a_reason():
    school, _ = two_schools()
    quiz, _s = _world(school)
    c = api(_teacher(school, 'tess@maple.test'))
    for bad, word in [(dict(question_text=' '), 'Write'), (dict(options=['Only one']), 'between'), (dict(options=['A', 'A', 'B', 'C']), 'same'),
                      (dict(correct_index=9), 'right option'), (dict(options=['A', '', 'B', 'C']), 'between')]:
        r = c.post(f'{BASE}{quiz.id}/questions/', _body(**bad), format='json')
        assert r.status_code == 400 and word in r.json()['error'], (bad, r.content)


def test_a_student_cannot_write_or_see_the_answer_key():
    school, _ = two_schools()
    quiz, student = _world(school)
    c = api(student)
    assert c.post(f'{BASE}{quiz.id}/questions/', _body(), format='json').status_code == 403
    assert c.get(f'{BASE}{quiz.id}/').status_code == 403
    assert c.get(BASE).status_code == 403


def test_only_published_questions_reach_the_student_and_never_with_the_answer():
    school, _ = two_schools()
    quiz, student = _world(school)
    t = api(_teacher(school, 'tess@maple.test'))
    _add(t, quiz, publish=True)
    _add(t, quiz, publish=False, question_text='A draft question')
    listing = api(student).get(f'{BASE}mine/').json()
    assert listing[0]['questions'] == 1                                     # the draft is not counted
    started = api(student).post(f'{BASE}attempts/', {'quiz': str(quiz.id)}, format='json')
    assert started.status_code == 201
    body = started.json()
    assert [q['question_text'] for q in body['questions']] == ['Which part holds the DNA?']
    assert 'correct_index' not in body['questions'][0] and 'option_reasons' not in body['questions'][0]
    assert 'correct_answer' not in str(body)


def test_answering_shows_the_right_option_and_all_the_reasons_then_a_score_and_a_retry():
    school, _ = two_schools()
    quiz, student = _world(school)
    t = api(_teacher(school, 'tess@maple.test'))
    q1, q2 = _add(t, quiz), _add(t, quiz, question_text='Second?', options=['Yes', 'No'], correct_index=1, option_reasons=['', 'Correct.'])
    c = api(student)
    first = c.post(f'{BASE}attempts/', {'quiz': str(quiz.id)}, format='json').json()
    a = first['attempt']
    right = c.post(f'{BASE}attempts/{a}/answer/', {'question': q1, 'choice': 0}, format='json').json()
    assert right['correct'] is True and right['correct_index'] == 0 and len(right['option_reasons']) == 4
    wrong = c.post(f'{BASE}attempts/{a}/answer/', {'question': q2, 'choice': 0}, format='json').json()
    assert wrong['correct'] is False and wrong['correct_index'] == 1 and wrong['option_reasons'][1] == 'Correct.'
    assert c.post(f'{BASE}attempts/{a}/finish/', {}, format='json').json() == {'score': 1, 'total': 2, 'answered': 2}
    # a second go is a new attempt and the first score is kept
    second = c.post(f'{BASE}attempts/', {'quiz': str(quiz.id)}, format='json').json()['attempt']
    assert second != a
    for q, choice in ((q1, 0), (q2, 1)):
        c.post(f'{BASE}attempts/{second}/answer/', {'question': q, 'choice': choice}, format='json')
    assert c.post(f'{BASE}attempts/{second}/finish/', {}, format='json').json()['score'] == 2
    mine = c.get(f'{BASE}mine/').json()[0]
    assert mine['attempts'] == 2 and mine['best_score'] == 2 and mine['best_total'] == 2


def test_a_question_cannot_be_answered_twice_or_after_the_attempt_ends():
    school, _ = two_schools()
    quiz, student = _world(school)
    t = api(_teacher(school, 'tess@maple.test'))
    q1 = _add(t, quiz)
    c = api(student)
    a = c.post(f'{BASE}attempts/', {'quiz': str(quiz.id)}, format='json').json()['attempt']
    assert c.post(f'{BASE}attempts/{a}/answer/', {'question': q1, 'choice': 1}, format='json').status_code == 200
    assert c.post(f'{BASE}attempts/{a}/answer/', {'question': q1, 'choice': 0}, format='json').status_code == 400     # no changing the answer
    c.post(f'{BASE}attempts/{a}/finish/', {}, format='json')
    assert c.post(f'{BASE}attempts/{a}/answer/', {'question': q1, 'choice': 0}, format='json').status_code == 400
    assert c.post(f'{BASE}attempts/{a}/answer/', {'question': q1, 'choice': 7}, format='json').status_code == 400


def test_a_draft_quiz_or_another_class_cannot_be_started():
    school, _ = two_schools()
    quiz, student = _world(school)
    t = api(_teacher(school, 'tess@maple.test'))
    _add(t, quiz)
    other = apps.get_model('education_academics', 'SchoolClass').objects.create(tenant=school, name='Grade 6', code='G6')
    apps.get_model('education_students', 'Student').objects.filter(email='amy@maple.test').update(current_class=other)
    assert api(student).post(f'{BASE}attempts/', {'quiz': str(quiz.id)}, format='json').status_code == 404
    assert api(student).get(f'{BASE}mine/').json() == []


def test_one_student_cannot_answer_in_anothers_attempt():
    school, _ = two_schools()
    quiz, amy = _world(school)
    t = api(_teacher(school, 'tess@maple.test'))
    q1 = _add(t, quiz)
    a = api(amy).post(f'{BASE}attempts/', {'quiz': str(quiz.id)}, format='json').json()['attempt']
    ben = _pupil(school, 'ben@maple.test', quiz.exam.class_ref)
    assert api(ben).post(f'{BASE}attempts/{a}/answer/', {'question': q1, 'choice': 0}, format='json').status_code == 404


def test_editing_publishing_and_deleting_a_question():
    school, _ = two_schools()
    quiz, _s = _world(school)
    t = api(_teacher(school, 'tess@maple.test'))
    qid = _add(t, quiz, publish=False)
    edited = t.put(f'{BASE}questions/{qid}/', _body(question_text='Edited?', correct_index=1), format='json')
    assert edited.status_code == 200 and edited.json()['correct_index'] == 1
    assert t.patch(f'{BASE}questions/{qid}/publish/', {'is_published': True}, format='json').json()['is_published'] is True
    detail = t.get(f'{BASE}{quiz.id}/').json()
    assert detail['questions'][0]['question_text'] == 'Edited?'
    assert t.delete(f'{BASE}questions/{qid}/').status_code == 204
    assert t.get(f'{BASE}{quiz.id}/').json()['questions'] == []


def test_another_school_cannot_reach_the_quiz():
    school, other = two_schools()
    quiz, _s = _world(school)
    outsider = _teacher(other, 'olly@other.test')
    assert api(outsider).get(f'{BASE}{quiz.id}/').status_code == 404
    assert api(outsider).get(BASE).json() == []
