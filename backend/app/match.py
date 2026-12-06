"""Motor de match: perfil de organización frente a requisitos y fechas de cada fondo.

Funciones puras (sin BD) para poder testearlas. Reglas:
- Fondo cerrado (fecha_fin < hoy): no califica.
- Alcance comunal y comuna distinta: no califica.
- tipos_org no vacío y el tipo de la organización no está: no califica.
- Requisitos con `codigo` conocido se contrastan con el perfil:
    registro_19862        -> inscrita_19862 (Registro de Receptores de Fondos Públicos)
    personalidad_juridica -> por verificar (el perfil no tiene ese campo)
    registro_municipal    -> inscrita_registro_municipal
    vigencia_directiva    -> fecha_vigencia_directiva >= fecha_fin del fondo (o hoy si no hay)
- Requisitos sin código se reportan como "por verificar" (no bloquean).
Orden: califican primero; dentro de cada grupo, plazo de cierre más próximo y luego mayor monto.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Optional, Protocol, Sequence


class OrgLike(Protocol):
    tipo: str
    comuna: str
    fecha_vigencia_directiva: Optional[date]
    inscrita_19862: bool
    inscrita_registro_municipal: bool


class FondoLike(Protocol):
    id: Optional[int]
    nombre: str
    comuna: Optional[str]
    alcance: str
    monto_max: Optional[int]
    fecha_fin: Optional[date]
    tipos_org: Optional[str]


class RequisitoLike(Protocol):
    documento: str
    codigo: Optional[str]


@dataclass
class ResultadoMatch:
    fondo_id: Optional[int]
    nombre: str
    califica: bool
    motivos: list[str] = field(default_factory=list)  # por qué sí
    bloqueos: list[str] = field(default_factory=list)  # por qué no
    por_verificar: list[str] = field(default_factory=list)  # requisitos que el perfil no cubre
    dias_para_cierre: Optional[int] = None
    estado_postulacion: str = "sin_fecha"  # abierta | proxima | cerrada | sin_fecha


def estado_postulacion(fecha_inicio: Optional[date], fecha_fin: Optional[date], hoy: date) -> str:
    """Disponibilidad del fondo a la fecha `hoy`, independiente del perfil."""
    if fecha_fin is not None and fecha_fin < hoy:
        return "cerrada"
    if fecha_inicio is not None and fecha_inicio > hoy:
        return "proxima"
    if fecha_fin is None and fecha_inicio is None:
        return "sin_fecha"
    return "abierta"


def _norm(s: Optional[str]) -> str:
    import unicodedata

    s = unicodedata.normalize("NFKD", (s or "").lower())
    return "".join(c for c in s if not unicodedata.combining(c)).strip()


# Comunas habilitadas en la plataforma (todas en la Región Metropolitana).
COMUNAS = ("Santiago", "Ñuñoa", "La Pintana", "Pudahuel")
_COMUNA_REGION = {_norm(c): "Metropolitana" for c in COMUNAS}


def comuna_canonica(comuna: Optional[str]) -> Optional[str]:
    """Nombre oficial de una comuna habilitada ("nunoa" -> "Ñuñoa"), o None si no está habilitada."""
    return next((c for c in COMUNAS if _norm(c) == _norm(comuna)), None)


def region_de_comuna(comuna: Optional[str]) -> Optional[str]:
    return _COMUNA_REGION.get(_norm(comuna))


def region_fondo(institucion: Optional[str], comuna: Optional[str]) -> Optional[str]:
    """Región de un fondo: por comuna si es comunal; por 'Gobierno Regional de X' si es regional."""
    if comuna:
        return region_de_comuna(comuna)
    import re

    m = re.search(r"gobierno regional (?:de(?:l)? )?(?:la regi[oó]n )?(?:de(?:l)? )?(.+)$", institucion or "", re.I)
    return m.group(1).strip() if m else None


def evaluar(org: OrgLike, fondo: FondoLike, requisitos: Sequence[RequisitoLike], hoy: date) -> ResultadoMatch:
    r = ResultadoMatch(fondo_id=fondo.id, nombre=fondo.nombre, califica=True)

    # Plazo
    inicio = getattr(fondo, "fecha_inicio", None)
    r.estado_postulacion = estado_postulacion(inicio, fondo.fecha_fin, hoy)
    if fondo.fecha_fin is not None:
        r.dias_para_cierre = (fondo.fecha_fin - hoy).days
        if r.dias_para_cierre < 0:
            r.bloqueos.append(f"Postulación cerrada el {fondo.fecha_fin.isoformat()}")
        elif r.estado_postulacion == "proxima":
            r.motivos.append(f"Postulación abre el {inicio.isoformat()} (en {(inicio - hoy).days} días)")
        else:
            r.motivos.append(f"Postulación abierta: cierra en {r.dias_para_cierre} días ({fondo.fecha_fin.isoformat()})")
    else:
        r.por_verificar.append("Fecha de cierre no publicada en la fuente")

    # Territorio
    if fondo.alcance == "comunal":
        if fondo.comuna and _norm(fondo.comuna) != _norm(org.comuna):
            r.bloqueos.append(f"Fondo exclusivo para organizaciones de {fondo.comuna}")
        elif fondo.comuna:
            r.motivos.append(f"Tu organización es de {org.comuna}")
    elif fondo.alcance == "regional":
        reg_f, reg_o = getattr(fondo, "region", None), region_de_comuna(org.comuna)
        if reg_f and reg_o and _norm(reg_f) != _norm(reg_o):
            r.bloqueos.append(f"Fondo del Gobierno Regional de {reg_f}; tu organización es de la Región {reg_o}")
        elif reg_f and reg_o:
            r.motivos.append(f"Fondo regional de tu región ({reg_o})")
        else:
            r.por_verificar.append("Región del fondo no identificada en la fuente")
    else:
        r.motivos.append(f"Alcance {fondo.alcance}: no exige comuna")

    # Tipo de organización
    tipos = [t.strip() for t in (fondo.tipos_org or "").split(",") if t.strip()]
    if tipos:
        if org.tipo in tipos:
            r.motivos.append(f"Acepta organizaciones del tipo {org.tipo.replace('_', ' ')}")
        else:
            r.bloqueos.append("Tu tipo de organización no está entre los beneficiarios")

    # Requisitos con código
    vistos: set[str] = set()
    for req in requisitos:
        c = req.codigo
        if not c:
            r.por_verificar.append(req.documento)
            continue
        if c in vistos:
            continue
        vistos.add(c)
        if c == "registro_19862":
            (r.motivos if org.inscrita_19862 else r.bloqueos).append(
                "Inscrita en el Registro de Receptores de Fondos Públicos (Ley 19.862)" if org.inscrita_19862
                else "Requiere inscripción en el Registro 19.862 y tu perfil no la registra"
            )
        elif c == "personalidad_juridica":
            # El perfil no tiene campo de personalidad jurídica: se verifica con el certificado.
            r.por_verificar.append(req.documento)
        elif c == "registro_municipal":
            (r.motivos if org.inscrita_registro_municipal else r.bloqueos).append(
                "Inscrita en registro municipal" if org.inscrita_registro_municipal
                else "Requiere inscripción en el registro municipal de organizaciones"
            )
        elif c == "vigencia_directiva":
            limite = fondo.fecha_fin or hoy
            v = org.fecha_vigencia_directiva
            if v is None:
                r.bloqueos.append("Requiere directiva vigente y tu perfil no tiene fecha de vigencia")
            elif v < limite:
                r.bloqueos.append(f"Tu directiva vence el {v.isoformat()}, antes del cierre ({limite.isoformat()})")
            else:
                r.motivos.append(f"Directiva vigente hasta {v.isoformat()}")
        else:
            r.por_verificar.append(req.documento)

    r.califica = not r.bloqueos
    return r


def ordenar(resultados: list[ResultadoMatch], montos: dict[Optional[int], Optional[int]] | None = None) -> list[ResultadoMatch]:
    montos = montos or {}

    def key(x: ResultadoMatch):
        dias = x.dias_para_cierre if x.dias_para_cierre is not None and x.dias_para_cierre >= 0 else 10**6
        return (0 if x.califica else 1, dias, -(montos.get(x.fondo_id) or 0))

    return sorted(resultados, key=key)
