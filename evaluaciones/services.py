from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from django.db import models

from .models import Evaluation, EvaluationGrade, GradeStatus, PeriodClosure

Q = models.Q


class WeightsService:
    @staticmethod
    def weights_sum(course_subject_id: int, period_id: int) -> Decimal:
        s = (Evaluation.objects
             .filter(course_subject_id=course_subject_id, period_id=period_id)
             .aggregate(s=models.Sum("weight"))["s"] or Decimal("0"))
        return Decimal(s)

    @staticmethod
    def validate_lte_100(course_subject_id: int, period_id: int) -> tuple[Decimal, bool]:
        s = WeightsService.weights_sum(course_subject_id, period_id)
        return s, s <= Decimal("100.00")

    @staticmethod
    def is_exact_100(course_subject_id: int, period_id: int) -> bool:
        s = WeightsService.weights_sum(course_subject_id, period_id)
        return s == Decimal("100.00")


class AverageService:
    @staticmethod
    def recompute_evaluation_average(evaluation: Evaluation) -> Decimal | None:
        vals = (EvaluationGrade.objects
                .filter(evaluation=evaluation, status=GradeStatus.VIGENTE)
                .values_list("grade", flat=True))
        grades = [Decimal(g) for g in vals]
        if not grades:
            evaluation.avg_cache = None
            evaluation.save(update_fields=["avg_cache", "updated_at"])
            return None
        avg = (sum(grades) / Decimal(len(grades))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        evaluation.avg_cache = avg
        evaluation.save(update_fields=["avg_cache", "updated_at"])
        return avg

    @staticmethod
    def student_weighted_average(course_subject_id: int, period_id: int, student_id: int) -> Decimal | None:
        rows = (EvaluationGrade.objects
                .filter(evaluation__course_subject_id=course_subject_id,
                        evaluation__period_id=period_id,
                        student_id=student_id,
                        status=GradeStatus.VIGENTE)
                .values("grade", "evaluation__weight"))
        weights_sum = Decimal("0")
        acc = Decimal("0")
        for r in rows:
            w = Decimal(r["evaluation__weight"] or 0)
            g = Decimal(r["grade"])
            if w > 0:
                acc += g * w
                weights_sum += w
        if weights_sum == 0:
            return None
        avg = (acc / weights_sum).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return avg

    @staticmethod
    def course_subject_averages(course_subject_id: int, period_id: int) -> dict[int, Decimal | None]:
        student_ids = (EvaluationGrade.objects
                       .filter(evaluation__course_subject_id=course_subject_id,
                               evaluation__period_id=period_id,
                               status=GradeStatus.VIGENTE)
                       .values_list("student_id", flat=True)
                       .distinct())
        result: dict[int, Decimal | None] = {}
        for sid in student_ids:
            result[sid] = AverageService.student_weighted_average(course_subject_id, period_id, sid)
        return result


class ClosureService:
    @staticmethod
    def can_close(course_subject_id: int, period_id: int) -> tuple[bool, str, Decimal, bool]:
        s = WeightsService.weights_sum(course_subject_id, period_id)
        if s > Decimal("100.00"):
            return False, f"La suma de ponderaciones excede 100% ({s}%).", s, False
        return True, ("Recomendado igualar 100% antes de cerrar." if s != Decimal("100.00") else "OK"), s, (s == Decimal("100.00"))

    @staticmethod
    def close_or_raise(closure: PeriodClosure, by_user, notes: str = "") -> PeriodClosure:
        ok, msg, s, exact = ClosureService.can_close(closure.course_subject_id, closure.period_id)
        if not ok:
            from django.core.exceptions import ValidationError
            raise ValidationError(msg)
        closure.close(by_user=by_user, notes=notes)
        return closure

    @staticmethod
    def recompute_all_eval_averages(course_subject_id: int, period_id: int) -> None:
        evals = Evaluation.objects.filter(course_subject_id=course_subject_id, period_id=period_id)
        for ev in evals:
            AverageService.recompute_evaluation_average(ev)
