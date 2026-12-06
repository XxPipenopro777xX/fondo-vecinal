"""Valida archivos data/clean/*.json contra CleanFile y genera un reporte Markdown.

Uso:
    python scripts/validate.py [archivos...] [--report RUTA]

Por defecto valida data/clean/*.json y escribe data/validation_report.md.
Sale con código 1 si algún archivo no valida (o si no hay archivos).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from pydantic import ValidationError  # noqa: E402

from backend.app.models import CleanFile  # noqa: E402

CAMPOS_FONDO = ["monto_max", "fecha_inicio", "fecha_fin", "beneficiarios", "tipos_org", "url_bases"]
CAMPOS_REQUISITO = ["cita_textual", "pagina", "codigo"]
UMBRAL_CONFIANZA = 0.5


def _faltante(v) -> bool:
    if v is None:
        return True
    if isinstance(v, str):
        return not v.strip()
    if isinstance(v, (list, tuple)):
        return len(v) == 0
    return False


def _analizar(cf: CleanFile) -> dict:
    fondos = cf.fondos
    requisitos = [r for f in fondos for r in f.requisitos]
    faltantes_fondo = {c: sum(_faltante(getattr(f, c)) for f in fondos) for c in CAMPOS_FONDO}
    faltantes_req = {c: sum(_faltante(getattr(r, c)) for r in requisitos) for c in CAMPOS_REQUISITO}
    return {
        "n_fondos": len(fondos),
        "n_requisitos": len(requisitos),
        "n_hitos": sum(len(f.hitos) for f in fondos),
        "n_adjudicaciones": len(cf.adjudicaciones),
        "faltantes_fondo": faltantes_fondo,
        "faltantes_req": faltantes_req,
        "sin_fuente": [f.slug for f in fondos if _faltante(f.fuente_url)],
        "baja_confianza": [(f.slug, f.confianza) for f in fondos if f.confianza < UMBRAL_CONFIANZA],
    }


def _validar_archivo(path: Path) -> dict:
    res: dict = {"path": path, "ok": False, "errores": [], "datos": None}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        res["errores"].append(f"no se pudo leer como JSON: {e}")
        return res
    try:
        cf = CleanFile.model_validate(raw)
    except ValidationError as e:
        for err in e.errors():
            loc = ".".join(str(p) for p in err["loc"])
            res["errores"].append(f"{loc}: {err['msg']}")
        return res
    res["ok"] = True
    res["datos"] = _analizar(cf)
    return res


def _tabla_faltantes(conteo: dict, total: int) -> list[str]:
    if total == 0:
        return ["- (sin registros)"]
    return [f"- `{c}`: {n}/{total} faltan" for c, n in conteo.items()]


def _render(resultados: list[dict]) -> str:
    out = [
        "# Reporte de validación de data/clean",
        "",
        f"Generado: {datetime.now().isoformat(timespec='seconds')}",
        "",
        "| Archivo | Válido | Fondos | Requisitos | Hitos | Adjudicaciones |",
        "|---|---|---|---|---|---|",
    ]
    for r in resultados:
        d = r["datos"] or {}
        out.append(
            f"| {r['path'].name} | {'sí' if r['ok'] else 'NO'} | "
            f"{d.get('n_fondos', '-')} | {d.get('n_requisitos', '-')} | "
            f"{d.get('n_hitos', '-')} | {d.get('n_adjudicaciones', '-')} |"
        )
    for r in resultados:
        out += ["", f"## {r['path'].name}", ""]
        if not r["ok"]:
            out.append("**Errores de validación:**")
            out += [f"- {e}" for e in r["errores"]]
            continue
        d = r["datos"]
        out += [
            f"- Fondos: {d['n_fondos']}, requisitos: {d['n_requisitos']}, "
            f"hitos: {d['n_hitos']}, adjudicaciones: {d['n_adjudicaciones']}",
            "",
            "**Campos faltantes en fondos:**",
            *_tabla_faltantes(d["faltantes_fondo"], d["n_fondos"]),
            "",
            "**Campos faltantes en requisitos:**",
            *_tabla_faltantes(d["faltantes_req"], d["n_requisitos"]),
            "",
            "**Fondos que NO se mostrarán (sin fuente_url):**",
            *([f"- {s}" for s in d["sin_fuente"]] or ["- ninguno"]),
            "",
            f"**Fondos con confianza < {UMBRAL_CONFIANZA}:**",
            *([f"- {s} (confianza {c})" for s, c in d["baja_confianza"]] or ["- ninguno"]),
        ]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("archivos", nargs="*", help="JSON a validar (por defecto data/clean/*.json)")
    ap.add_argument("--report", default=str(ROOT / "data" / "validation_report.md"),
                    help="ruta del reporte Markdown de salida")
    args = ap.parse_args(argv)

    paths = [Path(a) for a in args.archivos] or sorted((ROOT / "data" / "clean").glob("*.json"))
    if not paths:
        print("No hay archivos para validar en data/clean/.")
        return 1

    resultados = [_validar_archivo(p) for p in paths]
    report = Path(args.report)
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(_render(resultados), encoding="utf-8")

    for r in resultados:
        estado = "OK" if r["ok"] else "INVALIDO"
        print(f"[{estado}] {r['path']}")
        for e in r["errores"]:
            print(f"    - {e}")
    print(f"Reporte: {report}")
    return 0 if all(r["ok"] for r in resultados) else 1


if __name__ == "__main__":
    sys.exit(main())
