# apps/asistencia/services/permissions.py
from django.contrib.auth.models import User
from guardian.shortcuts import assign_perm, get_perms, remove_perm

from asistencia.models import AttendanceRecord, AttendanceSession


# ======================================================
# Permisos de sesión
# ======================================================
def grant_session_permissions(session: AttendanceSession, teacher: User | None):
    """
    Asigna permisos de objeto al docente responsable de una sesión de asistencia.
    Incluye permisos para visualizar y modificar registros asociados.
    """
    if not teacher:
        return

    perms = [
        "view_attendancesession",
        "change_attendancesession",
        "add_attendancerecord",
        "view_attendancerecord",
        "change_attendancerecord",
    ]

    for p in perms:
        assign_perm(f"asistencia.{p}", teacher, session)

    # Propagar permisos a registros existentes de la sesión
    for record in session.records.all():
        assign_perm("asistencia.view_attendancerecord", teacher, record)
        assign_perm("asistencia.change_attendancerecord", teacher, record)


def revoke_session_permissions(session: AttendanceSession, teacher: User | None):
    """
    Revoca permisos de objeto si el docente deja de estar asociado.
    """
    if not teacher:
        return

    perms = [
        "view_attendancesession",
        "change_attendancesession",
        "add_attendancerecord",
        "view_attendancerecord",
        "change_attendancerecord",
    ]

    for p in perms:
        remove_perm(f"asistencia.{p}", teacher, session)

    for record in session.records.all():
        remove_perm("asistencia.view_attendancerecord", teacher, record)
        remove_perm("asistencia.change_attendancerecord", teacher, record)


# ======================================================
# Validaciones de edición / cierre
# ======================================================
def can_user_edit_session(user: User, session: AttendanceSession) -> bool:
    """
    Determina si un usuario puede editar una sesión de asistencia.
    """
    if not user.is_authenticated:
        return False
    if user.is_superuser or user.is_staff:
        return True
    if "change_attendancesession" in get_perms(user, session):
        return True
    # Si el docente es quien tomó la sesión
    if session.taken_by_id == user.id:
        return True
    return False


def can_user_close_session(user: User, session: AttendanceSession) -> bool:
    """
    Permite cerrar una sesión solo a docentes responsables o personal administrativo.
    """
    if not user.is_authenticated:
        return False
    if user.is_superuser or user.is_staff:
        return True
    return session.taken_by_id == user.id


def can_user_edit_record(user: User, record: AttendanceRecord) -> bool:
    """
    Determina si un usuario puede modificar un registro de asistencia.
    """
    session = record.session
    return can_user_edit_session(user, session)
