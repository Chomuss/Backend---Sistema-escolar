# apps/academico/urls.py
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AcademicCalendarEventViewSet,
    AcademicPeriodViewSet,
    CourseSubjectViewSet,
    CourseViewSet,
    EnrollmentViewSet,
    StudentViewSet,
    SubjectViewSet,
    TeacherAssignmentViewSet,
)

router = DefaultRouter()
router.register(r'periods', AcademicPeriodViewSet, basename='periods')
router.register(r'subjects', SubjectViewSet, basename='subjects')
router.register(r'courses', CourseViewSet, basename='courses')
router.register(r'course-subjects', CourseSubjectViewSet, basename='course-subjects')
router.register(r'teacher-assignments', TeacherAssignmentViewSet, basename='teacher-assignments')
router.register(r'calendar-events', AcademicCalendarEventViewSet, basename='calendar-events')
router.register(r'students', StudentViewSet, basename='students')
router.register(r'enrollments', EnrollmentViewSet, basename='enrollments')

urlpatterns = [
    path('', include(router.urls)),
]
