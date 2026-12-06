from pathlib import Path

from sqlmodel import Session, SQLModel, create_engine

from . import models  # noqa: F401  (registra las tablas)

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "fondo_vecinal.db"
engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    SQLModel.metadata.create_all(engine)


def get_session():
    with Session(engine) as session:
        yield session
