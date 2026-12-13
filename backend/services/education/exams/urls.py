from django.urls import path
from . import views, quiz_api

urlpatterns = [
    # Schedules & Registrations (Must be above <str:id>/ to avoid matching 'schedules' as exam ID)
    path('schedules/', views.exam_schedules_list_create, name='exam-schedules-list'),
    path('schedules/<str:schedule_id>/', views.exam_schedule_detail, name='exam-schedule-detail'),
    path('registrations/', views.exam_registrations_list_create, name='exam-registrations-list'),
    path('registrations/<str:reg_id>/', views.exam_registration_detail, name='exam-registration-detail'),
    path('registrations/<str:reg_id>/generate-admit-card/', views.generate_admit_card, name='generate-admit-card'),

    # Quizzes (above <str:id>/ so 'quizzes' is not read as an exam id)
    path('quizzes/', quiz_api.quiz_list, name='quiz-list'),
    path('quizzes/mine/', quiz_api.my_quizzes, name='quiz-mine'),
    path('quizzes/questions/<uuid:pk>/', quiz_api.question_detail, name='quiz-question'),
    path('quizzes/questions/<uuid:pk>/publish/', quiz_api.question_publish, name='quiz-question-publish'),
    path('quizzes/attempts/', quiz_api.attempt_start, name='quiz-attempt-start'),
    path('quizzes/attempts/<uuid:pk>/answer/', quiz_api.attempt_answer, name='quiz-attempt-answer'),
    path('quizzes/attempts/<uuid:pk>/finish/', quiz_api.attempt_finish, name='quiz-attempt-finish'),
    path('quizzes/<uuid:pk>/', quiz_api.quiz_detail, name='quiz-detail'),
    path('quizzes/<uuid:pk>/questions/', quiz_api.question_create, name='quiz-question-create'),

    # Exams
    path('', views.ExamListCreateView.as_view(), name='exam-list'),

    # Results - MUST come before `<str:id>/` so that 'results' is not captured as an exam id
    path('results/', views.get_exam_results, name='get-results'),
    path('results/create/', views.create_exam_result, name='create-result'),
    path('results/<str:result_id>/delete/', views.delete_exam_result, name='delete-result'),

    path('<str:id>/', views.ExamDetailView.as_view(), name='exam-detail'),

    # Bulk operations
    path('<str:exam_id>/bulk-results/', views.bulk_enter_results, name='bulk-results'),
    path('<str:exam_id>/summary/', views.exam_summary, name='exam-summary'),
]
