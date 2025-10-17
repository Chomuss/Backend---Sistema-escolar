# apps/evaluaciones/services/calculator.py
from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal


# ==========================================================
# Utilidades de cálculo académico
# ==========================================================
def promedio_notas(notas: Iterable[Decimal]) -> Decimal | None:
    """
    Calcula el promedio simple de una lista de notas (Decimal o float).
    Retorna None si la lista está vacía.
    """
    notas = [Decimal(str(n)) for n in notas if n is not None]
    if not notas:
        return None
    promedio = sum(notas) / Decimal(len(notas))
    return promedio.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def promedio_ponderado(pares: Iterable[tuple[Decimal, Decimal]]) -> Decimal | None:
    """
    Calcula el promedio ponderado.
    Recibe una lista de tuplas (nota, peso) donde peso ∈ [0, 100].
    Ejemplo: [(6.0, 40), (5.5, 30), (4.0, 30)]
    """
    notas = [(Decimal(str(n)), Decimal(str(p))) for n, p in pares if n is not None]
    if not notas:
        return None

    suma_pesos = sum(p for _, p in notas)
    if suma_pesos == 0:
        return None

    total = sum(n * (p / 100) for n, p in notas)
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def nota_a_porcentaje(nota: Decimal) -> Decimal:
    """
    Convierte una nota del sistema chileno (1.0–7.0) a porcentaje (0–100).
    Escala lineal: 1.0 -> 0%, 4.0 -> 60%, 7.0 -> 100%.
    """
    nota = Decimal(str(nota))
    if nota < 1 or nota > 7:
        raise ValueError("La nota debe estar entre 1.0 y 7.0")
    porcentaje = (nota - 1) * (100 / 6)
    return porcentaje.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def porcentaje_a_nota(porcentaje: Decimal) -> Decimal:
    """
    Convierte un porcentaje (0–100) a nota (1.0–7.0).
    Escala lineal inversa.
    """
    porcentaje = Decimal(str(porcentaje))
    if porcentaje < 0 or porcentaje > 100:
        raise ValueError("El porcentaje debe estar entre 0 y 100")
    nota = (porcentaje / (100 / 6)) + 1
    return nota.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
