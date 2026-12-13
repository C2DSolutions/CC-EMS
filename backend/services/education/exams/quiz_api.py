"""Quizzes: teachers write multiple-choice questions with a reason for every option and release them one at a time;
students answer one question at a time, see the right option and the reasons straight away, get a score, and can retry.

Teachers and the office manage the questions. A student sees only the published questions of a published quiz that belongs
to their own class, and never sees the right answer before answering.
"""
from django.apps import apps
from django.core.exceptions import ValidationError
from django.db.models import Count, Max, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from services.core.accounts.decorators import get_user_role

from .models import Quiz, QuizAttempt, QuizQuestion

MIN_OPTIONS, MAX_OPTIONS = 2, 6
MAX_TEXT, MAX_OPTION, MAX_REASON = 2000, 500, 1000


def _err(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({'error': message}, status=code)


def _staff(user):
    return get_user_role(user) in ('admin', 'teacher')


def _student_for(user):
    Student = apps.get_model('education_students', 'Student')
    return Student.objects.filter(email=user.email).first() if get_user_role(user) == 'student' else None


def _question_for_staff(q):
    return {'id': str(q.id), 'question_text': q.question_text, 'options': q.options or [], 'correct_index': q.correct_index(),
            'option_reasons': _reasons(q), 'explanation': q.explanation, 'is_published': q.is_published, 'position': q.position}


def _reasons(q):
    """One reason per option, padded so the list always lines up with the options."""
    opts, got = q.options or [], list(q.option_reasons or [])
    return [str(got[i]) if i < len(got) and got[i] else '' for i in range(len(opts))]


def _clean_question(data):
    """Validate a question body. Returns (fields, None) or (None, error message)."""
    text = str(data.get('question_text') or '').strip()
    if not text:
        return None, 'Write the question.'
    if len(text) > MAX_TEXT:
        return None, f'The question is too long (at most {MAX_TEXT} characters).'
    options = [str(o or '').strip() for o in (data.get('options') or [])]
    if not (MIN_OPTIONS <= len(options) <= MAX_OPTIONS) or not all(options):
        return None, f'Give between {MIN_OPTIONS} and {MAX_OPTIONS} options, none of them empty.'
    if len(set(o.lower() for o in options)) != len(options):
        return None, 'Two options are the same.'
    if any(len(o) > MAX_OPTION for o in options):
        return None, f'An option is too long (at most {MAX_OPTION} characters).'
    try:
        correct = int(data.get('correct_index'))
    except (TypeError, ValueError):
        return None, 'Choose the right option.'
    if not 0 <= correct < len(options):
        return None, 'Choose the right option.'
    raw = list(data.get('option_reasons') or [])
    reasons = [str(raw[i] or '').strip() if i < len(raw) else '' for i in range(len(options))]
    if any(len(r) > MAX_REASON for r in reasons):
        return None, f'A reason is too long (at most {MAX_REASON} characters).'
    return {'question_text': text, 'options': options, 'correct_answer': options[correct], 'option_reasons': reasons,
            'explanation': str(data.get('explanation') or '').strip()[:MAX_TEXT], 'question_type': 'mcq'}, None


# ---- teachers and the office -------------------------------------------------------------------------------------

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def quiz_list(request):
    if not _staff(request.user):
        return _err('Only teachers and the school office can manage quizzes.', status.HTTP_403_FORBIDDEN)
    rows = Quiz.objects.select_related('subject', 'exam__class_ref').annotate(
        total=Count('questions', distinct=True), live=Count('questions', filter=Q(questions__is_published=True), distinct=True)).order_by('-created_at')
    return Response([{'id': str(q.id), 'title': q.title, 'topic': q.topic, 'subject': q.subject.name, 'difficulty': q.difficulty,
                      'is_published': q.is_published, 'class': q.exam.class_ref.name if q.exam_id and q.exam.class_ref_id else '',
                      'questions': q.total, 'published_questions': q.live} for q in rows])


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def quiz_detail(request, pk):
    if not _staff(request.user):
        return _err('Only teachers and the school office can manage quizzes.', status.HTTP_403_FORBIDDEN)
    quiz = get_object_or_404(Quiz.objects.select_related('subject'), pk=pk)
    return Response({'id': str(quiz.id), 'title': quiz.title, 'topic': quiz.topic, 'subject': quiz.subject.name, 'is_published': quiz.is_published,
                     'questions': [_question_for_staff(q) for q in quiz.questions.all()]})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def question_create(request, pk):
    if not _staff(request.user):
        return _err('Only teachers and the school office can write questions.', status.HTTP_403_FORBIDDEN)
    quiz = get_object_or_404(Quiz, pk=pk)
    fields, error = _clean_question(request.data)
    if error:
        return _err(error)
    nxt = (quiz.questions.aggregate(m=Max('position'))['m'] or 0) + 1
    q = QuizQuestion.objects.create(quiz=quiz, position=nxt, is_published=bool(request.data.get('is_published', False)), **fields)
    return Response(_question_for_staff(q), status=status.HTTP_201_CREATED)


@api_view(['PUT', 'DELETE'])
@permission_classes([IsAuthenticated])
def question_detail(request, pk):
    if not _staff(request.user):
        return _err('Only teachers and the school office can change questions.', status.HTTP_403_FORBIDDEN)
    q = get_object_or_404(QuizQuestion, pk=pk)
    if request.method == 'DELETE':
        q.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
    fields, error = _clean_question(request.data)
    if error:
        return _err(error)
    for k, v in fields.items():
        setattr(q, k, v)
    q.save()
    return Response(_question_for_staff(q))


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def question_publish(request, pk):
    if not _staff(request.user):
        return _err('Only teachers and the school office can release questions.', status.HTTP_403_FORBIDDEN)
    q = get_object_or_404(QuizQuestion, pk=pk)
    if 'is_published' not in request.data:
        return _err('Say whether the question is published.')
    q.is_published = bool(request.data['is_published'])
    q.save(update_fields=['is_published'])
    return Response(_question_for_staff(q))


# ---- students ----------------------------------------------------------------------------------------------------

def _my_quizzes(student):
    return Quiz.objects.filter(is_published=True, exam__is_published=True, exam__class_ref_id=student.current_class_id) if student.current_class_id else Quiz.objects.none()


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_quizzes(request):
    student = _student_for(request.user)
    if not student:
        return _err('Quizzes are for students.', status.HTTP_403_FORBIDDEN)
    out = []
    for quiz in _my_quizzes(student).select_related('subject').order_by('-created_at'):
        done = list(QuizAttempt.objects.filter(quiz=quiz, student=student, finished_at__isnull=False))
        live = quiz.questions.filter(is_published=True).count()
        if not live:
            continue
        best = max(done, key=lambda a: (a.score / a.total) if a.total else 0, default=None)
        out.append({'id': str(quiz.id), 'title': quiz.title, 'subject': quiz.subject.name, 'topic': quiz.topic, 'questions': live,
                    'attempts': len(done), 'best_score': best.score if best else None, 'best_total': best.total if best else None})
    return Response(out)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def attempt_start(request):
    """Start a go at a quiz. Lives under quizzes/attempts/ so the students' write rule (role_policy) needs only one allowed prefix."""
    student = _student_for(request.user)
    if not student:
        return _err('Quizzes are for students.', status.HTTP_403_FORBIDDEN)
    try:
        quiz = get_object_or_404(_my_quizzes(student), pk=request.data.get('quiz'))
    except (ValueError, ValidationError):
        return _err('Choose a quiz.', status.HTTP_404_NOT_FOUND)
    questions = list(quiz.questions.filter(is_published=True))
    if not questions:
        return _err('This quiz has no questions yet.', status.HTTP_404_NOT_FOUND)
    attempt = QuizAttempt.objects.create(quiz=quiz, student=student, total=len(questions))
    return Response({'attempt': str(attempt.id), 'title': quiz.title, 'total': len(questions),
                     'questions': [{'id': str(q.id), 'question_text': q.question_text, 'options': q.options or []} for q in questions]},
                    status=status.HTTP_201_CREATED)


def _my_attempt(request, pk):
    student = _student_for(request.user)
    if not student:
        return None, _err('Quizzes are for students.', status.HTTP_403_FORBIDDEN)
    return get_object_or_404(QuizAttempt.objects.select_related('quiz'), pk=pk, student=student), None


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def attempt_answer(request, pk):
    attempt, denied = _my_attempt(request, pk)
    if denied:
        return denied
    if attempt.finished_at:
        return _err('This attempt is finished. Start again to retry.')
    q = get_object_or_404(QuizQuestion, pk=request.data.get('question'), quiz=attempt.quiz, is_published=True)
    qid = str(q.id)
    if qid in attempt.answers:
        return _err('You have already answered this question.')
    try:
        choice = int(request.data.get('choice'))
    except (TypeError, ValueError):
        return _err('Choose an option.')
    if not 0 <= choice < len(q.options or []):
        return _err('Choose an option.')
    attempt.answers = {**attempt.answers, qid: choice}
    right = q.correct_index()
    if choice == right:
        attempt.score += 1
    attempt.save(update_fields=['answers', 'score'])
    return Response({'correct': choice == right, 'correct_index': right, 'option_reasons': _reasons(q), 'explanation': q.explanation})


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def attempt_finish(request, pk):
    attempt, denied = _my_attempt(request, pk)
    if denied:
        return denied
    if not attempt.finished_at:
        attempt.finished_at = timezone.now()
        attempt.save(update_fields=['finished_at'])
    return Response({'score': attempt.score, 'total': attempt.total, 'answered': len(attempt.answers)})
