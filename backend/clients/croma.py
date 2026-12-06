"""Cliente Croma API (normativa chilena) con cache en disco y en tabla Norma.

Forma real observada (todas: {"data": {...}}):
- norm/v1: {found, norm_id, norm: {...}}; found=False -> norm=None.
  NOTA: "Ley 19418" y id 26940 devuelven found=False (la ley 19.418 no esta
  indexada; solo aparece citada en otras normas, p.ej. como DFL 58/1997).
- norms-search: {total, results: [{norm_id, name, type, number, title, summary,
  official_url, article_count, repealed, ...}]}
- articles-search: {total, results: [{norm_id, norm_name, part_id, kind
  ("Articulo"), name (n.o de articulo, ej "91"), heading, text, transitory}]}
- dictamenes-search: {total, results: [{id ("017723N16"), number, year,
  issued_date, subject, legal_sources, official_url}]}
Las partes de norm/v1 se leen de data.parts (o claves equivalentes) con los
mismos campos kind/name/text.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
BASE_URL = "https://api.croma.run"


class CromaError(Exception):
    def __init__(self, code: str, message: str, status: int | None = None):
        super().__init__(f"[{status}] {code}: {message}")
        self.code, self.message, self.status = code, message, status


class CromaClient:
    def __init__(self, api_key: str | None = None, cache_dir: Path = ROOT / "data" / "cache" / "croma"):
        if api_key is None:
            from dotenv import load_dotenv
            load_dotenv(ROOT / ".env")
            api_key = os.getenv("CROMA_API_KEY")
        self.api_key = api_key
        self.cache_dir = Path(cache_dir)

    def _cache_path(self, path: str, body: dict) -> Path:
        h = hashlib.sha256((path + json.dumps(body, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()
        return self.cache_dir / f"{h}.json"

    def _post(self, path: str, body: dict) -> dict:
        body = {k: v for k, v in body.items() if v is not None}
        cp = self._cache_path(path, body)
        if cp.exists():
            return json.loads(cp.read_text(encoding="utf-8"))
        if not self.api_key:
            raise CromaError("missing_api_key", "CROMA_API_KEY no definida")
        headers = {"Authorization": f"Bearer {self.api_key}", "Prefer": "wait=30"}
        resp = None
        for _ in range(3):
            resp = httpx.post(BASE_URL + path, json=body, headers=headers, timeout=60)
            if resp.status_code != 429:
                break
            time.sleep(min(float(resp.headers.get("Retry-After", 2)), 30))
        if resp.status_code == 202:
            url = resp.json().get("status_url")
            for _ in range(5):
                time.sleep(2)
                resp = httpx.get(url if url.startswith("http") else BASE_URL + url, headers=headers, timeout=60)
                if resp.status_code != 202:
                    break
        if resp.status_code != 200:
            try:
                err = resp.json().get("error", {})
            except Exception:
                err = {}
            raise CromaError(err.get("code", "http_error"), err.get("message", resp.text[:200]), resp.status_code)
        data = resp.json()
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        cp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return data

    def norms_search(self, **kw) -> dict:
        return self._post("/cl/leychile/norms-search/v1", kw)

    def norm(self, norm_id: str, offset: int = 0, limit: int = 50) -> dict:
        return self._post("/cl/leychile/norm/v1", {"norm_id": norm_id, "offset": offset, "limit": limit})

    def articles_search(self, query: str, norm_id: str | None = None, page: int = 1, per_page: int = 10) -> dict:
        return self._post("/cl/leychile/articles-search/v1",
                          {"query": query, "norm_id": norm_id, "page": page, "per_page": per_page})

    def dictamenes_search(self, **kw) -> dict:
        return self._post("/cl/contraloria-cl/dictamenes-search/v1", kw)

    def dictamen(self, dictamen_id: str, offset: int = 0, limit: int = 20000) -> dict:
        return self._post("/cl/contraloria-cl/dictamen/v1",
                          {"dictamen_id": dictamen_id, "offset": offset, "limit": limit})


# ---------------------------------------------------------------- helpers
def _art_key(v) -> str:
    return str(v or "").lower().replace("º", "").replace("°", "").replace(".", "").replace("artículo", "").strip()


def _norm_parts(data: dict) -> list[dict]:
    n = data.get("norm") or {}
    for src in (data, n):
        for k in ("parts", "text", "items", "results"):
            if isinstance(src.get(k), list):
                return src[k]
    return []


def get_norma(session, ley: str, articulo: str | None = None, client: CromaClient | None = None):
    """Devuelve filas Norma (BD primero; si no, Croma y se guardan)."""
    from sqlmodel import select
    from backend.app.models import Norma

    ley = str(ley).replace(".", "").strip()
    q = select(Norma).where(Norma.ley == ley)
    if articulo:
        q = q.where(Norma.articulo == str(articulo))
    rows = list(session.exec(q).all())
    if rows:
        return rows

    client = client or CromaClient()
    data = client.norm(f"Ley {ley}", limit=20).get("data") or {}
    if not data.get("found", True) or not data.get("norm"):
        return []
    n = data["norm"]
    url = n.get("official_url")
    now = datetime.now(timezone.utc)
    new: list[Norma] = []
    if articulo:
        res = client.articles_search(f"artículo {articulo}", norm_id=str(n.get("norm_id")))
        parts = (res.get("data") or {}).get("results", [])
        want = _art_key(articulo)
        hit = [p for p in parts if _art_key(p.get("name")) == want and p.get("text")]
        hit = hit or [p for p in parts if p.get("text") and _art_key(p.get("heading")) == want]
        for p in hit[:1]:
            new.append(Norma(ley=ley, articulo=str(articulo), texto=p["text"].strip(),
                             fuente_url=url, consultado_en=now))
    else:
        head = " — ".join(x for x in (n.get("name"), n.get("title")) if x)
        if n.get("summary"):
            head += "\n" + n["summary"]
        new.append(Norma(ley=ley, articulo=None, texto=head, fuente_url=url, consultado_en=now))
        count = 0
        for p in _norm_parts(data):
            if count >= 10:
                break
            if not str(p.get("kind", "")).lower().startswith("art") or not p.get("text"):
                continue
            new.append(Norma(ley=ley, articulo=_art_key(p.get("name")) or None,
                             texto=p["text"].strip(), fuente_url=url, consultado_en=now))
            count += 1
    for r in new:
        session.add(r)
    session.commit()
    for r in new:
        session.refresh(r)
    return new


def buscar_dictamenes(query: str, per_page: int = 5, client: CromaClient | None = None) -> list[dict]:
    """Lista compacta {id, numero, fecha, materia, url} de dictámenes de Contraloría."""
    client = client or CromaClient()
    res = (client.dictamenes_search(query=query, per_page=per_page).get("data") or {}).get("results", [])
    return [{"id": r.get("id"), "numero": r.get("number"), "fecha": r.get("issued_date"),
             "materia": r.get("subject"), "url": r.get("official_url")} for r in res]
