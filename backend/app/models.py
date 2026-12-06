"""Modelos de datos de Fondo Vecinal (SQLModel = tabla + validación pydantic).

Contrato entre módulos:
- data/clean/<fuente>.json sigue `CleanFile` (abajo).
- La regla de procedencia exige `fuente_url` en todo dato extraído; si viene de un PDF,
  además `cita_textual` y `pagina` (pagina puede ser None si el PDF no la expone).
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field as PField
from sqlmodel import Field, SQLModel

Etapa = Literal["postulacion", "subsanacion", "evaluacion", "adjudicacion", "rendicion"]
Alcance = Literal["comunal", "regional", "nacional", "privado"]


class Fondo(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    slug: str = Field(index=True, unique=True)  # clave estable entre data/clean y la BD
    nombre: str
    institucion: str
    comuna: Optional[str] = None  # None si el alcance no es comunal
    region: Optional[str] = None  # p. ej. "Metropolitana"; None = todo Chile
    alcance: str  # Alcance
    monto_max: Optional[int] = None  # CLP, entero
    fecha_inicio: Optional[date] = None  # apertura de postulación
    fecha_fin: Optional[date] = None  # cierre de postulación
    beneficiarios: Optional[str] = None  # texto libre: tipos de organización que pueden postular
    tipos_org: Optional[str] = None  # CSV normalizado: "junta_vecinos,club_deportivo,..."
    url_bases: Optional[str] = None
    fuente_url: str
    extraido_en: datetime
    confianza: float = 0.0


class Requisito(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    fondo_id: int = Field(foreign_key="fondo.id", index=True)
    documento: str  # p. ej. "Certificado de vigencia de directiva"
    condicion: Optional[str] = None  # p. ej. "vigente al cierre de la postulación"
    codigo: Optional[str] = None  # clave para el match: vigencia_directiva, personalidad_juridica, ...
    cita_textual: Optional[str] = None
    pagina: Optional[int] = None
    fuente_url: str


class Hito(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    fondo_id: int = Field(foreign_key="fondo.id", index=True)
    etapa: str  # Etapa
    fecha_inicio: Optional[date] = None
    fecha_fin: Optional[date] = None
    fuente_url: Optional[str] = None


class Adjudicacion(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    fondo_id: Optional[int] = Field(default=None, foreign_key="fondo.id", index=True)
    fondo_nombre: Optional[str] = None  # nombre del concurso tal como aparece en la nómina
    organizacion: str
    proyecto: Optional[str] = None
    monto: Optional[int] = None
    anio: Optional[int] = None
    comuna: str = Field(index=True)
    adjudicado: bool = True  # False para nóminas de no adjudicados
    lat: Optional[float] = None
    lon: Optional[float] = None
    fuente_url: str


class Organizacion(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    nombre: str
    tipo: str  # junta_vecinos | club_deportivo | organizacion_funcional | ...
    comuna: str
    fecha_vigencia_directiva: Optional[date] = None
    inscrita_19862: bool = False
    inscrita_registro_municipal: bool = False
    ficticia: bool = False


class Norma(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    ley: str = Field(index=True)  # "19418"
    articulo: Optional[str] = None
    texto: str
    fuente: str = "Croma"
    fuente_url: Optional[str] = None
    consultado_en: datetime


# ---------- Formato de data/clean/<fuente>.json ----------

class RequisitoIn(BaseModel):
    documento: str
    condicion: Optional[str] = None
    codigo: Optional[str] = None
    cita_textual: Optional[str] = None
    pagina: Optional[int] = None
    fuente_url: str


class HitoIn(BaseModel):
    etapa: Etapa
    fecha_inicio: Optional[date] = None
    fecha_fin: Optional[date] = None
    fuente_url: Optional[str] = None


class FondoIn(BaseModel):
    slug: str
    nombre: str
    institucion: str
    comuna: Optional[str] = None
    region: Optional[str] = None
    alcance: Alcance
    monto_max: Optional[int] = None
    fecha_inicio: Optional[date] = None
    fecha_fin: Optional[date] = None
    beneficiarios: Optional[str] = None
    tipos_org: list[str] = PField(default_factory=list)
    url_bases: Optional[str] = None
    fuente_url: str
    extraido_en: datetime
    confianza: float = PField(ge=0, le=1)
    requisitos: list[RequisitoIn] = PField(default_factory=list)
    hitos: list[HitoIn] = PField(default_factory=list)


class AdjudicacionIn(BaseModel):
    fondo_slug: Optional[str] = None
    fondo_nombre: Optional[str] = None
    organizacion: str
    proyecto: Optional[str] = None
    monto: Optional[int] = None
    anio: Optional[int] = None
    comuna: str
    adjudicado: bool = True
    lat: Optional[float] = None
    lon: Optional[float] = None
    fuente_url: str


class CleanFile(BaseModel):
    fuente: str
    fondos: list[FondoIn] = PField(default_factory=list)
    adjudicaciones: list[AdjudicacionIn] = PField(default_factory=list)
