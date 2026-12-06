"""Inserta una Organizacion ficticia de demo (si no existe por nombre).

Uso:
    python scripts/seed_demo_org.py [--db RUTA]
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from sqlmodel import Session, SQLModel, create_engine, select  # noqa: E402

from backend.app.models import Organizacion  # noqa: E402

NOMBRE = "Junta de Vecinos Barrio Matta Sur (FICTICIA - demo)"


def seed_org(engine) -> bool:
    """Devuelve True si insertó, False si ya existía."""
    with Session(engine) as s:
        if s.exec(select(Organizacion).where(Organizacion.nombre == NOMBRE)).first():
            return False
        s.add(
            Organizacion(
                nombre=NOMBRE,
                tipo="junta_vecinos",
                comuna="Santiago",
                fecha_vigencia_directiva=date(2027, 6, 30),
                inscrita_19862=True,
                inscrita_registro_municipal=True,
                ficticia=True,
            )
        )
        s.commit()
        return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", help="ruta a otra BD SQLite (crea las tablas si no existen)")
    args = ap.parse_args(argv)

    if args.db:
        engine = create_engine(f"sqlite:///{Path(args.db).resolve().as_posix()}")
        SQLModel.metadata.create_all(engine)
    else:
        from backend.app.db import engine, init_db

        init_db()

    insertada = seed_org(engine)
    print(("Insertada" if insertada else "Ya existía") + f": {NOMBRE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
