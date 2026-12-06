"""API de Fondo Vecinal.

Contratos:
  GET  /health
  GET  /config                           -> {fecha_simulada, fecha_real, comunas}
  GET  /organizaciones                   -> [Organizacion]
  GET  /fondos?comuna=&abiertos=&fecha_referencia=
  GET  /fondos/{id}                      -> Fondo + requisitos + hitos
  POST /match                            -> {califica_n, total, fecha_referencia, resultados[]}
  GET  /fondos/{id}/checklist?organizacion_id=
  GET  /calendario?organizacion_id=&fecha_referencia=
  GET  /normas?ley=19418&articulo=       -> texto desde Croma LeyChile o, si no está, dictámenes de Contraloría
  GET  /adjudicaciones?comuna=&adjudicado=
Regla de procedencia: un fondo sin fuente_url no se devuelve nunca.
"""
from __future__ import annotations

import re
from contextlib import asynccontextmanager
from datetime import date
from types import SimpleNamespace
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from typing import Literal

from pydantic import BaseModel, Field, field_validator
from sqlmodel import Session, func, select

from .db import get_session, init_db
from .match import COMUNAS, comuna_canonica, evaluar, ordenar
from .models import Adjudicacion, Fondo, Hito, Organizacion, Requisito

# Fecha simulada para la demo (dentro de la postulación de Santiago 2026: 16-03 a 10-04).
FECHA_SIMULADA = date(2026, 3, 20)

# Consulta de dictámenes por ley (reusa la consulta ya cacheada para 19.418).
QUERY_DICTAMENES = {"19418": "juntas de vecinos fondos concursables subvención"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Fondo Vecinal API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------- helpers ----------------

def _fondo_dict(f: Fondo) -> dict:
    d = f.model_dump()
    d["tipos_org"] = [t for t in (f.tipos_org or "").split(",") if t]
    return d


def _fondos_visibles(session: Session):
    return select(Fondo).where(Fondo.fuente_url.is_not(None), Fondo.fuente_url != "")


def _get_fondo(session: Session, fondo_id: int) -> Fondo:
    f = session.get(Fondo, fondo_id)
    if not f or not f.fuente_url:
        raise HTTPException(404, "Fondo no encontrado")
    return f


def _get_org(session: Session, org_id: Optional[int]) -> Organizacion:
    org = session.get(Organizacion, org_id) if org_id else session.exec(select(Organizacion)).first()
    if not org:
        raise HTTPException(404, "Organización no encontrada")
    return org


def _requisitos(session: Session, fondo_id: int) -> list[Requisito]:
    return list(session.exec(select(Requisito).where(Requisito.fondo_id == fondo_id)).all())


def _hitos(session: Session, fondo_id: int) -> list[Hito]:
    q = select(Hito).where(Hito.fondo_id == fondo_id).order_by(Hito.fecha_fin)
    return list(session.exec(q).all())


# ---------------- endpoints ----------------

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/config")
def config() -> dict:
    return {
        "fecha_simulada": FECHA_SIMULADA.isoformat(),
        "fecha_real": date.today().isoformat(),
        "comunas": list(COMUNAS),
    }


TIPOS_ORG = ("junta_vecinos", "organizacion_funcional", "club_deportivo", "centro_cultural",
             "adulto_mayor", "otra_osc")


class OrganizacionIn(BaseModel):
    """Perfil editable. Sin RUT ni datos de personas: el match no los necesita."""
    nombre: str = Field(default="Mi organización", min_length=1, max_length=120)
    tipo: Literal["junta_vecinos", "organizacion_funcional", "club_deportivo", "centro_cultural",
                  "adulto_mayor", "otra_osc"]
    comuna: str = Field(min_length=1, max_length=60)
    fecha_vigencia_directiva: Optional[date] = None
    inscrita_19862: bool = False
    inscrita_registro_municipal: bool = False

    @field_validator("comuna")
    @classmethod
    def _comuna_habilitada(cls, v: str) -> str:
        c = comuna_canonica(v)
        if c is None:
            raise ValueError(f"Comuna no habilitada. Opciones: {', '.join(COMUNAS)}")
        return c


@app.get("/organizaciones")
def organizaciones(session: Session = Depends(get_session)) -> list[Organizacion]:
    return list(session.exec(select(Organizacion)).all())


@app.post("/organizaciones", status_code=201)
def crear_organizacion(body: OrganizacionIn, session: Session = Depends(get_session)) -> Organizacion:
    org = Organizacion(**body.model_dump(), ficticia=False)
    session.add(org)
    session.commit()
    session.refresh(org)
    return org


@app.put("/organizaciones/{org_id}")
def actualizar_organizacion(org_id: int, body: OrganizacionIn,
                            session: Session = Depends(get_session)) -> Organizacion:
    org = session.get(Organizacion, org_id)
    if not org:
        raise HTTPException(404, "Organización no encontrada")
    if org.ficticia:
        raise HTTPException(403, "La organización de demo no se edita; crea tu propio perfil")
    for k, v in body.model_dump().items():
        setattr(org, k, v)
    session.add(org)
    session.commit()
    session.refresh(org)
    return org


@app.get("/fondos")
def listar_fondos(
    comuna: Optional[str] = None,
    abiertos: bool = False,
    fecha_referencia: Optional[date] = None,
    session: Session = Depends(get_session),
) -> list[dict]:
    hoy = fecha_referencia or date.today()
    q = _fondos_visibles(session)
    if comuna:
        q = q.where(Fondo.comuna == comuna)
    if abiertos:
        q = q.where(Fondo.fecha_fin >= hoy)
    fondos = session.exec(q.order_by(Fondo.fecha_fin)).all()
    n_req = dict(session.exec(select(Requisito.fondo_id, func.count()).group_by(Requisito.fondo_id)).all())
    out = []
    for f in fondos:
        d = _fondo_dict(f)
        d["n_requisitos"] = n_req.get(f.id, 0)
        d["abierto"] = bool(f.fecha_fin and f.fecha_fin >= hoy and (not f.fecha_inicio or f.fecha_inicio <= hoy))
        out.append(d)
    return out


@app.get("/fondos/{fondo_id}")
def detalle_fondo(fondo_id: int, session: Session = Depends(get_session)) -> dict:
    f = _get_fondo(session, fondo_id)
    d = _fondo_dict(f)
    d["requisitos"] = [r.model_dump() for r in _requisitos(session, fondo_id)]
    d["hitos"] = [h.model_dump() for h in _hitos(session, fondo_id)]
    return d


class MatchIn(BaseModel):
    organizacion_id: Optional[int] = None
    fecha_referencia: Optional[date] = None
    # Perfil ad hoc (opcional): si viene, reemplaza a la organización guardada.
    tipo: Optional[str] = None
    comuna: Optional[str] = None
    fecha_vigencia_directiva: Optional[date] = None
    inscrita_19862: Optional[bool] = None
    inscrita_registro_municipal: Optional[bool] = None

    @field_validator("comuna")
    @classmethod
    def _comuna_habilitada(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        c = comuna_canonica(v)
        if c is None:
            raise ValueError(f"Comuna no habilitada. Opciones: {', '.join(COMUNAS)}")
        return c


@app.post("/match")
def match(body: MatchIn, session: Session = Depends(get_session)) -> dict:
    hoy = body.fecha_referencia or date.today()
    # Copia desacoplada de la sesión: el perfil ad hoc nunca debe escribirse en la BD.
    org = SimpleNamespace(**_get_org(session, body.organizacion_id).model_dump())
    for campo in ("tipo", "comuna", "fecha_vigencia_directiva", "inscrita_19862", "inscrita_registro_municipal"):
        v = getattr(body, campo)
        if v is not None:
            setattr(org, campo, v)

    fondos = session.exec(_fondos_visibles(session)).all()
    resultados, montos, por_id = [], {}, {}
    for f in fondos:
        resultados.append(evaluar(org, f, _requisitos(session, f.id), hoy))
        montos[f.id] = f.monto_max
        por_id[f.id] = f
    resultados = ordenar(resultados, montos)

    out = []
    for r in resultados:
        f = por_id[r.fondo_id]
        out.append({
            "fondo": {k: v for k, v in _fondo_dict(f).items()
                      if k in ("id", "nombre", "institucion", "comuna", "alcance", "monto_max",
                               "fecha_inicio", "fecha_fin", "confianza", "fuente_url")},
            "califica": r.califica,
            "motivos": r.motivos,
            "bloqueos": r.bloqueos,
            "por_verificar": r.por_verificar,
            "dias_para_cierre": r.dias_para_cierre,
            "estado_postulacion": r.estado_postulacion,
        })
    return {
        "organizacion": {"id": org.id, "nombre": org.nombre, "ficticia": org.ficticia},
        "fecha_referencia": hoy.isoformat(),
        "califica_n": sum(1 for x in out if x["califica"]),
        "total": len(out),
        "resultados": out,
    }


@app.get("/fondos/{fondo_id}/checklist")
def checklist(fondo_id: int, organizacion_id: Optional[int] = None,
              session: Session = Depends(get_session)) -> dict:
    f = _get_fondo(session, fondo_id)
    org = _get_org(session, organizacion_id)
    limite = f.fecha_fin or date.today()
    items = []
    for r in _requisitos(session, fondo_id):
        estado, nota = "por_verificar", "Revisa que tengas este documento"
        if r.codigo == "registro_19862":
            estado = "cumple" if org.inscrita_19862 else "falta"
            nota = "Según tu perfil" if org.inscrita_19862 else "Tu perfil no registra la inscripción 19.862"
        elif r.codigo == "registro_municipal":
            estado = "cumple" if org.inscrita_registro_municipal else "falta"
            nota = "Según tu perfil" if org.inscrita_registro_municipal else "Inscríbete en el registro municipal"
        elif r.codigo == "vigencia_directiva":
            v = org.fecha_vigencia_directiva
            if v and v >= limite:
                estado, nota = "cumple", f"Directiva vigente hasta {v.isoformat()}"
            else:
                estado, nota = "falta", "Tu directiva no está vigente al cierre"
        items.append({**r.model_dump(), "estado": estado, "nota": nota})
    return {
        "fondo_id": f.id,
        "fondo": f.nombre,
        "organizacion": org.nombre,
        "resumen": {e: sum(1 for i in items if i["estado"] == e) for e in ("cumple", "falta", "por_verificar")},
        "items": items,
    }


@app.get("/calendario")
def calendario(organizacion_id: Optional[int] = None, fecha_referencia: Optional[date] = None,
               solo_califica: bool = True, session: Session = Depends(get_session)) -> dict:
    hoy = fecha_referencia or date.today()
    org = _get_org(session, organizacion_id)
    eventos = []
    for f in session.exec(_fondos_visibles(session)).all():
        if solo_califica:
            # Se incluye el fondo si la organización aplica salvo por el cierre de la postulación:
            # sus etapas posteriores (subsanación, adjudicación, rendición) pueden seguir vigentes.
            r = evaluar(org, f, _requisitos(session, f.id), hoy)
            if [b for b in r.bloqueos if not b.startswith("Postulación cerrada")]:
                continue
            if f.fecha_fin and f.fecha_fin < hoy and not any(
                (h.fecha_fin or h.fecha_inicio or date.min) >= hoy for h in _hitos(session, f.id)
            ):
                continue
        for h in _hitos(session, f.id):
            eventos.append({"fondo_id": f.id, "fondo": f.nombre, "etapa": h.etapa,
                            "fecha_inicio": h.fecha_inicio, "fecha_fin": h.fecha_fin,
                            "fuente_url": h.fuente_url or f.fuente_url})
    eventos.sort(key=lambda e: e["fecha_fin"] or e["fecha_inicio"] or date.max)
    futuros = [e for e in eventos if (e["fecha_fin"] or e["fecha_inicio"] or date.min) >= hoy]
    return {"fecha_referencia": hoy.isoformat(), "proxima": futuros[0] if futuros else None, "eventos": eventos}


@app.get("/normas")
def normas(ley: str = Query(..., pattern=r"^[\d.]+$"), articulo: Optional[str] = None,
           session: Session = Depends(get_session)) -> dict:
    from backend.clients.croma import CromaClient, CromaError, buscar_dictamenes, get_norma

    ley_n = ley.replace(".", "")
    client = CromaClient()
    try:
        filas = get_norma(session, ley_n, articulo, client=client)
    except CromaError as e:
        raise HTTPException(502, f"Croma: {e.code}") from e
    if filas:
        return {"ley": ley_n, "fuente": "Croma · LeyChile", "disponible": True,
                "articulos": [r.model_dump() for r in filas], "dictamenes": []}

    # Fallback: la ley no está indexada en LeyChile vía Croma -> dictámenes de Contraloría que la citan.
    try:
        dict_ = buscar_dictamenes(QUERY_DICTAMENES.get(ley_n, f"ley {ley_n}"), per_page=3, client=client)
        # Fuentes legales de los 2 primeros (cacheado tras la primera vez). No se devuelve el texto
        # del dictamen: su encabezado trae nombres de personas naturales (reclamantes); se usa la
        # `materia`, que es el resumen de Contraloría, más los artículos citados y el enlace oficial.
        for d in dict_[:2]:
            data = (client.dictamen(d["id"], limit=4000).get("data") or {})
            doc = data.get("dictamen") or data
            d["fuentes_legales"] = doc.get("legal_sources")
            d["articulos_citados"] = sorted({
                m.group(1) for m in re.finditer(rf"ley {ley_n} art/(\d+)", doc.get("legal_sources") or "")
            }, key=int)
            d["pdf_url"] = doc.get("source_document_url")
            d["fuentes_legales"] = doc.get("legal_sources")
    except CromaError as e:
        raise HTTPException(502, f"Croma: {e.code}") from e
    return {"ley": ley_n, "fuente": "Croma · Contraloría General de la República", "disponible": False,
            "nota": f"La Ley {ley} no está disponible en LeyChile vía Croma; se muestran dictámenes que la citan.",
            "articulos": [], "dictamenes": dict_}


@app.get("/adjudicaciones")
def adjudicaciones(comuna: Optional[str] = None, adjudicado: Optional[bool] = None,
                   limit: int = Query(200, le=2000), session: Session = Depends(get_session)) -> dict:
    q = select(Adjudicacion)
    if comuna:
        q = q.where(Adjudicacion.comuna == comuna)
    if adjudicado is not None:
        q = q.where(Adjudicacion.adjudicado == adjudicado)
    filas = list(session.exec(q).all())

    resumen: dict[str, dict] = {}
    for a in filas:
        s = resumen.setdefault(a.comuna, {"comuna": a.comuna, "adjudicados": 0, "no_adjudicados": 0,
                                          "monto_total": 0, "anios": set()})
        s["adjudicados" if a.adjudicado else "no_adjudicados"] += 1
        s["monto_total"] += a.monto or 0
        if a.anio:
            s["anios"].add(a.anio)
    for s_ in resumen.values():
        s_["anios"] = sorted(s_["anios"])
    return {
        "resumen": list(resumen.values()),
        "total": len(filas),
        "filas": [a.model_dump() for a in filas[:limit]],
    }
