from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone


# ==============================
# QuerySets / Managers
# ==============================
class AcademicPeriodQS(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)

    def current(self):
        return self.active().first()

class AcademicPeriodManager(models.Manager):
    def get_queryset(self):
        return AcademicPeriodQS(self.model, using=self._db)

    def active(self):
        return self.get_queryset().active()

    def current(self):
        return self.get_queryset().current()

class CourseQS(models.QuerySet):
    def active(self):
        return self.filter(is_active=True)

class CourseManager(models.Manager):
    def get_queryset(self):
        return CourseQS(self.model, using=self._db)

    def active(self):
        return self.get_queryset().active()


# ==============================
# Base
# ==============================
class TimeStampedModel(models.Model):
    created_at = models.DateTimeField("Creado en", auto_now_add=True)
    updated_at = models.DateTimeField("Actualizado en", auto_now=True)
    class Meta:
        abstract = True


# ==============================
# Catálogos académicos
# ==============================
class AcademicPeriod(TimeStampedModel):
    name = models.CharField("Nombre", max_length=50, unique=True,
                            help_text='Ej.: "2025" o "2025 - Semestre 1".')
    start_date = models.DateField("Fecha inicio")
    end_date = models.DateField("Fecha fin")
    is_active = models.BooleanField("Activo", default=False)

    objects = AcademicPeriodManager()

    class Meta:
        verbose_name = "Periodo Académico"
        verbose_name_plural = "Periodos Académicos"
        ordering = ["-start_date", "name"]
        db_table = "acad_period"
        constraints = [
            models.CheckConstraint(
                check=models.Q(end_date__gte=models.F("start_date")),
                name="ck_periodo_fechas_validas",
            ),
            models.UniqueConstraint(
                fields=["is_active"],
                name="uq_periodo_unico_activo",
                condition=models.Q(is_active=True),
            ),
        ]

    def clean(self):
        if self.end_date and self.start_date and self.end_date < self.start_date:
            raise ValidationError("La fecha fin no puede ser anterior a la fecha inicio.")
        if self.is_active:
            qs = AcademicPeriod.objects.active()
            if self.pk:
                qs = qs.exclude(pk=self.pk)
            if qs.exists():
                raise ValidationError("Ya existe otro período activo.")

    def __str__(self):
        return self.name


class Grade(models.IntegerChoices):
    PRE_K = 0, "Pre-Kínder"
    K = 1, "Kínder"
    G1 = 2, "1° Básico"
    G2 = 3, "2° Básico"
    G3 = 4, "3° Básico"
    G4 = 5, "4° Básico"
    G5 = 6, "5° Básico"
    G6 = 7, "6° Básico"
    G7 = 8, "7° Básico"
    G8 = 9, "8° Básico"
    G9 = 10, "1° Medio"
    G10 = 11, "2° Medio"
    G11 = 12, "3° Medio"
    G12 = 13, "4° Medio"


class Course(TimeStampedModel):
    period = models.ForeignKey(
        AcademicPeriod, on_delete=models.PROTECT, related_name="courses", verbose_name="Periodo"
    )
    grade = models.PositiveSmallIntegerField(
        "Nivel",
        choices=Grade.choices,
        validators=[MinValueValidator(0), MaxValueValidator(13)],
    )
    section = models.CharField(
        "Sección",
        max_length=2,
        validators=[RegexValidator(r"^[A-Za-z0-9]{1,2}$", "Use 1–2 caracteres alfanuméricos.")],
    )
    alias = models.CharField("Alias visible", max_length=20, blank=True,
                             help_text='Opcional: ej. "1°B Tarde".')
    capacity = models.PositiveSmallIntegerField("Cupos", default=45,
                                                validators=[MinValueValidator(1), MaxValueValidator(60)])
    homeroom_teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="homeroom_courses", verbose_name="Profesor Jefe",
    )
    is_active = models.BooleanField("Activo", default=True)

    objects = CourseManager()

    class Meta:
        verbose_name = "Curso"
        verbose_name_plural = "Cursos"
        ordering = ["period__start_date", "grade", "section"]
        db_table = "acad_course"
        constraints = [
            models.UniqueConstraint(
                fields=["period", "grade", "section"],
                name="uq_course_period_grade_section",
            ),
        ]
        indexes = [
            models.Index(fields=["period", "grade", "section"], name="ix_course_period_grade_section"),
            models.Index(fields=["is_active"], name="ix_course_active"),
        ]

    def save(self, *args, **kwargs):
        if self.section:
            self.section = self.section.upper()
        super().save(*args, **kwargs)

    @property
    def label(self) -> str:
        base = self.get_grade_display()
        return self.alias or f"{base} {self.section}"

    def __str__(self):
        return f"{self.label} · {self.period}"


class SubjectArea(models.TextChoices):
    LENGUAJE = "LEN", "Lenguaje y Comunicación"
    MATEMATICAS = "MAT", "Matemáticas"
    CIENCIAS = "CIE", "Ciencias Naturales"
    HISTORIA = "HIS", "Historia y Cs. Sociales"
    INGLES = "ING", "Inglés"
    ARTES = "ART", "Artes"
    EDUC_FISICA = "EFI", "Educación Física"
    TECNOLOGIA = "TEC", "Tecnología"
    ORIENTACION = "ORI", "Orientación"
    OTRO = "OTR", "Otro"


class Subject(TimeStampedModel):
    code = models.CharField("Código", max_length=12, unique=True,
                            help_text="Ej.: MAT1, LEN3. Usado en reportes y planificaciones.")
    name = models.CharField("Nombre", max_length=100, unique=True)
    short_name = models.CharField("Nombre corto", max_length=30, unique=True)
    area = models.CharField("Área", max_length=3, choices=SubjectArea.choices, default=SubjectArea.OTRO)
    is_elective = models.BooleanField("Es optativa", default=False)
    active = models.BooleanField("Activa", default=True)

    class Meta:
        verbose_name = "Asignatura"
        verbose_name_plural = "Asignaturas"
        ordering = ["name"]
        db_table = "acad_subject"
        indexes = [
            models.Index(fields=["area", "active"], name="ix_subject_area_active"),
        ]

    def __str__(self):
        return f"{self.name} ({self.code})"


class CourseSubject(TimeStampedModel):
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name="course_subjects",
        verbose_name="Curso"
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.PROTECT,
        related_name="course_subjects",
        verbose_name="Asignatura"
    )
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="teaching_subjects",
        verbose_name="Docente responsable"
    )
    students = models.ManyToManyField(
    "academico.Student",
    related_name="courses",
    verbose_name="Estudiantes del curso",
    blank=True,
    )
    weekly_hours = models.PositiveSmallIntegerField(
        "Horas semanales",
        default=2,
        validators=[MinValueValidator(1), MaxValueValidator(20)]
    )
    is_elective = models.BooleanField(
        "Optativa en este curso",
        default=False
    )
    active = models.BooleanField(
        "Activo",
        default=True
    )

    class Meta:
        verbose_name = "Asignatura por Curso"
        verbose_name_plural = "Asignaturas por Curso"
        ordering = [
            "course__period__start_date",
            "course__grade",
            "course__section",
            "subject__name",
        ]
        db_table = "acad_course_subject"
        constraints = [
            models.UniqueConstraint(
                fields=["course", "subject"],
                name="uq_course_subject_unique",
            ),
            models.CheckConstraint(
                check=models.Q(weekly_hours__gte=1),
                name="ck_cs_weekly_hours_pos",
            ),
        ]
        indexes = [
            models.Index(fields=["course", "active"], name="ix_cs_course_active"),
            models.Index(fields=["teacher"], name="ix_cs_teacher"),
        ]

    def __str__(self):
        teacher_name = f" · {self.teacher.get_full_name()}" if self.teacher else ""
        return f"{self.course} · {self.subject.short_name}{teacher_name}"


class TeacherRole(models.TextChoices):
    TITULAR = "TIT", "Titular"
    SUPLENTE = "SUP", "Suplente"
    COTEACH = "CO", "Co-docente"


class TeacherAssignment(TimeStampedModel):
    course_subject = models.ForeignKey(
        CourseSubject, on_delete=models.CASCADE, related_name="teacher_assignments", verbose_name="Curso–Asignatura"
    )
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="teaching_assignments", verbose_name="Docente"
    )
    role = models.CharField("Rol", max_length=3, choices=TeacherRole.choices, default=TeacherRole.TITULAR)
    start_date = models.DateField("Inicio", default=timezone.now)
    end_date = models.DateField("Fin", null=True, blank=True)

    class Meta:
        verbose_name = "Asignación de Docente"
        verbose_name_plural = "Asignaciones de Docentes"
        ordering = ["-start_date"]
        db_table = "acad_teacher_assignment"
        constraints = [
            models.UniqueConstraint(
                fields=["course_subject", "teacher", "start_date"],
                name="uq_ta_unique_by_start",
            ),
            models.CheckConstraint(
                check=models.Q(end_date__isnull=True) | models.Q(end_date__gte=models.F("start_date")),
                name="ck_ta_dates_valid",
            ),
        ]
        indexes = [
            models.Index(fields=["teacher", "start_date"], name="ix_ta_teacher_start"),
        ]

    @property
    def is_active(self) -> bool:
        today = timezone.localdate()
        return (self.start_date <= today) and (self.end_date is None or self.end_date >= today)

    def clean(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValidationError("La fecha de fin no puede ser anterior al inicio.")

    def __str__(self):
        return f"{self.teacher} → {self.course_subject} ({self.get_role_display()})"


class AcademicEventType(models.TextChoices):
    FERIADO = "FER", "Feriado"
    REUNION = "REU", "Reunión"
    PRUEBA_GLOBAL = "PRU", "Evaluación Institucional"
    OTRO = "OTR", "Otro"


class AcademicCalendarEvent(TimeStampedModel):
    period = models.ForeignKey(AcademicPeriod, on_delete=models.CASCADE, related_name="calendar_events", verbose_name="Periodo")
    title = models.CharField("Título", max_length=120)
    event_type = models.CharField("Tipo", max_length=3, choices=AcademicEventType.choices, default=AcademicEventType.OTRO)
    start = models.DateTimeField("Inicio")
    end = models.DateTimeField("Fin")
    location = models.CharField("Lugar", max_length=120, blank=True, default="")
    notes = models.TextField("Notas", blank=True, default="")

    class Meta:
        verbose_name = "Evento Académico"
        verbose_name_plural = "Eventos Académicos"
        ordering = ["start"]
        db_table = "acad_calendar_event"
        constraints = [
            models.CheckConstraint(check=models.Q(end__gte=models.F("start")), name="ck_event_datetime_valid"),
        ]
        indexes = [
            models.Index(fields=["period", "start", "event_type"], name="ix_event_period_start_type"),
        ]

    def clean(self):
        if self.end < self.start:
            raise ValidationError("La fecha/hora de fin no puede ser anterior al inicio.")

    def __str__(self):
        return f"{self.title} — {self.period}"


# ==============================
# Estudiantes y Matrículas
# ==============================
class Gender(models.TextChoices):
    MASCULINO = "M", "Masculino"
    FEMENINO = "F", "Femenino"
    OTRO = "O", "Otro/Prefiere no decir"

# ==============================
# Nivel de riesgo académico
# ==============================
class AcademicRisk(models.TextChoices):
    BAJO = "BAJO", "Bajo"
    MEDIO = "MEDIO", "Medio"
    ALTO = "ALTO", "Alto"

class Student(TimeStampedModel):
    # Identificación
    rut = models.CharField("RUT", max_length=12, unique=True, null=True, blank=True,
                           help_text="Formato libre, validación externa opcional.")
    first_name = models.CharField("Nombres", max_length=100)
    last_name = models.CharField("Apellidos", max_length=100)
    middle_name = models.CharField("Segundo nombre", max_length=100, blank=True, default="")

    # Datos personales de referencia (opcionales)
    birth_date = models.DateField("Fecha de nacimiento", null=True, blank=True)
    gender = models.CharField("Género", max_length=1, choices=Gender.choices, blank=True, default="")
    email = models.EmailField("Email", blank=True, default="")
    phone = models.CharField("Teléfono", max_length=20, blank=True, default="")
    address = models.CharField("Dirección", max_length=200, blank=True, default="")

    # Relación con apoderados/guardianes (usuarios del sistema)
    guardians = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="students_guarded",
        blank=True,
        verbose_name="Apoderados/Guardianes",
    )

    # Estado
    is_active = models.BooleanField("Activo", default=True)
    risk_level = models.CharField(
        "Nivel de riesgo académico",
        max_length=10,
        choices=AcademicRisk.choices,
        default=AcademicRisk.BAJO,
        help_text="Se actualiza automáticamente según el porcentaje de ausencias injustificadas."
    )

    class Meta:
        verbose_name = "Estudiante"
        verbose_name_plural = "Estudiantes"
        db_table = "acad_student"
        ordering = ["last_name", "first_name", "id"]
        indexes = [
            models.Index(fields=["is_active"], name="ix_student_active"),
            models.Index(fields=["last_name", "first_name"], name="ix_student_name"),
            models.Index(fields=["risk_level"], name="ix_student_risk"),
        ]

    @property
    def full_name(self) -> str:
        parts = [self.first_name, self.middle_name, self.last_name]
        return " ".join([p for p in parts if p]).strip()

    def __str__(self) -> str:
        base = self.full_name or f"#{self.pk}"
        return f"{base} ({self.rut})" if self.rut else base

    @property
    def current_enrollment(self):
        """
        Retorna la matrícula activa más reciente (si existe).
        """
        return self.enrollments.filter(is_active=True).order_by("-start_date", "-id").first()

    @property
    def current_course(self):
        """
        Curso actual del estudiante (según matrícula activa).
        """
        e = self.current_enrollment
        return e.course if e else None


class Enrollment(TimeStampedModel):
    """
    Matrícula del estudiante en un curso (por período).
    Regla de negocio: sólo UNA matrícula activa por estudiante.
    """
    student = models.ForeignKey(
        Student, on_delete=models.CASCADE, related_name="enrollments", verbose_name="Estudiante"
    )
    course = models.ForeignKey(
        Course, on_delete=models.PROTECT, related_name="enrollments", verbose_name="Curso"
    )
    start_date = models.DateField("Inicio", default=timezone.now)
    end_date = models.DateField("Fin", null=True, blank=True)
    is_active = models.BooleanField("Activa", default=True)
    notes = models.CharField("Notas", max_length=255, blank=True, default="")

    class Meta:
        verbose_name = "Matrícula"
        verbose_name_plural = "Matrículas"
        db_table = "acad_enrollment"
        ordering = ["-start_date", "-id"]
        constraints = [
            # Fechas válidas
            models.CheckConstraint(
                check=models.Q(end_date__isnull=True) | models.Q(end_date__gte=models.F("start_date")),
                name="ck_enroll_dates_valid",
            ),
            # Única matrícula activa por estudiante (independiente del curso)
            models.UniqueConstraint(
                fields=["student"],
                name="uq_student_only_one_active_enrollment",
                condition=models.Q(is_active=True),
            ),
            # Evitar duplicar misma matrícula con igual inicio
            models.UniqueConstraint(
                fields=["student", "course", "start_date"],
                name="uq_enroll_unique_by_start",
            ),
        ]
        indexes = [
            models.Index(fields=["student", "is_active"], name="ix_enroll_student_active"),
            models.Index(fields=["course", "is_active"], name="ix_enroll_course_active"),
        ]

    def clean(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValidationError("La fecha de fin no puede ser anterior al inicio.")

    def __str__(self):
        return f"{self.student.full_name} → {self.course} ({'Activa' if self.is_active else 'Inactiva'})"
