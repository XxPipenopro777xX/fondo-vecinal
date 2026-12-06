"""Carga data/clean/*.json en la BD (Fondo, Requisito, Hito, Adjudicacion).

Uso:
    python scripts/seed.py [archivos...] [--db RUTA]

BORRA el contenido previo de Fondo, Requisito, Hito y Adjudicacion.
No toca Organizacion ni Norma. Si algún archivo no valida, no escribe nada.
Fondos sin fuente_url se omiten (con sus requisitos e hitos).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from pydantic import ValidationError  # noqa: E402
from sqlmodel import Session, SQLModel, create_engine, delete, select  # noqa: E402

from backend.app.models import (  # noqa: E402
    Adjudicacion,
    CleanFile,
    Fondo,
    Hito,
    Requisito,
)


def _cargar(paths: list[Path]) -> CleanFile:
    """Valida todos los archivos y devuelve los fondos/adjudicaciones combinados."""
    fondos, adjs = [], []
    errores = []
    for p in paths:
        try:
            cf = CleanFile.model_validate(json.loads(p.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError, ValidationError) as e:
            errores.append(f"{p}: {e}")
            continue
        fondos.extend(cf.fondos)
        adjs.extend(cf.adjudicaciones)
    if errores:
        raise SystemExit("Archivos inválidos, no se escribió nada:\n" + "\n".join(errores))
    slugs = [f.slug for f in fondos]
    dup = sorted({s for s in slugs if slugs.count(s) > 1})
    if dup:
        raise SystemExit(f"Slugs de fondo duplicados entre archivos, no se escribió nada: {dup}")
    return CleanFile(fuente="combinado", fondos=fondos, adjudicaciones=adjs)


def seed(paths: list[Path], engine) -> dict[str, int]:
    data = _cargar(paths)
    conteo = {"fondos": 0, "requisitos": 0, "hitos": 0, "adjudicaciones": 0, "omitidos_sin_fuente": 0}
    with Session(engine) as s:
        for tabla in (Adjudicacion, Hito, Requisito, Fondo):
            s.exec(delete(tabla))
        slug_a_id: dict[str, int] = {}
        for f in data.fondos:
            if not f.fuente_url or not f.fuente_url.strip():
                conteo["omitidos_sin_fuente"] += 1
                continue
            fondo = Fondo(
                slug=f.slug,
                nombre=f.nombre,
                institucion=f.institucion,
                comuna=f.comuna,
                region=f.region,
                alcance=f.alcance,
                monto_max=f.monto_max,
                fecha_inicio=f.fecha_inicio,
                fecha_fin=f.fecha_fin,
                beneficiarios=f.beneficiarios,
                tipos_org=",".join(f.tipos_org) or None,
                url_bases=f.url_bases,
                fuente_url=f.fuente_url,
                # SQLModel 0.0.50 rechaza datetimes naive: asumimos UTC
                extraido_en=f.extraido_en if f.extraido_en.tzinfo else f.extraido_en.replace(tzinfo=timezone.utc),
                confianza=f.confianza,
            )
            s.add(fondo)
            s.flush()  # asigna fondo.id
            slug_a_id[f.slug] = fondo.id
            conteo["fondos"] += 1
            for r in f.requisitos:
                s.add(Requisito(fondo_id=fondo.id, **r.model_dump()))
                conteo["requisitos"] += 1
            for h in f.hitos:
                s.add(Hito(fondo_id=fondo.id, **h.model_dump()))
                conteo["hitos"] += 1
        for a in data.adjudicaciones:
            datos = a.model_dump(exclude={"fondo_slug"})
            s.add(Adjudicacion(fondo_id=slug_a_id.get(a.fondo_slug) if a.fondo_slug else None, **datos))
            conteo["adjudicaciones"] += 1
        s.commit()
    return conteo


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("archivos", nargs="*", help="JSON a cargar (por defecto data/clean/*.json)")
    ap.add_argument("--db", help="ruta a otra BD SQLite (crea las tablas si no existen)")
    args = ap.parse_args(argv)

    paths = [Path(a) for a in args.archivos] or sorted((ROOT / "data" / "clean").glob("*.json"))
    if not paths:
        print("No hay archivos para cargar en data/clean/.")
        return 1

    if args.db:
        engine = create_engine(f"sqlite:///{Path(args.db).resolve().as_posix()}")
        SQLModel.metadata.create_all(engine)
    else:
        from backend.app.db import engine, init_db

        init_db()

    conteo = seed(paths, engine)
    print(f"Archivos: {len(paths)}")
    for k, v in conteo.items():
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
