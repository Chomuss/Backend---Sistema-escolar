# Paso 1 — Higiene de repo y toolchain (Django/DRF)

Objetivo: calidad y consistencia automática del código antes de tocar funcionalidades.

## Contenido
- `.gitignore` completo para Python/Django/VSCode
- `pyproject.toml`: Black + isort
- `ruff.toml`: reglas de lint para Python y Django
- `mypy.ini`: base de type‑checking
- `.editorconfig`: estilo consistente entre editores
- `.pre-commit-config.yaml`: hooks automáticos
- `Makefile`: atajos `make fmt` y `make check`
- `.vscode/settings.json`: format on save (opcional)

## Aplicación rápida (5 pasos)
1) Copia todos los archivos a la raíz de tu repo.
2) Asegúrate de NO versionar `db.sqlite3`, `.venv/`, `__pycache__/`.
3) Instala toolchain:
   ```bash
   pip install -U black ruff isort mypy pre-commit
   pre-commit install
   ```
4) Formatea/lint inicial:
   ```bash
   make fmt
   make check
   ```
5) Commit:
   ```bash
   git add .
   git commit -m "chore: step1 repo hardening (black+ruff+isort+mypy+pre-commit)"
   ```

Siguiente paso sugerido: configuración DRF saneada (paginación, throttling, OpenAPI) y separación de settings.
