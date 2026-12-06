"""Extrae de munistgo.cl: home de fondos + hasta 6 documentos (bases, calendario, nóminas) del año más reciente."""
import sys, pathlib, re, unicodedata, datetime
from urllib.parse import urlparse, parse_qs
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from _fc import scrape, save_raw, log_issue, ROOT
from schemas import *

FUENTE = "munistgo"
HOME = "https://www.munistgo.cl/fondos/"
# Presupuesto Firecrawl compartido (máx. 12 llamadas): 4 documentos como máximo aquí.
MAX_TOTAL = 4
MAX_POR_TIPO = {"bases": 1, "calendario": 1, "nomina": 2}

# Re-ejecución: el log de issues se regenera para no duplicar líneas.
_iss = ROOT / "data" / "issues" / f"{FUENTE}.md"
if _iss.exists():
    _iss.unlink()


def norm(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def desenvuelve(url: str) -> str:
    # Visor pdf.js: el PDF real va en el parámetro ?file=
    p = urlparse(url)
    if "pdfjs" in p.path and "file" in parse_qs(p.query):
        return parse_qs(p.query)["file"][0]
    return url


def anio(url: str) -> int:
    años = [int(a) for a in re.findall(r"(20\d\d)", url)]
    return max(años) if años else 0


def es_pdf(url: str) -> bool:
    return url.lower().split("?")[0].endswith(".pdf")


def clasificar(url: str):
    u = norm(url)
    if "nomina" in u or "beneficiarios" in u or "admisib" in u:
        return "nomina"
    if "calendario" in u or "cronograma" in u:
        return "calendario"
    if "bases" in u or ("fondo" in u and es_pdf(url)):  # PDF de fondo sin la palabra "bases"
        return "bases"
    return None


def elegir(links):
    por_tipo = {}
    for l in dict.fromkeys(desenvuelve(x) for x in (links or [])):
        t = clasificar(l)
        if t:
            por_tipo.setdefault(t, []).append(l)
    elegidos = []
    for t, urls in por_tipo.items():
        urls.sort(key=lambda l: (-anio(l), not es_pdf(l)))
        elegidos += [(t, u) for u in urls[: MAX_POR_TIPO[t]]]
    elegidos.sort(key=lambda tu: (-anio(tu[1]), not es_pdf(tu[1])))
    return elegidos[:MAX_TOTAL]


def slug(url: str) -> str:
    return re.sub(r"\.pdf$", "", url.rstrip("/").split("/")[-1], flags=re.I)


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
home = scrape(HOME, key="munistgo_home", formats=["markdown", "links"])
items.append(item(HOME, "home", "munistgo_home", home))
links = home.get("links") or []
if home.get("error"):
    log_issue(FUENTE, f"home {HOME}: {home['error']}")
print(f"Links en home: {len(links)}")
for l in links:
    print("  ", l)

elegidos = elegir(links)
print(f"\nSeleccionados ({len(elegidos)}):")
for t, u in elegidos:
    print(f"  [{t}] {u}")
if not elegidos:
    log_issue(FUENTE, "no se encontraron links de bases/calendario/nóminas en el home")
if not any(t == "calendario" for t, _ in elegidos):
    log_issue(FUENTE, "no se encontró link de calendario en el home (sin palabra 'calendario'/'cronograma')")

for tipo, url in elegidos:
    key = f"munistgo_{tipo}_{slug(url)}"
    if tipo == "nomina":
        doc = scrape(url, key=key, json_schema=NOMINA, prompt=NOMINA_PROMPT, formats=["markdown"])
    else:
        doc = scrape(url, key=key, json_schema=BASES_FONDO, prompt=BASES_PROMPT, formats=["markdown"])
    items.append(item(url, tipo, key, doc))
    if doc.get("error"):
        log_issue(FUENTE, f"{tipo} {url}: {doc['error']}")
    elif len(doc.get("markdown") or "") < 500:
        log_issue(FUENTE, f"{tipo} {url}: markdown casi vacío ({len(doc.get('markdown') or '')} chars), posible PDF escaneado")

out = save_raw(FUENTE, {
    "fuente": FUENTE,
    "generado_en": datetime.datetime.now().isoformat(timespec="seconds"),
    "items": items,
})
print(f"\nEscrito: {out} ({len(items)} items)")
