"""Extrae fondos concursables de Banco Santander Chile con Firecrawl -> data/raw/santander.json.

Presupuesto: listado (1) + bases (<=2) = 3 llamadas nuevas como máximo.
"""
import sys, pathlib, json  # noqa: E401
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from datetime import datetime, timezone

from _fc import scrape, save_raw, log_issue
from schemas import *  # noqa: F401,F403

FUENTE = "santander"
MIN_MD = 500
LISTADO_URL = "https://banco.santander.cl/nuestro-banco/sostenibilidad/fondos-concursables"
PALABRAS_COMUNITARIAS = ("social", "comunitar", "vecin", "organizaci", "junta", "territorial")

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
    if item["error"]:
        log_issue(FUENTE, f"error en {tipo} {url}: {item['error']}")
    elif tipo == "listado" and len(doc.get("markdown") or "") < MIN_MD:
        log_issue(FUENTE, f"markdown corto ({len(doc.get('markdown') or '')} chars) en {url} (posible JS)")
    items.append(item)


doc = scrape(LISTADO_URL, key="santander_home", json_schema=LISTADO_FONDOS, prompt=LISTADO_PROMPT,
             formats=["markdown", "links"])
registrar(LISTADO_URL, "listado", "santander_home", doc)

fondos = []
if not doc.get("error"):
    fondos = ((doc.get("json") or {}).get("fondos")) or []
    print(f"Fondos listados: {len(fondos)}")
    for f in fondos:
        print("  -", f.get("nombre"), "|", f.get("estado"), "|", f.get("fecha_fin_texto"), "|", f.get("url_bases") or f.get("url_detalle"))
    if not fondos:
        log_issue(FUENTE, "listado sin fondos extraídos (posible contenido por JS)")

# Bases de hasta 2 fondos dirigidos a organizaciones sociales/comunitarias
candidatos = []
for f in fondos:
    texto = (f.get("beneficiarios") or "").lower()
    if any(p in texto for p in PALABRAS_COMUNITARIAS):
        url = f.get("url_bases") or f.get("url_detalle")
        if url:
            candidatos.append((f, url))
for i, (f, url) in enumerate(candidatos[:2], start=1):
    d = scrape(url, key=f"santander_bases_{i}", json_schema=BASES_FONDO, prompt=BASES_PROMPT,
               formats=["markdown", "links"])
    registrar(url, "bases", f"santander_bases_{i}", d)
    # Página casi vacía (el contenido real suele ser un PDF): reintento único parseando PDF.
    placeholder = "Copia la frase" in json.dumps(d.get("json") or {}, ensure_ascii=False)
    if not d.get("error") and (len(d.get("markdown") or "") < MIN_MD or placeholder):
        log_issue(FUENTE, f"bases {url} sin contenido real ({len(d.get('markdown') or '')} chars, placeholder={placeholder}); reintento con parsers=pdf")
        d2 = scrape(url, key=f"santander_bases_{i}_pdf", json_schema=BASES_FONDO, prompt=BASES_PROMPT,
                    formats=["markdown", "links"], parsers=["pdf"])
        registrar(url, "bases", f"santander_bases_{i}_pdf", d2)

if not candidatos:
    log_issue(FUENTE, "ningún fondo listado dirigido a organizaciones sociales/comunitarias con URL de bases")

save_raw(FUENTE, {
    "fuente": FUENTE,
    "generado_en": datetime.now(timezone.utc).isoformat(),
    "items": items,
})
print(f"OK: {len(items)} items -> data/raw/{FUENTE}.json")
