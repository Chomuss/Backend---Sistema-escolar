from __future__ import annotations

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AttendanceViewSet,
    ClosureViewSet,
    CommunicationViewSet,
    KPIViewSet,
    PDADocumentViewSet,
    PlanObjectiveViewSet,
    ReferralViewSet,
    ReviewViewSet,
    SessionViewSet,
    SupportPlanViewSet,
)

router = DefaultRouter()
router.register(r"referrals", ReferralViewSet, basename="pda-referrals")
router.register(r"plans", SupportPlanViewSet, basename="pda-plans")
router.register(r"objectives", PlanObjectiveViewSet, basename="pda-objectives")
router.register(r"sessions", SessionViewSet, basename="pda-sessions")
router.register(r"attendances", AttendanceViewSet, basename="pda-attendances")
router.register(r"communications", CommunicationViewSet, basename="pda-communications")
router.register(r"reviews", ReviewViewSet, basename="pda-reviews")
router.register(r"closures", ClosureViewSet, basename="pda-closures")
router.register(r"documents", PDADocumentViewSet, basename="pda-documents")

kpi_list = KPIViewSet.as_view({"get": "by_student"})

urlpatterns = [
    path("", include(router.urls)),
    path("kpis/student/", kpi_list, name="pda-kpis-student"),
]
