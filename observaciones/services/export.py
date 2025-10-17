from __future__ import annotations

from typing import Any

from django.template.loader import render_to_string
from django.utils.html import escape

from ..models import Observation


def redact_if_needed(text: str, can_view_sensitive: bool) -> str:
    if can_view_sensitive:
        return text
    return "[contenido sensible oculto]"

def render_observation_html(*, observation: Observation, can_view_sensitive: bool) -> str:
    ctx: dict[str, Any] = {
        "obs": observation,
        "title": escape(observation.title),
        "summary": redact_if_needed(escape(observation.summary), can_view_sensitive),
        "occurred_at": observation.occurred_at,
        "type_label": observation.get_type_display(),
        "severity_label": observation.get_severity_display(),
        "author": getattr(observation.author, "username", ""),
        "course": str(observation.course) if observation.course_id else "",
        "sensitive": observation.sensitive,
        "visibility_scope": observation.get_visibility_scope_display(),
        "details": observation.details or {},
        "tags": list(observation.tags.values_list("name", flat=True)),
    }
    try:
        return render_to_string("observaciones/reporte.html", ctx)
    except Exception:
        items = "\n".join(f"<li><b>{k}</b>: {escape(str(v))}</li>" for k, v in ctx["details"].items())
        tags = ", ".join(ctx["tags"])
        return f"""
        <html><body>
            <h2>Observación #{observation.id} - {ctx['title']}</h2>
            <p><b>Alumno:</b> {escape(str(observation.student))} | <b>Curso:</b> {escape(ctx['course'])}</p>
            <p><b>Tipo:</b> {ctx['type_label']} | <b>Severidad:</b> {ctx['severity_label']}</p>
            <p><b>Fecha:</b> {ctx['occurred_at']}</p>
            <p><b>Autor:</b> {escape(ctx['author'])}</p>
            <p><b>Sensible:</b> {"Sí" if ctx["sensitive"] else "No"} | <b>Visibilidad:</b> {ctx["visibility_scope"]}</p>
            <hr>
            <h3>Descripción</h3>
            <p>{ctx['summary']}</p>
            <h3>Detalles</h3>
            <ul>{items}</ul>
            <h4>Etiquetas:</h4>
            <p>{escape(tags)}</p>
        </body></html>
        """
