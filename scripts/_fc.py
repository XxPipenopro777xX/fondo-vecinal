"""Cliente Firecrawl compartido con caché en disco (data/cache/firecrawl/).

Regla: nunca se repite una llamada. Si existe el archivo de caché, se devuelve sin tocar la API.
Uso:
    from _fc import scrape
    doc = scrape("https://...", key="munistgo_home", formats=["markdown", "links"])
    doc = scrape(url, key="lapintana_bases", json_schema=SCHEMA, prompt="...")
    doc["markdown"], doc["json"], doc["links"], doc["metadata"]
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "cache" / "firecrawl"
load_dotenv(ROOT / ".env")


def _safe(key: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_.-]+", "_", key)[:120]


def cache_path(key: str) -> Path:
    return CACHE / f"{_safe(key)}.json"


def scrape(
    url: str,
    key: str,
    formats: list[Any] | None = None,
    json_schema: dict | None = None,
    prompt: str | None = None,
    **kwargs: Any,
) -> dict:
    """Devuelve un dict con markdown/json/links/metadata (lo que se haya pedido).

    Si se pasa json_schema, se agrega el formato JSON con ese esquema (y prompt opcional).
    En error devuelve {"error": "...", "url": url} y TAMBIÉN lo guarda en caché para no reintentar
    (borra el archivo de caché a mano si quieres reintentar).
    """
    p = cache_path(key)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))

    from firecrawl import Firecrawl

    fmts: list[Any] = list(formats or ["markdown"])
    if json_schema is not None:
        f: dict[str, Any] = {"type": "json", "schema": json_schema}
        if prompt:
            f["prompt"] = prompt
        fmts.append(f)

    client = Firecrawl(api_key=os.environ["FIRECRAWL_API_KEY"])
    try:
        doc = client.scrape(url, formats=fmts, **kwargs)
        data = doc.model_dump(mode="json", exclude_none=True) if hasattr(doc, "model_dump") else dict(doc)
        data["url"] = url
    except Exception as e:  # noqa: BLE001
        data = {"error": f"{type(e).__name__}: {e}", "url": url}

    CACHE.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return data


def save_raw(fuente: str, payload: dict) -> Path:
    out = ROOT / "data" / "raw" / f"{fuente}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def log_issue(fuente: str, texto: str) -> None:
    p = ROOT / "data" / "issues" / f"{fuente}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as fh:
        fh.write(f"- {texto}\n")
