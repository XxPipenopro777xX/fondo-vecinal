import httpx
import pytest
from sqlmodel import Session, SQLModel, create_engine, select

from backend.app.models import Norma
from backend.clients import croma
from backend.clients.croma import CromaClient


def _boom(*a, **k):
    raise AssertionError("red llamada")


def _seed(c, path, body, data):
    import json
    cp = c._cache_path(path, body)
    cp.parent.mkdir(parents=True, exist_ok=True)
    cp.write_text(json.dumps(data), encoding="utf-8")


def test_post_usa_cache(tmp_path, monkeypatch):
    c = CromaClient(api_key="x", cache_dir=tmp_path)
    _seed(c, "/p", {"a": 1}, {"data": {"ok": True}})
    monkeypatch.setattr(httpx, "post", _boom)
    assert c._post("/p", {"a": 1, "b": None}) == {"data": {"ok": True}}


def test_post_guarda_cache(tmp_path, monkeypatch):
    class R:
        status_code = 200
        headers = {}
        def json(self): return {"data": 1}
    monkeypatch.setattr(httpx, "post", lambda *a, **k: R())
    c = CromaClient(api_key="x", cache_dir=tmp_path)
    assert c._post("/p", {"a": 1}) == {"data": 1}
    monkeypatch.setattr(httpx, "post", _boom)
    assert c._post("/p", {"a": 1}) == {"data": 1}


def test_get_norma_cache_y_bd(tmp_path, monkeypatch):
    c = CromaClient(api_key="x", cache_dir=tmp_path)
    nid = "123"
    _seed(c, "/cl/leychile/norm/v1", {"norm_id": "Ley 19418", "offset": 0, "limit": 20},
          {"data": {"found": True, "norm": {"norm_id": nid, "name": "Ley 19418", "title": "JUNTAS",
                    "official_url": "https://u/1"}}})
    _seed(c, "/cl/leychile/articles-search/v1",
          {"query": "artículo 2", "norm_id": nid, "page": 1, "per_page": 10},
          {"data": {"results": [
              {"kind": "Artículo", "name": "20", "text": "otro"},
              {"kind": "Artículo", "name": "2", "text": "Artículo 2. Para los efectos..."}]}})
    monkeypatch.setattr(httpx, "post", _boom)
    eng = create_engine("sqlite://")
    SQLModel.metadata.create_all(eng)
    with Session(eng) as s:
        r = croma.get_norma(s, "19418", "2", client=c)
        assert len(r) == 1 and r[0].texto.startswith("Artículo 2") and r[0].fuente_url == "https://u/1"
        assert len(s.exec(select(Norma)).all()) == 1
        # segunda vez: desde la BD
        assert croma.get_norma(s, "19.418", "2", client=None)[0].texto.startswith("Artículo 2")
