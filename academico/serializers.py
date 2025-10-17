# apps/academico/serializers.py
from typing import Any

from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import (
    AcademicCalendarEvent,
    AcademicPeriod,
    Course,
    CourseSubject,
    Enrollment,
    Grade,
    Student,
    Subject,
    SubjectArea,
    TeacherAssignment,
)

User = get_user_model()

# ---------------------------
# Helpers
# ---------------------------
def parse_course_nk(nk: str) -> dict[str, Any]:
    try:
        period_key, grade_str, section = nk.split("|")
        grade = int(grade_str)
    except Exception:
        raise serializers.ValidationError("Formato inválido de course_nk. Use 'PERIODO|GRADE|SECTION', ej.: '2025|10|B'.")

    # Resolver periodo por ID o por nombre
    period_obj = None
    if period_key.isdigit():
        period_obj = AcademicPeriod.objects.filter(id=int(period_key)).first()
    if not period_obj:
        period_obj = AcademicPeriod.objects.filter(name=period_key).first()
    if not period_obj:
        raise serializers.ValidationError("Periodo no encontrado (use ID o name).")

    return {"period": period_obj, "grade": grade, "section": section.upper()}


# ---------------------------
# AcademicPeriod
# ---------------------------
class AcademicPeriodSerializer(serializers.ModelSerializer):
    class Meta:
        model = AcademicPeriod
        fields = "__all__"

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        is_active = attrs.get("is_active", getattr(self.instance, "is_active", False))
        if end and start and end < start:
            raise serializers.ValidationError("La fecha fin no puede ser anterior a la fecha inicio.")
        if is_active:
            qs = AcademicPeriod.objects.active()
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError("Ya existe otro período activo.")
        return attrs


# ---------------------------
# Subject
# ---------------------------
class SubjectSerializer(serializers.ModelSerializer):
    area_label = serializers.SerializerMethodField()

    class Meta:
        model = Subject
        fields = ["id", "code", "name", "short_name", "area", "area_label", "is_elective", "active", "created_at", "updated_at"]

    def get_area_label(self, obj):
        return SubjectArea(obj.area).label


# ---------------------------
# Course (Read / Write)
# ---------------------------
class CourseReadSerializer(serializers.ModelSerializer):
    period_label = serializers.CharField(source="period.name", read_only=True)
    grade_label = serializers.SerializerMethodField()
    label = serializers.CharField(read_only=True)

    class Meta:
        model = Course
        fields = ["id", "period", "period_label", "grade", "grade_label", "section",
                  "alias", "capacity", "homeroom_teacher", "is_active", "label",
                  "created_at", "updated_at"]

    def get_grade_label(self, obj):
        try:
            return Grade(obj.grade).label
        except Exception:
            return str(obj.grade)


class CourseWriteSerializer(serializers.ModelSerializer):
    course_nk = serializers.CharField(required=False, write_only=True)

    class Meta:
        model = Course
        fields = ["id", "period", "grade", "section", "alias", "capacity", "homeroom_teacher", "is_active", "course_nk"]

    def validate(self, attrs):
        nk = attrs.pop("course_nk", None)
        if nk:
            resolved = parse_course_nk(nk)
            attrs.update(resolved)

        period = attrs.get("period", getattr(self.instance, "period", None))
        grade = attrs.get("grade", getattr(self.instance, "grade", None))
        section = (attrs.get("section", getattr(self.instance, "section", "")) or "").upper()
        if period and grade is not None and section:
            qs = Course.objects.filter(period=period, grade=grade, section=section)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError("Ya existe un curso con ese Periodo/Nivel/Sección.")
        return attrs

    def create(self, validated_data):
        return super().create(validated_data)

    def update(self, instance, validated_data):
        return super().update(instance, validated_data)


# ---------------------------
# CourseSubject (Read / Write)
# ---------------------------
class CourseSubjectReadSerializer(serializers.ModelSerializer):
    course_label = serializers.CharField(source="course.label", read_only=True)
    subject_name = serializers.CharField(source="subject.name", read_only=True)
    period = serializers.PrimaryKeyRelatedField(source="course.period", read_only=True)
    period_label = serializers.CharField(source="course.period.name", read_only=True)

    class Meta:
        model = CourseSubject
        fields = ["id", "course", "course_label", "subject", "subject_name",
                  "weekly_hours", "is_elective", "active", "period", "period_label",
                  "created_at", "updated_at"]


class CourseSubjectWriteSerializer(serializers.ModelSerializer):
    subject_code = serializers.CharField(required=False, write_only=True)
    course_nk = serializers.CharField(required=False, write_only=True)

    class Meta:
        model = CourseSubject
        fields = ["id", "course", "course_nk", "subject", "subject_code", "weekly_hours", "is_elective", "active"]

    def validate(self, attrs):
        nk = attrs.pop("course_nk", None)
        if nk and not attrs.get("course"):
            resolved = parse_course_nk(nk)
            course = Course.objects.filter(
                period=resolved["period"], grade=resolved["grade"], section=resolved["section"]
            ).first()
            if not course:
                raise serializers.ValidationError("Course no encontrado para el course_nk proporcionado.")
            attrs["course"] = course

        subject_code = attrs.pop("subject_code", None)
        if subject_code and not attrs.get("subject"):
            subject = Subject.objects.filter(code=subject_code).first()
            if not subject:
                raise serializers.ValidationError("Subject no encontrado para el subject_code proporcionado.")
            attrs["subject"] = subject

        course = attrs.get("course", getattr(self.instance, "course", None))
        subject = attrs.get("subject", getattr(self.instance, "subject", None))
        if not course or not subject:
            raise serializers.ValidationError("Debe especificar 'course' y 'subject' (o 'course_nk' / 'subject_code').")

        if not course.is_active:
            raise serializers.ValidationError("El curso está inactivo; no se puede asignar asignaturas.")
        if not subject.active:
            raise serializers.ValidationError("La asignatura está inactiva; no se puede asignar.")

        qs = CourseSubject.objects.filter(course=course, subject=subject)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Ya existe esta asignatura en el curso indicado.")
        
        wh = attrs.get("weekly_hours", getattr(self.instance, "weekly_hours", None))
        if wh is not None and (wh < 1 or wh > 20):
            raise serializers.ValidationError("Horas semanales deben estar entre 1 y 20.")
        return attrs


# ---------------------------
# TeacherAssignment
# ---------------------------
class TeacherAssignmentSerializer(serializers.ModelSerializer):
    course = serializers.PrimaryKeyRelatedField(source="course_subject.course", read_only=True)
    subject = serializers.PrimaryKeyRelatedField(source="course_subject.subject", read_only=True)
    is_active = serializers.SerializerMethodField()

    class Meta:
        model = TeacherAssignment
        fields = ["id", "course_subject", "course", "subject", "teacher", "role",
                  "start_date", "end_date", "is_active", "created_at", "updated_at"]

    def get_is_active(self, obj):
        return obj.is_active

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        cs = attrs.get("course_subject", getattr(self.instance, "course_subject", None))
        teacher = attrs.get("teacher", getattr(self.instance, "teacher", None))

        if end and start and end < start:
            raise serializers.ValidationError("La fecha de fin no puede ser anterior al inicio.")

        # No duplicar asignación exacta misma fecha de inicio
        if cs and teacher and start:
            qs = TeacherAssignment.objects.filter(course_subject=cs, teacher=teacher, start_date=start)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError("El docente ya tiene asignación en ese curso-asignatura con esa fecha de inicio.")
        return attrs


# ---------------------------
# Academic Calendar
# ---------------------------
class AcademicCalendarEventSerializer(serializers.ModelSerializer):
    period_label = serializers.CharField(source="period.name", read_only=True)

    class Meta:
        model = AcademicCalendarEvent
        fields = ["id", "period", "period_label", "title", "event_type", "start", "end", "location", "notes",
                  "created_at", "updated_at"]

    def validate(self, attrs):
        start = attrs.get("start", getattr(self.instance, "start", None))
        end   = attrs.get("end", getattr(self.instance, "end", None))
        if end and start and end < start:
            raise serializers.ValidationError("La fecha/hora de fin no puede ser anterior al inicio.")
        return attrs

# =====================================================
# ESTUDIANTES
# =====================================================
class StudentSerializer(serializers.ModelSerializer):
    """
    Serializador principal de estudiantes.
    - Incluye guardianes (lectura/escritura).
    - Muestra el curso actual según matrícula activa.
    """
    full_name = serializers.CharField(read_only=True)
    guardian_names = serializers.SerializerMethodField()
    current_course = serializers.SerializerMethodField()
    current_course_label = serializers.SerializerMethodField()
    guardians = serializers.PrimaryKeyRelatedField(
        many=True, required=False, queryset=User.objects.all()
    )

    class Meta:
        model = Student
        fields = [
            "id",
            "rut",
            "first_name",
            "last_name",
            "middle_name",
            "birth_date",
            "gender",
            "email",
            "phone",
            "address",
            "guardians",            # write: IDs
            "guardian_names",       # read-only
            "is_active",
            "full_name",            # read-only
            "current_course",       # read-only (id o None)
            "current_course_label", # read-only (str o None)
            "created_at",
            "updated_at",
        ]

    def get_guardian_names(self, obj: Student) -> list[str]:
        return [
            (u.get_full_name() or u.username)
            for u in obj.guardians.all()
        ]

    def get_current_course(self, obj: Student) -> int | None:
        course = obj.current_course
        return course.id if course else None

    def get_current_course_label(self, obj: Student) -> str | None:
        course = obj.current_course
        return course.label if course else None

    def validate_email(self, value: str) -> str:
        value = (value or "").strip()
        if value and "@" not in value:
            raise serializers.ValidationError("Email inválido.")
        return value

    def validate(self, attrs: dict) -> dict:
        if "rut" in attrs and attrs["rut"]:
            attrs["rut"] = attrs["rut"].strip()
        return attrs


# =====================================================
# MATRÍCULAS
# =====================================================
class EnrollmentSerializer(serializers.ModelSerializer):
    """
    Serializador de matrículas (Enrollment).
    - Incluye nombre del estudiante y etiqueta del curso.
    - Valida fechas y unicidad de matrícula activa.
    """
    student_name = serializers.SerializerMethodField()
    course_label = serializers.SerializerMethodField()

    class Meta:
        model = Enrollment
        fields = [
            "id",
            "student",
            "student_name",
            "course",
            "course_label",
            "start_date",
            "end_date",
            "is_active",
            "notes",
            "created_at",
            "updated_at",
        ]

    def get_student_name(self, obj: Enrollment) -> str:
        return obj.student.full_name

    def get_course_label(self, obj: Enrollment) -> str:
        return obj.course.label

    def validate(self, attrs: dict) -> dict:
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if end and start and end < start:
            raise serializers.ValidationError("La fecha de fin no puede ser anterior al inicio.")

        student = attrs.get("student", getattr(self.instance, "student", None))
        is_active = attrs.get("is_active", getattr(self.instance, "is_active", True))
        if student and is_active:
            qs = Enrollment.objects.filter(student=student, is_active=True)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError("El estudiante ya posee una matrícula activa.")
        return attrs
