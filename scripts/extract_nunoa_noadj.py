"""Extrae la nómina de proyectos no adjudicados de Ñuñoa (página de resultados + PDF/XLS de respaldo si viene vacía)."""
import sys, pathlib, re, datetime
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from _fc import scrape, save_raw, log_issue, ROOT
from schemas import *

FUENTE = "nunoa_noadj"
URL = "https://www.nunoa.cl/resultados-fondos-de-concursables-proyectos-no-adjudicados/"
KEY_HOME = "nunoa_noadj_home"
# Presupuesto Firecrawl compartido (máx. 12 llamadas entre los 4 scripts): 1 respaldo como máximo.
MAX_RESPALDO = 1
PALABRAS = ["adjudic", "nomina", "nómina", "resultado", "listado", "fondo", "concurso"]

_iss = ROOT / "data" / "issues" / f"{FUENTE}.md"
if _iss.exists():
    _iss.unlink()


def anio(url: str) -> int:
    años = [int(a) for a in re.findall(r"(20\d\d)", url)]
    return max(años) if años else 0


def item(url, tipo, key, doc):
    return {
        "url": url,
        "tipo": tipo,
        "cache_key": key,
        "json": doc.get("json"),
        "error": doc.get("error"),
        "tiene_markdown": bool(doc.get("markdown")),
    }


items = []
home = scrape(URL, key=KEY_HOME, json_schema=NOMINA, formats=["markdown", "links"])
items.append(item(URL, "nomina", KEY_HOME, home))
if home.get("error"):
    log_issue(FUENTE, f"home {URL}: {home['error']}")

filas = ((home.get("json") or {}).get("filas")) or []
print(f"Filas en home: {len(filas)}")

if not filas:
    log_issue(FUENTE, "página principal sin filas en el json; se intenta respaldo desde links PDF/XLS")
    links = list(dict.fromkeys(home.get("links") or []))
    docs = [l for l in links if re.search(r"\.(pdf|xlsx?)(\?|#|$)", l, re.I)]
    preferidos = [l for l in docs if any(p in l.lower() for p in PALABRAS)]
    candidatos = sorted(preferidos or docs, key=lambda l: -anio(l))[:MAX_RESPALDO]
    print("Respaldo elegido:")
    for u in candidatos:
        print("  ", u)
    if not candidatos:
        log_issue(FUENTE, "no hay PDF/XLS de nómina en los links de la página")
    for i, u in enumerate(candidatos, 1):
        doc = scrape(u, key=f"{FUENTE}_respaldo_{i}", json_schema=NOMINA, prompt=NOMINA_PROMPT, formats=["markdown"])
        items.append(item(u, "nomina", f"{FUENTE}_respaldo_{i}", doc))
        if doc.get("error"):
            log_issue(FUENTE, f"respaldo {u}: {doc['error']}")
        elif len(doc.get("markdown") or "") < 500:
            log_issue(FUENTE, f"respaldo {u}: markdown casi vacío ({len(doc.get('markdown') or '')} chars), posible escaneado")
        n = len(((doc.get("json") or {}).get("filas")) or [])
        print(f"  filas en {u[-60:]}: {n}")
else:
    print("Respaldo no necesario.")

out = save_raw(FUENTE, {
    "fuente": FUENTE,
    "generado_en": datetime.datetime.now().isoformat(timespec="seconds"),
    "items": items,
})
print(f"Escrito: {out} ({len(items)} items)")
