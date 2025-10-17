# apps/pda/services/export.py
from __future__ import annotations

import csv
from collections.abc import Iterable
from io import StringIO

from ..models import Session, SupportPlan


def export_sessions_csv(qs: Iterable[Session]) -> str:
    headers = ["id", "student", "professional", "type", "status", "start", "end", "room", "plan_id", "referral_id"]
    buf = StringIO()
    w = csv.writer(buf)
    w.writerow(headers)
    for s in qs:
        w.writerow([
            s.id,
            str(s.referral.student),
            (s.professional.get_full_name() or s.professional.username) if s.professional_id else "",
            s.get_type_display(),
            s.get_status_display(),
            s.start.isoformat(),
            s.end.isoformat(),
            s.room.short_label() if s.room_id else "",
            s.plan_id or "",
            s.referral_id,
        ])
    return buf.getvalue()


def export_plan_summary_txt(plan: SupportPlan) -> str:
    lines = []
    lines.append(f"Plan (PIA) #{plan.id}")
    lines.append(f"Estudiante: {plan.referral.student}")
    lines.append(f"Estado: {plan.get_status_display()}")
    if plan.start_date:
        lines.append(f"Inicio: {plan.start_date}")
    if plan.end_date:
        lines.append(f"Término: {plan.end_date}")
    lines.append("")
    lines.append("Objetivos:")
    for o in plan.objectives.all().order_by("created_at"):
        lines.append(f"- [{o.get_status_display()}] {o.title} ({o.domain}) – meta {o.target or '-'} {o.metric_unit}")
    lines.append("")
    lines.append("Recomendaciones/Notas:")
    if plan.notes:
        lines.append(plan.notes.strip())
    return "\n".join(lines)
