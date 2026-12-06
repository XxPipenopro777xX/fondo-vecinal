"""Extrae las bases del Fondo PMV 2026 (La Pintana) desde el PDF oficial."""
import sys, pathlib, datetime
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from _fc import scrape, save_raw, log_issue, ROOT
from schemas import *

FUENTE = "lapintana"
URL = "https://pmv.dideco.cl/Bases-Fondo-PMV-2026-Con-Todas-Las-Organizaciones.pdf"
KEY = "lapintana_bases"

_iss = ROOT / "data" / "issues" / f"{FUENTE}.md"
if _iss.exists():
    _iss.unlink()

doc = scrape(URL, key=KEY, json_schema=BASES_FONDO, prompt=BASES_PROMPT, formats=["markdown"])
if doc.get("error"):
    log_issue(FUENTE, f"bases {URL}: {doc['error']}")
elif len(doc.get("markdown") or "") < 500:
    log_issue(FUENTE, f"bases {URL}: markdown casi vacío ({len(doc.get('markdown') or '')} chars), posible PDF escaneado")

n_req = len(((doc.get("json") or {}).get("requisitos")) or [])
print(f"Requisitos extraídos: {n_req}")

out = save_raw(FUENTE, {
    "fuente": FUENTE,
    "generado_en": datetime.datetime.now().isoformat(timespec="seconds"),
    "items": [{
        "url": URL,
        "tipo": "bases",
        "cache_key": KEY,
        "json": doc.get("json"),
        "error": doc.get("error"),
        "tiene_markdown": bool(doc.get("markdown")),
    }],
})
print(f"Escrito: {out}")
