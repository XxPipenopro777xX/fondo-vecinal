# Fondo Vecinal

Plataforma que ayuda a juntas de vecinos de Santiago de Chile a encontrar fondos concursables, cumplir sus requisitos, entender la normativa (vía Croma) y no perder plazos. Comunas habilitadas: Santiago, Ñuñoa, La Pintana y Pudahuel.

## Backend

```bash
.venv/Scripts/python -m uvicorn backend.app.main:app --reload
```

## Frontend

```bash
cd frontend && npm install && npm run dev
```

## Configuración

Las claves van en `.env`. Cópialo desde la plantilla:

```bash
cp .env.example .env
```

Luego completa `FIRECRAWL_API_KEY` y `CROMA_API_KEY`.

## Demo de punta a punta

Organización: **Junta de Vecinos Barrio Matta Sur (FICTICIA)**, Santiago. La demo usa la **fecha simulada 2026-03-20** (dentro de la postulación de Santiago 2026) porque a la fecha real los concursos 2026 ya cerraron; la UI lo indica en la cabecera.

1. Preparar datos (solo `pdf_text.py` usa red, para bajar los PDFs oficiales; ningún paso gasta créditos):
   ```bash
   .venv/Scripts/python scripts/pdf_text.py      # descarga los PDFs oficiales (si faltan) y extrae texto por página
   .venv/Scripts/python scripts/normalize.py     # data/clean/*.json con citas verificadas
   .venv/Scripts/python scripts/validate.py      # data/validation_report.md
   .venv/Scripts/python scripts/seed.py          # carga data/fondo_vecinal.db
   .venv/Scripts/python scripts/seed_demo_org.py # organización ficticia
   ```
2. Levantar backend y frontend (dos terminales):
   ```bash
   .venv/Scripts/python -m uvicorn backend.app.main:app --port 8000
   cd frontend && npm run dev
   ```
3. Abrir http://localhost:5173 y recorrer:
   perfil → "Calificas a N fondos" → ficha FONDEVE con requisitos citados (bases, pág. N) →
   normativa Ley 19.418 (Croma) → calendario con la próxima fecha límite. Con "Ingresar mis datos" puedes usar tu propio perfil.
4. Verificación automática del recorrido: `.venv/Scripts/python scripts/demo_e2e.py`

Limitaciones conocidas: ver `data/issues.md` (Ley 19.418 no indexada en Croma: se muestran dictámenes de Contraloría que la citan; La Pintana con PDF escaneado).
