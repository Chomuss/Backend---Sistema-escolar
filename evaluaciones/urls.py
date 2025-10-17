from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    EvaluationGradeViewSet,
    EvaluationViewSet,
    PeriodClosureViewSet,
)

router = DefaultRouter()
router.register(r"evaluations", EvaluationViewSet, basename="evaluations")
router.register(r"grades", EvaluationGradeViewSet, basename="evaluation-grades")
router.register(r"closures", PeriodClosureViewSet, basename="period-closures")

urlpatterns = [
    path("", include(router.urls)),
]
