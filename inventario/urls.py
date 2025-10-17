from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import *

router = DefaultRouter()
router.register(r'categories', AssetCategoryViewSet, basename='inv-categories')
router.register(r'suppliers', SupplierViewSet, basename='inv-suppliers')
router.register(r'locations', LocationViewSet, basename='inv-locations')
router.register(r'assets', AssetViewSet, basename='inv-assets')
router.register(r'consumables', ConsumableViewSet, basename='inv-consumables')
router.register(r'reservations', ReservationViewSet, basename='inv-reservations')
router.register(r'loans', LoanViewSet, basename='inv-loans')
router.register(r'maintenance', MaintenanceTicketViewSet, basename='inv-maintenance')
router.register(r'incidents', IncidentViewSet, basename='inv-incidents')
router.register(r'attachments', AttachmentViewSet, basename='inv-attachments')
router.register(r'audits', AuditSessionViewSet, basename='inv-audits')

urlpatterns = [
    path("", include(router.urls)),
]
