"""Extrae fondos abiertos de fondos.gob.cl con Firecrawl -> data/raw/fondosgob.json.

Presupuesto: home (1) + listados (3) + bases (<=2) = 6 llamadas nuevas como máximo.
"""
import sys, pathlib  # noqa: E401
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from datetime import datetime, timezone

from _fc import scrape, save_raw, log_issue
from schemas import *  # noqa: F401,F403

FUENTE = "fondosgob"
MIN_MD = 500

HOME_URL = "https://fondos.gob.cl/"

# Búsqueda por categoría: el sitio filtra por categoría en la ruta /searchernew/<categoria>/
# (encontrada en los links del home). El filtro de estado "Abierto" no aparece como parámetro
# en la URL, así que se pide en el prompt y se filtra en la extracción.
LISTADO_URLS = [
    ("https://fondos.gob.cl/searchernew/participaci%c3%b3n%20ciudadana/", "fondosgob_listado_participacion"),
    ("https://fondos.gob.cl/searchernew/ciudad%2c%20vivienda%20e%20infraestructura/", "fondosgob_listado_ciudad"),
    ("https://fondos.gob.cl/searchernew/seguridad%20ciudadana/", "fondosgob_listado_seguridad"),
]
LISTADO_EXTRA = " Solo fondos abiertos de Participación Ciudadana, Ciudad/vivienda o Seguridad Ciudadana."

PALABRAS_COMUNITARIAS = ("comunitar", "vecin", "junta", "organizaci", "social", "territorial")

items = []


def registrar(url, tipo, key, doc):
    item = {
        "url": url,
        "tipo": tipo,
        "cache_key": key,
        "json": doc.get("json"),
        "error": doc.get("error"),
        "tiene_markdown": bool(doc.get("markdown")),
    }
    if not item["error"] and len(doc.get("markdown") or "") < MIN_MD and tipo != "bases":
        log_issue(FUENTE, f"markdown corto ({len(doc.get('markdown') or '')} chars) en {url} (posible JS)")
    items.append(item)
    return item


# Paso 1: home (links y markdown para ubicar buscador/listados)
home = scrape(HOME_URL, key="fondosgob_home", formats=["markdown", "links"])
registrar(HOME_URL, "home", "fondosgob_home", home)
if home.get("error"):
    log_issue(FUENTE, f"error en home: {home['error']}")
else:
    print("Links de home:")
    for l in home.get("links") or []:
        print("  ", l)
    print("Trozo del markdown:")
    print((home.get("markdown") or "")[:1500])

# Paso 2: listados por categoría
listado_fondos = []
for url, key in LISTADO_URLS:
    doc = scrape(url, key=key, json_schema=LISTADO_FONDOS,
                 prompt=LISTADO_PROMPT + LISTADO_EXTRA, formats=["markdown", "links"])
    registrar(url, "listado", key, doc)
    if doc.get("error"):
        log_issue(FUENTE, f"error en listado {url}: {doc['error']}")
        continue
    fondos = ((doc.get("json") or {}).get("fondos")) or []
    if not fondos:
        log_issue(FUENTE, f"listado sin fondos extraídos: {url}")
    for f in fondos:
        f["_listado"] = url
        listado_fondos.append(f)

abiertos = [f for f in listado_fondos if "abiert" in (f.get("estado") or "").lower()]
print(f"Fondos listados: {len(listado_fondos)}; abiertos: {len(abiertos)}")
from datetime import date
import re
for f in abiertos:
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", f.get("fecha_fin_texto") or "")
    if m and date(int(m[3]), int(m[2]), int(m[1])) < date.today():
        log_issue(FUENTE, f"'{f.get('nombre')}' figura abierto pero fecha_fin_texto={f.get('fecha_fin_texto')} ya pasó; verificar estado")
if not abiertos:
    log_issue(FUENTE, "ningún fondo abierto en los listados de las 3 categorías")
for f in abiertos:
    print("  -", f.get("nombre"), "|", f.get("estado"), "|", f.get("fecha_fin_texto"), "|", f.get("url_bases") or f.get("url_detalle"))

# Paso 3: bases de hasta 2 fondos dirigidos a organizaciones comunitarias
candidatos = []
for f in abiertos:
    texto = (f.get("beneficiarios") or "").lower()
    if any(p in texto for p in PALABRAS_COMUNITARIAS):
        url = f.get("url_bases") or f.get("url_detalle")
        if url:
            candidatos.append((f, url))
for i, (f, url) in enumerate(candidatos[:2], start=1):
    doc = scrape(url, key=f"fondosgob_bases_{i}", json_schema=BASES_FONDO, prompt=BASES_PROMPT,
                 formats=["markdown", "links"])
    registrar(url, "bases", f"fondosgob_bases_{i}", doc)
    if doc.get("error"):
        log_issue(FUENTE, f"error en bases de '{f.get('nombre')}' ({url}): {doc['error']}")

if not candidatos:
    log_issue(FUENTE, "ningún fondo abierto con beneficiarios comunitarios para pedir bases")

for f in abiertos:
    f.pop("_listado", None)

save_raw(FUENTE, {
    "fuente": FUENTE,
    "generado_en": datetime.now(timezone.utc).isoformat(),
    "items": items,
})
print(f"OK: {len(items)} items -> data/raw/{FUENTE}.json")
