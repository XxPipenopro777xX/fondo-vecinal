"""Normaliza fuentes locales (PDF -> texto, Firecrawl cache) a data/clean/<fuente>.json (CleanFile).

Sin red. Reglas:
- PROCEDENCIA: toda cita_textual de PDF pasa por `cita_en_pagina` (comparacion normalizada:
  minusculas, solo ASCII alfanumerico, espacios colapsados, sin guiones de corte de linea).
  Citas de Firecrawl se verifican contra el markdown cacheado con `cita_en_texto`.
  Si no verifica, se descarta (y se anota en data/issues/normalize.md).
- PRIVACIDAD: nunca se guardan RUT ni nombres de personas naturales. RUT < 50.000.000 en la
  nomina = persona natural -> fila omitida. Filas cuyo nombre parece persona natural -> omitidas.
- CONFIANZA (parte de 1.0; minimo 0.1):
    -0.3 sin fecha_fin | -0.2 sin monto_max | -0.2 fecha inferida (sin anio explicito)
    -0.2 fuente Firecrawl JSON (no PDF verificado)
    (fecha_fin < 2026-12-05 NO resta: cerrado no es baja calidad)
  Casos especiales: PDF escaneado sin texto -> 0.1 fijo.
- Dedup: fondos por (nombre normalizado, institucion); adjudicaciones por
  (organizacion, proyecto, anio, comuna).
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from backend.app.models import CleanFile  # noqa: E402
from backend.app.match import region_fondo  # noqa: E402

PDF_DIR = ROOT / "data" / "pdf_text"
RAW_DIR = ROOT / "data" / "raw"
CACHE_DIR = ROOT / "data" / "cache" / "firecrawl"
CLEAN_DIR = ROOT / "data" / "clean"
ISSUES = ROOT / "data" / "issues" / "normalize.md"

ISSUE_LINES: list[str] = []
STATS = {"citas_ok": 0, "citas_total": 0, "req_rows": 0}
META: dict[str, dict] = {}  # estadisticas por fuente para el resumen


def issue(msg: str) -> None:
    ISSUE_LINES.append(f"- {msg}")


# ---------------------------------------------------------------- utilidades
def norm(s: str) -> str:
    """Normaliza para comparar citas: sin guiones de corte de linea, minusculas, solo ASCII
    alfanumerico (los caracteres no ASCII se eliminan en ambos lados), espacios colapsados."""
    s = re.sub(r"-[ \t]*\n[ \t]*", "", s)
    s = s.lower()
    s = re.sub(r"[^\x00-\x7f]", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return s.strip()


def cita_en_pagina(cita: str, texto: str) -> bool:
    """True si la cita (normalizada) esta contenida en el texto de la pagina (normalizado)."""
    c = norm(cita)
    return bool(c) and c in norm(texto)


def cita_en_texto(cita: str, texto: str) -> bool:
    c = norm(cita.strip().strip('"').strip("“”"))
    return bool(c) and c in norm(texto)


def mtime(path: Path) -> datetime:
    return datetime.fromtimestamp(path.stat().st_mtime).replace(microsecond=0)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def monto_clp(txt: str | None) -> int | None:
    """'$3.000.000' -> 3000000; '3 millones' -> 3000000. Devuelve el mayor monto del texto."""
    if not txt:
        return None
    vals = []
    for m in re.finditer(r"\$\s?(\d{1,3}(?:[.,]\d{3})+|\d+)", txt):
        vals.append(int(re.sub(r"[.,]", "", m.group(1))))
    for m in re.finditer(r"(\d+(?:[.,]\d+)?)\s+millones?", txt, re.I):
        vals.append(int(round(float(m.group(1).replace(",", ".")) * 1_000_000)))
    return max(vals) if vals else None


MESES = {"ene": 1, "enero": 1, "feb": 2, "febrero": 2, "mar": 3, "marzo": 3, "abr": 4, "abril": 4,
         "may": 5, "mayo": 5, "jun": 6, "junio": 6, "jul": 7, "julio": 7, "ago": 8, "agosto": 8,
         "sep": 9, "sept": 9, "septiembre": 9, "oct": 10, "octubre": 10, "nov": 11,
         "noviembre": 11, "dic": 12, "diciembre": 12}


def parse_fecha(txt: str | None, default_year: int | None = None) -> tuple[date | None, bool]:
    """-> (fecha, inferida). inferida=True si el anio no estaba explicito."""
    if not txt:
        return None, False
    t = txt.strip().lower()
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", t)
    if m:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1))), False
    m = re.search(r"(\d{1,2})\s+(?:de\s+)?([a-z]+)\.?,?\s+(?:de\s+)?(\d{4}|\d{2})\b", t)
    if m and m.group(2) in MESES:
        y = int(m.group(3))
        y = y + 2000 if y < 100 else y
        return date(y, MESES[m.group(2)], int(m.group(1))), False
    m = re.search(r"(\d{1,2})\s+(?:de\s+)?([a-z]+)", t)
    if m and m.group(2) in MESES and default_year:
        return date(default_year, MESES[m.group(2)], int(m.group(1))), True
    return None, False


def confianza(fecha_fin, monto, inferida, firecrawl) -> float:
    c = 1.0
    if fecha_fin is None:
        c -= 0.3
    if monto is None:
        c -= 0.2
    if inferida:
        c -= 0.2
    if firecrawl:
        c -= 0.2
    return round(max(0.1, c), 2)


def slugify(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


ORG_KW = re.compile(
    r"\b(CLUB|JUNTA|COMITE|COMIT|CENTRO|AGRUPACION|ASOCIACION|FUNDACION|CORPORACION|COMUNIDAD|"
    r"CONSEJO|GRUPO|TALLER|ORGANIZACION|SINDICATO|COOPERATIVA|UNION|CONDOMINIO|COPROPIEDAD|"
    r"VOLUNTARIADO|CAM|CEPA|IGLESIA|ONG|MUJERES|PARROQUIA|LIGA|FEDERACION|CONJUNTO|CORO|"
    r"JJVV|WERTA|COLECTIVO|ACADEMIA|BRIGADA|ESCUELA|LICEO|JARDIN|SOCIEDAD|MOVIMIENTO|RED|MESA|ASAMBLEA)\b")


def parece_persona(nombre: str) -> bool:
    n = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode().upper()
    words = re.findall(r"[A-Z]+", n)
    return not ORG_KW.search(n) and 2 <= len(words) <= 4 and not re.search(r"\d", n)


def write_clean(fuente: str, fondos: list, adjs: list) -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    cf = CleanFile(fuente=fuente, fondos=fondos, adjudicaciones=adjs)
    for f in cf.fondos:
        if f.region is None:
            f.region = region_fondo(f.institucion, f.comuna)
    txt = json.dumps(cf.model_dump(mode="json"), ensure_ascii=False, indent=2)
    _m = re.search(r"\b\d{1,2}\.?\d{3}\.?\d{3}-[\dkK]\b", txt); assert not _m, f"RUT detectado: {_m and txt[max(0,_m.start()-80):_m.end()+20]}"
    (CLEAN_DIR / f"{fuente}.json").write_text(txt, encoding="utf-8")
    con_fm = [f for f in cf.fondos if f.fecha_fin and f.monto_max and f.fuente_url]
    META[fuente] = {
        "fondos": len(cf.fondos), "fondos_ok": len(con_fm),
        "req": sum(len(f.requisitos) for f in cf.fondos), "adj": len(cf.adjudicaciones),
        "conf": (sum(f.confianza for f in cf.fondos) / len(cf.fondos)) if cf.fondos else None,
        "max_req": max((len(f.requisitos) for f in cf.fondos), default=0),
    }


def dedup_adjs(adjs: list[dict]) -> list[dict]:
    seen, out = set(), []
    for a in adjs:
        k = (norm(a["organizacion"]), norm(a.get("proyecto") or ""), a.get("anio"), a["comuna"])
        if k in seen:
            continue
        seen.add(k)
        out.append(a)
    return out


# ---------------------------------------------------------------- Santiago
# (documento, condicion, codigo, pagina, cita)
SANTIAGO_REQ = [
    ("Vigencia en el Registro Municipal de Transferencias de Fondos Públicos",
     "La organización debe estar vigente al momento de postular",
     "registro_municipal", 11,
     "la organización debe estar vigente en el Registro Municipal de Transferencias de Fondos Públicos"),
    ("Directorio vigente", "Vigente al momento de la postulación", "vigencia_directiva", 12,
     "El directorio de la organización postulante, debe estar vigente al momento de la postulación"),
    ("Certificado de vigencia de la personalidad jurídica",
     "No excede los 60 días de antigüedad", "personalidad_juridica", 12,
     "Certificado de vigencia de la Personalidad Jurídica de la organización postulante, que no exceda los 60 días de antigüedad"),
    ("Certificado de vigencia del directorio",
     "No excede los 60 días de antigüedad (provisorio si hay renovación de directiva)",
     "vigencia_directiva", 12,
     "Este documento debe dar cuenta de la vigencia del directorio de la organización postulante, que no exceda los 60 días de antigüedad"),
    ("Rol Único Tributario (RUT) de la organización",
     "Copia del SII o E-RUT; se acepta RUT provisorio", None, 12,
     "Este documento puede ser entregado a través de una fotocopia del documento original emitido por el SII"),
    ("Certificado de inscripción en el Registro 19.862", None, "registro_19862", 13,
     "Certificado de Inscripción en el Registro 19.862, que se solicita en el sitio web"),
    ("Balance y patrimonio certificado por contador (organizaciones Ley 20.500)",
     "Año 2025, firmado y timbrado por un contador", None, 13,
     "deberán incorporar un documento que certifique el Patrimonio y Balance Financiero de la organización del año 2025"),
    ("Acta de asamblea extraordinaria",
     "Fecha menor a 30 días corridos anteriores a la postulación", None, 18,
     "El acta de esta asamblea extraordinaria debe ser de fecha menor a 30 días corridos anteriores a la postulación del proyecto"),
    ("Declaración jurada simple del representante legal",
     "Ausencia de inhabilidades", None, 18,
     "Este documento responsabiliza al representante legal de informar que no posee inhabilidades para desempeñar su cargo en la organización"),
    ("Certificado de cuenta bancaria", "Puede estar \"en trámite\" al postular", None, 18,
     "Esto puede ser copia simple del documento bancario que acredite el número y titularidad de una cuenta"),
    ("Certificado de Registro de Receptor de Fondos Públicos",
     "Antigüedad no mayor a 60 días corridos al postular", None, 19,
     "Certificado de Registro de Receptor de Fondos Públicos (antigüedad del certificado no puede exceder los 60 días corridos al momento de la postulación)"),
    ("Cotizaciones del presupuesto", "Al menos dos cotizaciones", None, 19,
     "Al momento de postular, se deberá incorporar al menos dos cotizaciones"),
]

# (n, nombre, etiqueta en cuadro p23, tipos_org)
GENERAL = ["junta_vecinos", "organizacion_funcional", "club_deportivo", "centro_cultural",
           "adulto_mayor", "otra_osc"]
SANTIAGO_TIPOS = [
    ("FONDEVE", "Fondo de Desarrollo Vecinal (FONDEVE)",
     "FONDO DE DESARROLLO VECINAL (FONDEVE)", ["junta_vecinos"]),
    ("FONSEVE", "Fondo de Seguridad Vecinal (FONSEVE)",
     "FONDO DE SEGURIDAD VECINAL (FONSEVE)", GENERAL),
    ("Turismo y Recreación", "Turismo y Recreación", "TURISMO Y RECREACIÓN", GENERAL),
    ("Talleres y Manualidades", "Talleres y Manualidades", "TALLERES Y MANUALIDADES", GENERAL),
    ("Deporte y Vida Sana", "Deporte y Vida Sana", "DEPORTE Y VIDA SALUDABLE", GENERAL),
    ("Arte, Cultura y Patrimonio", "Arte, Cultura y Patrimonio", "ARTE, CULTURA Y PATRIMONIO",
     GENERAL),
    ("Fortalecimiento Organizacional y Mejoramiento Comunitario",
     "Fortalecimiento Organizacional y Mejoramiento Comunitario",
     "FORTALECIMIENTO ORGANIZACIONAL Y MEJORAMIENTO COMUNITARIO", GENERAL),
    ("Medioambiente", "Medioambiente", "MEDIOAMBIENTE", GENERAL),
]

# (etapa, inicio, fin, pagina, texto a verificar en la pagina)
SANTIAGO_HITOS = [
    ("postulacion", date(2026, 3, 16), date(2026, 4, 10), 21,
     "desde el lunes 16 de marzo de 2026 desde las 18:00 horas hasta el 10 de abril a las 23:59 horas"),
    ("evaluacion", date(2026, 4, 13), date(2026, 4, 17), 8, "Evaluación administrativa 13 de abril 17 de abril"),
    ("subsanacion", date(2026, 4, 20), date(2026, 5, 4), 8, "Subsanación administrativa 20 de abril 04 de mayo"),
    ("evaluacion", date(2026, 5, 6), date(2026, 5, 15), 8, "Evaluación técnica 06 de mayo 15 de mayo"),
    ("adjudicacion", date(2026, 6, 8), date(2026, 6, 19), 8, "Adjudicación de los proyectos 08 de junio 19 de junio"),
    ("rendicion", None, date(2026, 12, 15), 37,
     "será el martes 15 de diciembre del 2026, a las 17:00 hrs"),
]

NOM_RE = re.compile(r"(\d{1,2}\.?\d{3}\.?\d{3}-[\dkK])\s+(\d+(?:\.\d+)?)\s+(?:\$([\d,]+)\s+)?(\d+)%")


def parse_nomina_santiago(pdf: dict, fuente_url: str) -> list[dict]:
    lines: list[str] = []
    for p in pdf["paginas"]:
        lines += p["texto"].split("\n")
    merged: list[str] = []
    for i, ln in enumerate(lines):  # RUT solo en una linea y nota/monto en la siguiente
        if merged and re.fullmatch(r"\d{1,2}\.?\d{3}\.?\d{3}-[\dkK]", merged[-1].strip()):
            merged[-1] = merged[-1].strip() + " " + ln
        else:
            merged.append(ln)
    lines = merged
    buf: list[str] = []
    out: list[dict] = []
    omit_persona = omit_rut = 0
    trunc = single = 0
    for ln in lines:
        if ln.startswith("IDOC"):
            continue
        m = NOM_RE.search(ln)
        if not m:
            buf.append(ln)
            continue
        b = [x for x in buf + [ln[:m.start()]] if x.strip()]
        buf = []
        if b and re.fullmatch(r"\s*\d{7}\s*", b[0]):
            b = b[1:]
        elif b and re.match(r"\d{7} ", b[0]):
            b[0] = b[0][8:]
        b = [x for x in b if not re.fullmatch(r"\s*\d{1,6}\s*", x)]
        if not b:
            continue
        rut_num = int(m.group(1).split("-")[0].replace(".", ""))
        # RUT < 50.000.000 = persona natural (no se guarda nada de esa fila)
        k = next((i for i, x in enumerate(b[:-1]) if not x.endswith(" ")), None)
        if k is None:
            org = re.sub(r"\s+", " ", " ".join(b)).strip()
            proy = None
            single += 1
        else:
            org = re.sub(r"\s+", " ", " ".join(b[:k + 1])).strip()
            proy = re.sub(r"\s+", " ", " ".join(b[k + 1:])).strip() or None
        if rut_num < 50_000_000:
            omit_rut += 1
            continue
        raw_m = m.group(3) or ""
        if re.fullmatch(r"\d{1,3}(?:,\d{3})+", raw_m):
            monto = int(raw_m.replace(",", ""))
        else:
            monto = None
            trunc += 1
        out.append({"fondo_nombre": None, "organizacion": org, "proyecto": proy, "monto": monto,
                    "anio": 2026, "comuna": "Santiago", "adjudicado": True,
                    "fuente_url": fuente_url})
    issue(f"munistgo nómina: {len(out)} filas parseadas; {omit_rut} omitidas por RUT de persona natural "
          f"(<50.000.000). La nómina trae RUT, "
          f"que permite distinguir personas (RUT<50M) de personas jurídicas; ninguna fila restante es persona natural.")
    issue(f"munistgo nómina: {single} filas vienen en una sola línea de texto, sin poder separar "
          f"organización de proyecto; en esas `organizacion` contiene organización+proyecto y `proyecto`=None.")
    issue(f"munistgo nómina: {trunc} montos truncados por el PDF (p. ej. '$960,00') -> monto=None "
          f"(no se asume el valor real).")
    issue("munistgo nómina: el PDF no indica el tipo de fondo por fila -> fondo_nombre=None. "
          "No trae direcciones: el mapa será a nivel de comuna (lat/lon=None). RUT descartados.")
    return out


def norm_munistgo() -> None:
    src = PDF_DIR / "munistgo_bases_2026.json"
    pdf = load_json(src)
    url = pdf["fuente_url"]
    pages = {p["pagina"]: p["texto"] for p in pdf["paginas"]}
    ext = mtime(src)

    def check(cita: str, pag: int) -> bool:
        STATS["citas_total"] += 1
        ok = cita_en_pagina(cita, pages.get(pag, ""))
        if ok:
            STATS["citas_ok"] += 1
        else:
            issue(f"munistgo: cita descartada (no verifica en p.{pag}): «{cita[:90]}»")
        return ok

    reqs = []
    for doc, cond, cod, pag, cita in SANTIAGO_REQ:
        if check(cita, pag):
            reqs.append(dict(documento=doc, condicion=cond, codigo=cod, cita_textual=cita,
                             pagina=pag, fuente_url=url))
    hitos = []
    for et, ini, fin, pag, txt in SANTIAGO_HITOS:
        if check(txt, pag):
            hitos.append(dict(etapa=et, fecha_inicio=ini, fecha_fin=fin, fuente_url=url))
    # montos del cuadro p23 (linea "N TIPO $monto")
    p23 = pages[23]
    fondos = []
    for corto, nombre, etiqueta, tipos in SANTIAGO_TIPOS:
        m = re.search(r"^\d\s+" + re.escape(etiqueta) + r"\s+\$([\d.]+)\s*$", p23, re.M | re.I)
        monto = int(m.group(1).replace(".", "")) if m else None
        if monto is None:
            issue(f"munistgo: no se leyó monto de «{nombre}» en p.23 -> monto_max=None")
        benef = ("Juntas de Vecinos y Vecinas (art. 43 ley 19.418)" if corto == "FONDEVE"
                 else "Organizaciones comunitarias con directorio y Registro Municipal de "
                      "Transferencias de Fondos Públicos vigentes")
        if corto == "FONDEVE" and not check("dirigido a las Juntas de Vecinos y Vecinas", 22):
            benef = None
        ini, fin = date(2026, 3, 16), date(2026, 4, 10)
        fondos.append(dict(
            slug=f"munistgo-{slugify(corto)}-2026", nombre=nombre,
            institucion="Ilustre Municipalidad de Santiago", comuna="Santiago", alcance="comunal",
            monto_max=monto, fecha_inicio=ini, fecha_fin=fin, beneficiarios=benef,
            tipos_org=tipos, url_bases=url, fuente_url=url, extraido_en=ext,
            confianza=confianza(fin, monto, False, False),
            requisitos=[dict(r) for r in reqs], hitos=[dict(h) for h in hitos]))
        STATS["req_rows"] += len(reqs)
    issue("munistgo: tipos_org de FONSEVE y de los fondos temáticos = lista general (las bases no "
          "restringen destinatarios salvo FONDEVE -> junta_vecinos); es una inferencia.")
    issue("munistgo: el calendario p.8 tiene una inconsistencia ('Aprobación del Concejo' 18 de mayo "
          "a 02 de mayo): se omitió esa etapa. Las fechas del calendario son 'referenciales' según el PDF.")
    issue("munistgo: hito rendicion solo con fecha_fin (15-12-2026, p.37); las bases no dan inicio explícito.")
    adjs = dedup_adjs(parse_nomina_santiago(
        load_json(PDF_DIR / "munistgo_nomina_beneficiarios_2026.json"),
        load_json(PDF_DIR / "munistgo_nomina_beneficiarios_2026.json")["fuente_url"]))
    write_clean("munistgo", fondos, adjs)


# ---------------------------------------------------------------- Ñuñoa
LINEAMIENTOS = sorted([
    "FORTALECIMIENTO DE LA VIDA COMUNITARIA",
    "DESTINADOS A FOMENTAR LA PARTICIPACIÓN Y/O VINCULACIÓN CIUDADANA",
    "DESTINADOS A FOMENTAR LA PARTICIPACION Y /O VINCULACION CIUDADANA",
    "INCLUSIÓN Y/O DIVERSIDAD", "INCLUSION Y/O DIVERSIDAD", "CULTURA, EQUIPAMIENTO",
    "CAPACITACION Y OTRAS RELACIONADAS A SEGURIDAD",
    "CAPACITACION Y OTROS RELACIONADOS EN TEMAS DE SEGURIDAD", "CAMARAS DE SEGURIDAD",
    "DESTINADOS A FOMENTAR LA PARTICIPACION Y/O VINCULACION CIUDADANA",
    "MEDIO AMBIENTE", "IDENTIDAD BARRIAL", "INNOVACION", "ILUMINACION", "ILUMINACIÓN",
    "IFRAESTRUCTURA", "CALIDAD DE VIDA", "EMPRENDIMIENTO",
    "INFRAESTRUCTURA", "EQUIPAMIENTO", "BIENESTAR", "DEPORTE", "CULTURA", "SALUD", "CAMARAS",
], key=len, reverse=True)
NUNOA_FONDOS = ["CORAZÓN DE BARRIO", "ÑUÑOA MÁS SEGURA", "FONDEVE"]


def parse_nunoa(pdf: dict, adjudicado: bool) -> list[dict]:
    url = pdf["fuente_url"]
    texto_all = " ".join(p["texto"] for p in pdf["paginas"])
    m = re.search(r"/(20\d\d)/", url)
    anio = int(m.group(1)) if m else None
    if "2025" in texto_all:
        anio = 2025
    estado = "NO ADJUDICADO" if not adjudicado else "ADJUDICADO"
    out, fondeve, otros = [], 0, 0
    for p in pdf["paginas"]:
        for ln in p["texto"].split("\n"):
            ln = ln.strip()
            if not ln.endswith(estado) or ln.startswith("FONDO ORGANIZACI"):
                if ln and not ln.startswith("FONDO ORGANIZACI") and "ACTA DE ADJUDICACI" not in ln:
                    otros += 1
                continue
            body = ln[: -len(estado)].strip()
            fondo = next((f for f in NUNOA_FONDOS if body.startswith(f)), None)
            if not fondo:
                otros += 1
                continue
            rest = body[len(fondo):].strip()
            if fondo == "FONDEVE":
                fondeve += 1  # organizacion y proyecto sin separador en el texto
                continue
            if "  " in rest:  # columnas separadas por doble espacio (Ñuñoa Más Segura)
                partes = [x.strip() for x in re.split(r"\s{2,}", rest) if x.strip()]
                if len(partes) < 2:
                    otros += 1
                    continue
                org, lin = partes[0], partes[-1]
            else:
                lin = next((l for l in LINEAMIENTOS if rest.endswith(" " + l)), None)
                if not lin:
                    otros += 1
                    continue
                org = rest[: -len(lin)].strip(" ,")
            out.append({"fondo_nombre": fondo.title().replace("De ", "de ") if fondo != "FONDEVE" else fondo,
                        "organizacion": org, "proyecto": lin.capitalize() if lin.isupper() else lin, "monto": None,
                        "anio": anio, "comuna": "Ñuñoa", "adjudicado": adjudicado,
                        "fuente_url": url})
    issue(f"nunoa ({'adjudicados' if adjudicado else 'no adjudicados'}): {len(out)} filas; "
          f"{fondeve} filas FONDEVE omitidas (organización y proyecto vienen pegados sin separador); "
          f"{otros} líneas no reconocidas/omitidas. anio={anio} tomado de la URL del PDF (/{anio}/), "
          f"el texto no lo indica. 'proyecto' = lineamiento (el PDF no lista nombre de proyecto ni monto).")
    return out


# (documento, condicion, codigo, pagina, cita) por fondo concursable 2026 de Ñuñoa
_NU_TABLA = {
    "postulacion": "Inicio y cierre de postulacionesInicio y cierre de postulaciones 14 de mayo14 de mayo 29 de mayo29 de mayo",
    "evaluacion": "Evaluación técnicaEvaluación técnica 5 de junio5 de junio 12 de junio12 de junio",
    "adjudicacion": "Aprobación del Concejo MunicipalAprobación del Concejo Municipal 17 de junio (fecha de concejo municipal)17 de junio (fecha de concejo municipal)\nPublicación de resultadosPublicación de resultados 18 de junio18 de junio",
    "rendicion": "Rendición de cuentasRendición de cuentas Hasta el 31 de diciembre de 2026Hasta el 31 de diciembre de 2026",
}
_NU_COMUN_CB = [  # Corazon de Barrio y Ñuñoa + Segura comparten texto en p.3 (misma pagina)
    ("Personalidad jurídica y directiva vigentes", "Al momento de la postulación", "personalidad_juridica", 3,
     "Contar con Personalidad Jurídica y Directiva Vigente al momento de la postulación"),
    ("Inscripción en el Registro Central de Colaboradores del Estado y Municipalidades (RCEEM)", None,
     "registro_19862", 3, "Estar inscrito en el Registro Central de Colaboradores del Estado y Municipalidades (RCEEM)"),
    ("Rendiciones de cuentas al día con la Municipalidad", "Fondos de años anteriores", None, 3,
     "deberán estar al día en rendiciones de cuentas de recursos otorgados por la Municipalidad"),
    ("Antigüedad de dos años como organización constituida", None, None, 3,
     "Tener antigüedad de dos años como organización constituida"),
    ("Certificado de Directorio Vigente o de Personería del representante legal", "Emitido por organismo competente (OBLIGATORIO)",
     "vigencia_directiva", 3, "Directorio Vigente (para organizaciones comunitarias y/o funcionales) o de Personería del"),
    ("Fotocopia del carnet de identidad del representante legal", "Vigente, por ambos lados (OBLIGATORIO)", None, 3,
     "Carnet de Identidad vigente del representante legal por ambos lados"),
    ("E-RUT de la organización", "Emitido por el SII (OBLIGATORIO)", None, 3, "E-RUT de la Organización emitido por SII"),
    ("Certificado de vigencia de la organización", "Antigüedad no mayor a 30 días (OBLIGATORIO)", "personalidad_juridica", 3,
     "Vigencia de la Organización (antigüedad no mayor a 30 días)"),
    ("Certificado de inscripción en el Registro Ley 19.862", "Registro Central de Colaboradores del Estado (OBLIGATORIO)",
     "registro_19862", 3, "inscripción en el Registro Ley 19.862 (Registro Central de Colaboradores del Estado)"),
    ("Fotocopia de la cuenta bancaria de la organización", "Plazo extraordinario de 60 días corridos desde la adjudicación si no tiene (OBLIGATORIO)",
     None, 3, "Fotocopia de la cuenta bancaria a nombre de la organización"),
    ("Anexo 1: Formulario de Proyecto", "OBLIGATORIO", None, 3, "Anexo 1: Formulario de Proyecto"),
    ("Anexo 2: Carta de Compromiso de la directiva", "Aceptando bases y ejecución del proyecto, firmada (OBLIGATORIO)", None, 3,
     "Anexo 2: Carta de Compromiso de la directiva (aceptando bases y ejecución del proyecto)"),
]
NUNOA_2026 = [
    dict(slug="nunoa-fondeve-2026", nombre="Fondo de Desarrollo Vecinal (FONDEVE) Ñuñoa 2026",
         src="nunoa_bases_fondeve_2026.json", monto=("monto máximo de $5.000.000", 2),
         tipos=["junta_vecinos"],
         benef=("Exclusivamente las Juntas de Vecinos de la comuna de Ñuñoa, que cuenten con su directorio activo, actualizado y vigente", 2),
         benef_txt="Juntas de Vecinos de Ñuñoa con directorio activo, actualizado y vigente; organizaciones funcionales o de copropiedad solo patrocinadas por una Junta de Vecinos",
         reqs=[
             ("Directorio activo, actualizado y vigente (Junta de Vecinos)", "Postulación directa", "vigencia_directiva", 2,
              "Exclusivamente las Juntas de Vecinos de la comuna de Ñuñoa, que cuenten con su directorio activo, actualizado y vigente"),
             ("Personalidad jurídica y directiva vigentes", "Durante todo el proceso del concurso", "personalidad_juridica", 2,
              "Contar con personalidad jurídica y directiva vigente durante todo el proceso del concurso"),
             ("Inscripción en el Registro Central de Colaboradores del Estado y Municipalidades (RCEEM)", None, "registro_19862", 2,
              "Estar inscritas en el Registro Central de Colaboradores del Estado y Municipalidades (RCEEM)"),
             ("Cuentas de fondos públicos municipales anteriores rendidas y aprobadas", None, None, 2,
              "Tener rendidas y aprobadas las cuentas de fondos públicos municipales otorgados en años anteriores"),
             ("Antigüedad de dos años desde la constitución", None, None, 3,
              "Tener una antigüedad de dos años contados desde su constitución"),
             ("Fotocopia del carnet de identidad del representante legal", "Vigente", None, 3,
              "Fotocopia del Carnet de Identidad vigente, del representante legal"),
             ("E-RUT de la organización", "Emitido por el SII", None, 3, "E-RUT de la Organización emitido por SII"),
             ("Certificado de vigencia de la organización", "Antigüedad no mayor a 30 días; Registro Civil o Secretaría Municipal",
              "personalidad_juridica", 3,
              "(antigüedad no mayor a 30 días) emitido por el Registro Civil o Secretaría Municipal"),
             ("Certificado de directorio vigente", None, "vigencia_directiva", 3, "Certificado de Directorio Vigente"),
             ("Fotocopia de la cuenta bancaria de la institución", "Plazo extraordinario de 60 días si no tiene cuenta", None, 3,
              "Fotocopia de la cuenta bancaria a nombre de la institución"),
             ("Certificado de inscripción en el Registro Central de Colaboradores del Estado (Ley 19.862)", None, "registro_19862", 3,
              "Certificado de inscripción en el Registro Central de Colaboradores del Estado (Ley 19.862)"),
             ("Anexo 1: Formulario de Proyecto FONDEVE", "Completo", None, 3, "Anexo 1: Formulario de Proyecto FONDEVE completo"),
             ("Anexo 2: Carta de Aceptación de las Bases", None, None, 3, "Anexo 2: Carta de Aceptación de las Bases"),
             ("Anexo 3: Compromiso de la directiva", None, None, 3, "Anexo 3: Compromiso de la directiva"),
             ("Documentación técnica y autorizaciones para intervenir Bienes Nacionales de Uso Público (BNUP)",
              "Solo si el proyecto interviene BNUP", None, 2,
              "las organizaciones deberán adjuntar la documentación técnica y administrativa que acredite la factibilidad de su ejecución"),
         ]),
    dict(slug="nunoa-corazon-de-barrio-2026", nombre="Corazón de Barrio Ñuñoa 2026",
         src="nunoa_bases_corazon_barrio_2026.json", monto=("monto máximo de $3.000.000", 2),
         tipos=["junta_vecinos", "organizacion_funcional", "otra_osc"],
         benef=("Podrán postular organizaciones comunitarias funcionales o territoriales con personalidad jurídica vigente y domicilio en la comuna de Ñuñoa", 2),
         benef_txt="Organizaciones comunitarias funcionales o territoriales con personalidad jurídica vigente y domicilio en Ñuñoa (juntas de vecinos, comités de seguridad, copropiedades con personalidad jurídica, entre otras); la presentación menciona también fundaciones y corporaciones",
         reqs=[(d, c, k, 2, t) if t.startswith("Contar con Personalidad") else (d, c, k, pg, t)
               for d, c, k, pg, t in _NU_COMUN_CB]),  # en Corazón de Barrio esa línea cae en p.2
    dict(slug="nunoa-mas-segura-2026", nombre="Ñuñoa más Segura 2026",
         src="nunoa_bases_mas_segura_2026.json", monto=("monto máximo de $3.000.000", 2),
         tipos=["junta_vecinos", "organizacion_funcional"],
         benef=("Podrán postular organizaciones comunitarias funcionales o territoriales con personalidad jurídica vigente y domicilio en la comuna de Ñuñoa", 3),
         benef_txt="Organizaciones comunitarias funcionales o territoriales con personalidad jurídica vigente y domicilio en Ñuñoa (juntas de vecinos, comités de seguridad, copropiedades con personalidad jurídica, entre otras)",
         reqs=_NU_COMUN_CB + [
             ("Permiso de obra menor (o similar) para instalaciones permanentes en espacio público", "Solo si el proyecto deja una instalación permanente", None, 2,
              "debe adjuntar al momento de postular el permiso de obra menor y/o similar que corresponda"),
         ]),
]


def norm_nunoa_fondos() -> list[dict]:
    out = []
    for cfg in NUNOA_2026:
        src = PDF_DIR / cfg["src"]
        pdf = load_json(src)
        url = pdf["fuente_url"]
        pages = {p["pagina"]: p["texto"] for p in pdf["paginas"]}
        slug = cfg["slug"]

        def check(cita: str, pag: int) -> bool:
            STATS["citas_total"] += 1
            ok = cita_en_pagina(cita, pages.get(pag, ""))
            if ok:
                STATS["citas_ok"] += 1
            else:
                issue(f"{slug}: cita descartada (no verifica en p.{pag}): «{cita[:90]}»")
            return ok

        reqs = []
        for doc, cond, cod, pag, cita in cfg["reqs"]:
            if check(cita, pag):
                reqs.append(dict(documento=doc, condicion=cond, codigo=cod, cita_textual=cita,
                                 pagina=pag, fuente_url=url))
                STATS["req_rows"] += 1
        # monto
        m = re.search(r"(\d{1,3}(?:\.\d{3})+)", cfg["monto"][0])
        monto = int(m.group(1).replace(".", "")) if m and check(cfg["monto"][0], cfg["monto"][1]) else None
        if monto is None:
            issue(f"{slug}: monto máximo no verificado -> monto_max=None")
        benef = cfg["benef_txt"] if check(*cfg["benef"]) else None
        hitos = []
        fechas = {"postulacion": (date(2026, 5, 14), date(2026, 5, 29)),
                  "evaluacion": (date(2026, 6, 5), date(2026, 6, 12)),
                  "adjudicacion": (date(2026, 6, 17), date(2026, 6, 18)),
                  "rendicion": (None, date(2026, 12, 31))}
        for et, (ini, fin) in fechas.items():
            if check(_NU_TABLA[et], 2):
                hitos.append(dict(etapa=et, fecha_inicio=ini, fecha_fin=fin, fuente_url=url))
        ini, fin = fechas["postulacion"]
        out.append(dict(
            slug=slug, nombre=cfg["nombre"], institucion="Ilustre Municipalidad de Ñuñoa", comuna="Ñuñoa",
            alcance="comunal", monto_max=monto, fecha_inicio=ini, fecha_fin=fin, beneficiarios=benef,
            tipos_org=cfg["tipos"], url_bases=url, fuente_url=url, extraido_en=mtime(src),
            confianza=confianza(fin, monto, True, False), requisitos=reqs, hitos=hitos))
    issue("nunoa 2026 (FONDEVE, Corazón de Barrio, Ñuñoa más Segura): el calendario p.2 no trae año en "
          "las fechas de postulación/evaluación/adjudicación ('14 de mayo'); se asumió 2026 (decreto del 13-05-2026) "
          "-> fecha inferida, confianza -0.2.")
    issue("nunoa 2026: sin hito 'subsanacion': las bases no fijan etapa de subsanación (solo 'Revisión de admisibilidad' "
          "1-4 de junio). Hito adjudicacion = Aprobación del Concejo (17-jun) a Publicación de resultados (18-jun), "
          "fechas 'podrán variar' según las bases. Rendición: solo fecha_fin 31-12-2026.")
    issue("nunoa 2026: tipos_org inferidos: FONDEVE solo juntas de vecinos (organizaciones funcionales/copropiedad "
          "solo vía patrocinio de una JJVV); Corazón de Barrio incluye otra_osc por mención de fundaciones y "
          "corporaciones en la presentación; Más Segura = juntas de vecinos y organizaciones funcionales "
          "(comités de seguridad y copropiedades quedan bajo 'entre otras').")
    issue("nunoa 2026: la p.7 de cada PDF solo trae firma electrónica; los nombres de autoridades firmantes y "
          "direcciones no se copiaron. Montos: FONDEVE $5.000.000 por proyecto; Corazón de Barrio y Más Segura "
          "$3.000.000 por proyecto (fondo total $100.000.000 c/u, no modelado).")
    return out


def norm_nunoa() -> None:
    adj = parse_nunoa(load_json(PDF_DIR / "nunoa_adjudicados.json"), True)
    noadj = parse_nunoa(load_json(PDF_DIR / "nunoa_no_adjudicados.json"), False)
    write_clean("nunoa", norm_nunoa_fondos(), dedup_adjs(adj + noadj))
    issue("nunoa: sin direcciones, RUT ni montos en las nóminas; mapa a nivel de comuna. Se revisaron "
          "manualmente los nombres cortos sin palabra de organización: todos son organizaciones "
          "(p. ej. 'Teatro La Raíz'), ninguna fila omitida por persona natural.")


# ---------------------------------------------------------------- La Pintana
def norm_lapintana() -> None:
    src = PDF_DIR / "lapintana_bases_pmv_2026.json"
    url = "https://pmv.dideco.cl/Bases-Fondo-PMV-2026-Con-Todas-Las-Organizaciones.pdf"
    f = dict(slug="lapintana-fondo-pmv-2026", nombre="Fondo PMV 2026",
             institucion="Municipalidad de La Pintana", comuna="La Pintana", alcance="comunal",
             url_bases=url, fuente_url=url, extraido_en=mtime(src), confianza=0.1)
    write_clean("lapintana", [f], [])
    issue("lapintana: PDF escaneado sin texto (OCR no hecho) -> fondo mínimo, confianza 0.1, "
          "sin requisitos, fechas ni monto.")


# ---------------------------------------------------------------- Firecrawl (fondos.gob / Santander)
ORG_SET = ["junta_vecinos", "organizacion_funcional", "otra_osc"]


def tipos_desde(benef: str | None) -> list[str]:
    b = (benef or "").lower()
    if "territorial" in b or "funcional" in b:
        return ["junta_vecinos", "organizacion_funcional", "otra_osc"]
    if "interés público" in b or "interes publico" in b:
        return ["otra_osc"]
    if "organizaciones" in b:
        return ORG_SET
    if "persona jurídica" in b or "persona juridica" in b:
        return ["otra_osc"]
    return []


def alcance_inst(inst: str) -> tuple[str, str | None]:
    i = inst.lower()
    if "municipalidad" in i:
        m = re.search(r"municipalidad de (?:la )?(.+)$", inst, re.I)
        return "comunal", (m.group(1).strip() if m else None)
    if "gobierno regional" in i:
        return "regional", None
    return "nacional", None


def cod_req(doc: str, cond: str | None) -> str | None:
    t = f"{doc} {cond or ''}".lower()
    if "19.862" in t or "19862" in t or "receptor" in t and "fondos p" in t:
        return "registro_19862"
    if "personalidad jur" in t:
        return "personalidad_juridica"
    if "vigencia del directorio" in t or "directiva vigente" in t or "directorio vigente" in t:
        return "vigencia_directiva"
    return None


def norm_fondosgob() -> None:
    src = RAW_DIR / "fondosgob.json"
    raw = load_json(src)
    ext = mtime(src)
    md_cache = {it["cache_key"]: (load_json(CACHE_DIR / f"{it['cache_key']}.json").get("markdown") or "")
                for it in raw["items"]}
    bases = {it["url"]: it for it in raw["items"] if it["tipo"] == "bases" and it["json"]}
    fondos: dict[tuple, dict] = {}
    descartados = []
    for it in raw["items"]:
        if it["tipo"] != "listado" or not it["json"]:
            continue
        md = md_cache[it["cache_key"]]
        for f in it["json"].get("fondos", []):
            nombre = f["nombre"]
            if norm(nombre) not in norm(md):
                descartados.append(f"{nombre} ({it['cache_key']})")
                continue
            inst = f["institucion"]
            alc, comuna = alcance_inst(inst)
            fin, inf_f = parse_fecha(f.get("fecha_fin_texto"))
            ini, _ = parse_fecha(f.get("fecha_inicio_texto"))
            if f.get("fecha_fin_texto") and f["fecha_fin_texto"] not in md:
                fin = None
            monto = monto_clp(f.get("monto_max_texto"))
            det = f.get("url_detalle") or it["url"]
            b = bases.get(det)
            reqs, url_bases, hitos = [], f.get("url_bases"), []
            benef = f.get("beneficiarios")
            if b:
                bj, bmd = b["json"], md_cache[b["cache_key"]]
                benef = bj.get("beneficiarios") or benef
                if bj.get("monto_max_texto") and monto is None:
                    monto = monto_clp(bj["monto_max_texto"])
                for r in bj.get("requisitos", []):
                    cita = (r.get("cita_textual") or "").strip().strip('"')
                    STATS["citas_total"] += 1
                    if cita and cita_en_texto(cita, bmd):
                        STATS["citas_ok"] += 1
                        STATS["req_rows"] += 1
                        reqs.append(dict(documento=r["documento"], condicion=r.get("condicion"),
                                         codigo=cod_req(r["documento"], r.get("condicion")),
                                         cita_textual=cita, pagina=None, fuente_url=det))
                    else:
                        issue(f"fondosgob «{nombre[:40]}»: cita de requisito descartada (no está en el "
                              f"markdown cacheado): «{cita[:80]}»")
                mm = re.search(r"Bases del Concurso.*?\[(https?://[^\]\s]+)\]", bmd, re.S)
                if mm:
                    url_bases = mm.group(1)
                for h in bj.get("hitos", []):
                    if "resultados" in h["etapa"].lower():
                        d, inf = parse_fecha(h.get("fecha_fin_texto"))
                        if d and h["fecha_fin_texto"] in bmd:
                            hitos.append(dict(etapa="adjudicacion", fecha_inicio=None, fecha_fin=d,
                                              fuente_url=det))
            if ini or fin:
                hitos.insert(0, dict(etapa="postulacion", fecha_inicio=ini, fecha_fin=fin, fuente_url=det))
            if fin is None:
                issue(f"fondosgob «{nombre[:50]}»: sin fecha de cierre verificable.")
            key = (norm(nombre), norm(inst))
            if key in fondos:
                continue
            fondos[key] = dict(
                slug="fondosgob-" + slugify(nombre)[:70], nombre=nombre, institucion=inst,
                comuna=comuna, alcance=alc, monto_max=monto, fecha_inicio=ini, fecha_fin=fin,
                beneficiarios=benef, tipos_org=tipos_desde(benef), url_bases=url_bases,
                fuente_url=det, extraido_en=ext, confianza=confianza(fin, monto, inf_f, True),
                requisitos=reqs, hitos=hitos)
    for d in descartados:
        issue(f"fondosgob: fondo descartado (su nombre no aparece en el markdown cacheado): {d}")
    # slugs unicos
    seen = set()
    for f in fondos.values():
        s, n = f["slug"], 2
        while f["slug"] in seen:
            f["slug"] = f"{s}-{n}"
            n += 1
        seen.add(f["slug"])
    issue("fondosgob: solo 9 fondos en los listados extraídos (Firecrawl devolvió una muestra de cada "
          "categoría); requisitos solo para FFOIP y Subvención Pudahuel (items 'bases'). Sin 'pagina' (web).")
    issue("fondosgob: monto_max = mayor monto citado en el texto ('Entre $X y $Y' -> Y); 'No aplica'/'-' -> None.")
    write_clean("fondosgob", list(fondos.values()), [])


def norm_santander() -> None:
    src = RAW_DIR / "santander.json"
    raw = load_json(src)
    ext = mtime(src)
    items = {it["cache_key"]: it for it in raw["items"]}
    home = items["santander_home"]
    md_home = load_json(CACHE_DIR / "santander_home.json").get("markdown") or ""
    fondos = []
    for f in (home["json"] or {}).get("fondos", []):
        nombre = f["nombre"]
        if norm(nombre) not in norm(md_home):
            issue(f"santander: fondo descartado (nombre no está en el markdown cacheado): {nombre}")
            continue
        anio = int(m.group(1)) if (m := re.search(r"(20\d\d)", nombre)) else None
        ini, inf1 = parse_fecha(f.get("fecha_inicio_texto"), anio)
        fin, inf2 = parse_fecha(f.get("fecha_fin_texto"), anio)
        if f.get("fecha_fin_texto") and f["fecha_fin_texto"].lower() not in md_home.lower():
            fin = None
        monto = monto_clp(f.get("monto_max_texto"))
        # requisitos: solo item santander_bases_1_pdf, verificados contra su markdown
        reqs = []
        pdf_it = items.get("santander_bases_1_pdf")
        if pdf_it and pdf_it["json"]:
            pmd = load_json(CACHE_DIR / "santander_bases_1_pdf.json").get("markdown") or ""
            for r in pdf_it["json"].get("requisitos", []):
                cita = (r.get("cita_textual") or "").strip()
                STATS["citas_total"] += 1
                if cita and cita_en_texto(cita, pmd):
                    STATS["citas_ok"] += 1
                    STATS["req_rows"] += 1
                    reqs.append(dict(documento=r["documento"], condicion=r.get("condicion"),
                                     codigo=cod_req(r["documento"], r.get("condicion")),
                                     cita_textual=cita, pagina=None, fuente_url=f["url_bases"]))
                else:
                    issue(f"santander: cita de requisito descartada (no está en el markdown cacheado): «{cita[:80]}»")
        hitos = [dict(etapa="postulacion", fecha_inicio=ini, fecha_fin=fin, fuente_url=f["url_detalle"] or home["url"])]
        fondos.append(dict(
            slug="santander-fondos-concursables-2026", nombre=nombre, institucion="Banco Santander",
            comuna=None, alcance="privado", monto_max=monto, fecha_inicio=ini, fecha_fin=fin,
            beneficiarios=f.get("beneficiarios"),
            tipos_org=["junta_vecinos", "adulto_mayor", "club_deportivo", "centro_cultural", "otra_osc"],
            url_bases=f.get("url_bases"), fuente_url=home["url"], extraido_en=ext,
            confianza=confianza(fin, monto, inf1 or inf2, True), requisitos=reqs, hitos=hitos))
    issue("santander: fechas sin año ('miércoles 06 de mayo'): año 2026 tomado del nombre del fondo (inferido, -0.2).")
    issue("santander: item santander_bases_1 ignorado (placeholders 'Copia la frase exacta...'). "
          "El markdown de santander_bases_1_pdf es solo el visor PDF.js (sin texto de bases), por lo que "
          "ninguna cita de requisito verifica -> 0 requisitos. Sin monto_max publicado.")
    issue("santander: tipos_org tomado de la lista 'entre ellas...' del markdown (juntas de vecinos, clubes de "
          "adulto mayor/deportivos, centros culturales, fundaciones/corporaciones).")
    write_clean("santander", fondos, [])


# ---------------------------------------------------------------- main
def main() -> None:
    for fn in (norm_munistgo, norm_nunoa, norm_lapintana, norm_fondosgob, norm_santander):
        fn()
    ISSUES.parent.mkdir(parents=True, exist_ok=True)
    ISSUES.write_text("# Issues de normalize.py\n\n" + "\n".join(dict.fromkeys(ISSUE_LINES)) + "\n",
                      encoding="utf-8")
    print(f"Citas verificadas: {STATS['citas_ok']}/{STATS['citas_total']} "
          f"(requisitos escritos con cita: {STATS['req_rows']})")
    for k, v in META.items():
        c = f"{v['conf']:.2f}" if v["conf"] is not None else "-"
        print(f"{k:10s} fondos={v['fondos']} fondos_fecha+monto={v['fondos_ok']} req={v['req']} "
              f"max_req/fondo={v['max_req']} adj={v['adj']} conf_media={c}")


if __name__ == "__main__":
    main()
