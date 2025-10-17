from __future__ import annotations

from typing import Any

from django.utils.html import escape

from ..choices import TemplateFormat


def render_plain(template: str, context: dict[str, Any]) -> str:
    safe_ctx = {k: ("" if v is None else str(v)) for k, v in context.items()}
    try:
        return template.format(**safe_ctx)
    except Exception:
        return template

def render_markdown(md: str, context: dict[str, Any]) -> str:
    return render_plain(md, context)

def render_html(html: str, context: dict[str, Any]) -> str:
    safe_ctx = {k: escape("" if v is None else str(v)) for k, v in context.items()}
    try:
        return html.format(**safe_ctx)
    except Exception:
        return html

def render_json(template: str, context: dict[str, Any]) -> dict[str, Any]:
    return dict(context)

def render_body(fmt: str, body: str, context: dict[str, Any]) -> str:
    if fmt == TemplateFormat.PLAIN:
        return render_plain(body, context)
    if fmt == TemplateFormat.MARKDOWN:
        return render_markdown(body, context)
    if fmt == TemplateFormat.HTML:
        return render_html(body, context)
    # JSON no devuelve string
    return ""
