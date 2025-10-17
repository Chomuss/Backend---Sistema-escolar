
# apps/evaluaciones/serializers.py
from __future__ import annotations

from decimal import Decimal
from typing import Any

from rest_framework import serializers

from .models import Evaluation, EvaluationGrade, GradeStatus, PeriodClosure


# ===============================
# Helpers
# ===============================
def _to_bool(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    return str(value).strip().lower() in {"1", "true", "t", "yes", "y", "si", "sí"}


def parse_course_subject_nk(nk: str) -> dict[str, Any]:
    try:
        periodo_key, grade_str, section, subject_code = nk.split("|")
        grade = int(grade_str)
    except Exception:
        raise serializers.ValidationError(
            "Formato inválido de course_subject_nk. Use 'PERIODO|GRADO|SECCION|SUBJECT_CODE', ej.: '2025|10|B|MAT1'."
        )

    from academico.models import AcademicPeriod, Course, CourseSubject, Subject

    period_obj = AcademicPeriod.objects.filter(name=periodo_key).first() or \
                 AcademicPeriod.objects.filter(id__iexact=periodo_key).first()
    if not period_obj:
        raise serializers.ValidationError("Periodo no encontrado (use ID o name).")

    subj = Subject.objects.filter(code=subject_code).first()
    if not subj:
        raise serializers.ValidationError("Asignatura no encontrada para SUBJECT_CODE.")

    course = Course.objects.filter(period=period_obj, grade=grade, section=section.upper()).first()
    if not course:
        raise serializers.ValidationError("Curso no encontrado para PERIODO/GRADO/SECCION.")

    cs = CourseSubject.objects.filter(course=course, subject=subj).first()
    if not cs:
        raise serializers.ValidationError("CourseSubject no encontrado para el curso/asignatura indicados.")

    return {"course_subject": cs, "period": period_obj}


# ===============================
# Evaluaciones
# ===============================
class EvaluationReadSerializer(serializers.ModelSerializer):
    course_label = serializers.CharField(source="course_subject.course.label", read_only=True)
    subject_name = serializers.CharField(source="course_subject.subject.name", read_only=True)
    subject_code = serializers.CharField(source="course_subject.subject.code", read_only=True)
    period_label = serializers.CharField(source="period.name", read_only=True)
    grades_count = serializers.IntegerField(source="grades.count", read_only=True)
    is_open = serializers.SerializerMethodField()

    class Meta:
        model = Evaluation
        fields = [
            "id", "course_subject", "course_label", "subject_name", "subject_code",
            "period", "period_label", "title", "type", "date", "weight",
            "is_published", "is_locked", "notes", "attachment",
            "avg_cache", "grades_count", "is_open",
            "created_at", "updated_at"
        ]

    def get_is_open(self, obj):
        return not obj.is_locked


class EvaluationWriteSerializer(serializers.ModelSerializer):
    course_subject_nk = serializers.CharField(required=False, write_only=True)
    period_name = serializers.CharField(required=False, write_only=True)

    class Meta:
        model = Evaluation
        fields = [
            "id", "course_subject", "course_subject_nk",
            "period", "period_name",
            "title", "type", "date", "weight",
            "is_published", "is_locked", "notes", "attachment",
        ]
        read_only_fields = ("is_locked",)

    def validate(self, attrs):
        from django.db.models import Sum

        nk = attrs.pop("course_subject_nk", None)
        p_name = attrs.pop("period_name", None)

        cs = attrs.get("course_subject", getattr(self.instance, "course_subject", None))
        period = attrs.get("period", getattr(self.instance, "period", None))

        if nk:
            resolved = parse_course_subject_nk(nk)
            cs = resolved["course_subject"]
            period = resolved["period"]
            attrs["course_subject"] = cs
            attrs["period"] = period

        if p_name and not attrs.get("period"):
            from academico.models import AcademicPeriod
            p = AcademicPeriod.objects.filter(name=p_name).first()
            if not p:
                raise serializers.ValidationError("Periodo no encontrado por 'period_name'.")
            attrs["period"] = p
            period = p

        if cs and period:
            if period.id != cs.course.period_id:
                raise serializers.ValidationError("El período no coincide con el del Curso–Asignatura.")

        weight = attrs.get("weight", getattr(self.instance, "weight", None))
        if weight is not None:
            if weight < 0 or weight > 100:
                raise serializers.ValidationError("La ponderación debe estar entre 0 y 100.")

            existing = Evaluation.objects.filter(course_subject=cs, period=period)
            if self.instance:
                existing = existing.exclude(pk=self.instance.pk)
            total = (existing.aggregate(s=Sum("weight"))["s"] or Decimal("0.0")) + weight
            if total > Decimal("100.0"):
                raise serializers.ValidationError(f"La suma de ponderaciones excede el 100% (actual: {total}%).")

        date = attrs.get("date", getattr(self.instance, "date", None))
        if period and date:
            if not (period.start_date <= date <= period.end_date):
                raise serializers.ValidationError("La fecha debe estar dentro del período académico.")

        return attrs


# ===============================
# Notas de Evaluación
# ===============================
class EvaluationGradeReadSerializer(serializers.ModelSerializer):
    student_display = serializers.SerializerMethodField()
    status_label = serializers.SerializerMethodField()
    course_average = serializers.DecimalField(max_digits=5, decimal_places=2, read_only=True)

    class Meta:
        model = EvaluationGrade
        fields = [
            "id", "evaluation", "student", "student_display",
            "grade", "status", "status_label", "comment",
            "course_average",
            "created_at", "updated_at"
        ]

    def get_student_display(self, obj):
        try:
            return str(obj.student)
        except Exception:
            return obj.student_id

    def get_status_label(self, obj):
        return GradeStatus(obj.status).label


class EvaluationGradeWriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = EvaluationGrade
        fields = ["id", "evaluation", "student", "grade", "status", "comment"]

    def validate(self, attrs):
        grade = attrs.get("grade", getattr(self.instance, "grade", None))
        status = attrs.get("status", getattr(self.instance, "status", GradeStatus.VIGENTE))
        if grade is not None and (grade < Decimal("1.0") or grade > Decimal("7.0")):
            raise serializers.ValidationError("La nota debe estar entre 1.0 y 7.0.")
        if status not in GradeStatus.values:
            raise serializers.ValidationError("Estado de nota inválido.")
        return attrs


class EvaluationGradeBulkItemSerializer(serializers.Serializer):
    evaluation = serializers.IntegerField()
    student = serializers.IntegerField()
    grade = serializers.DecimalField(max_digits=4, decimal_places=1)
    status = serializers.ChoiceField(choices=GradeStatus.choices, default=GradeStatus.VIGENTE)
    comment = serializers.CharField(required=False, allow_blank=True, max_length=240)


class EvaluationGradeBulkResultSerializer(serializers.Serializer):
    ok_ids = serializers.ListField(child=serializers.IntegerField(), read_only=True)
    errors = serializers.ListField(child=serializers.DictField(), read_only=True)


# ===============================
# Cierre de Periodos
# ===============================
class PeriodClosureReadSerializer(serializers.ModelSerializer):
    course_label = serializers.CharField(source="course_subject.course.label", read_only=True)
    subject_name = serializers.CharField(source="course_subject.subject.name", read_only=True)
    period_label = serializers.CharField(source="period.name", read_only=True)
    status_label = serializers.SerializerMethodField()
    status_color = serializers.SerializerMethodField()

    class Meta:
        model = PeriodClosure
        fields = [
            "id", "course_subject", "course_label", "subject_name",
            "period", "period_label",
            "is_closed", "closed_by", "closed_at",
            "weights_sum_snapshot", "weights_exact_100",
            "notes", "status_label", "status_color",
            "created_at", "updated_at"
        ]

    def get_status_label(self, obj):
        return "Cerrado" if obj.is_closed else "Abierto"

    def get_status_color(self, obj):
        return "#28a745" if obj.is_closed else "#ffc107"


class PeriodClosureWriteSerializer(serializers.ModelSerializer):
    course_subject_nk = serializers.CharField(required=False, write_only=True)
    period_name = serializers.CharField(required=False, write_only=True)

    class Meta:
        model = PeriodClosure
        fields = [
            "id", "course_subject", "course_subject_nk",
            "period", "period_name",
            "is_closed", "notes"
        ]
        read_only_fields = ("is_closed",)

    def validate(self, attrs):
        nk = attrs.pop("course_subject_nk", None)
        p_name = attrs.pop("period_name", None)

        cs = attrs.get("course_subject", getattr(self.instance, "course_subject", None))
        period = attrs.get("period", getattr(self.instance, "period", None))

        if nk:
            resolved = parse_course_subject_nk(nk)
            cs = resolved["course_subject"]
            period = resolved["period"]
            attrs["course_subject"] = cs
            attrs["period"] = period

        if p_name and not attrs.get("period"):
            from academico.models import AcademicPeriod
            p = AcademicPeriod.objects.filter(name=p_name).first()
            if not p:
                raise serializers.ValidationError("Periodo no encontrado por 'period_name'.")
            attrs["period"] = p
            period = p

        if cs and period and period.id != cs.course.period_id:
            raise serializers.ValidationError("El período no coincide con el del Curso–Asignatura.")

        qs = PeriodClosure.objects.filter(course_subject=cs, period=period)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if cs and period and qs.exists():
            raise serializers.ValidationError("Ya existe un registro de cierre para este Curso–Asignatura en el período.")
        return attrs
