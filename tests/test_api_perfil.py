"""API: perfil editable y calendario con la fecha real."""
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

from backend.app import main
from backend.app.db import get_session
from backend.app.models import Fondo, Hito, Organizacion
from datetime import date, datetime, timezone


def _client():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(eng)
    with Session(eng) as s:
        s.add(Organizacion(nombre="Demo", tipo="junta_vecinos", comuna="Santiago", ficticia=True))
        f = Fondo(slug="f", nombre="FONDEVE", institucion="Muni", comuna="Santiago", region="Metropolitana",
                  alcance="comunal", fecha_inicio=date(2026, 3, 16), fecha_fin=date(2026, 4, 10),
                  tipos_org="junta_vecinos", fuente_url="https://x", extraido_en=datetime(2026, 1, 1, tzinfo=timezone.utc))
        s.add(f); s.commit(); s.refresh(f)
        s.add(Hito(fondo_id=f.id, etapa="postulacion", fecha_inicio=date(2026, 3, 16), fecha_fin=date(2026, 4, 10)))
        s.add(Hito(fondo_id=f.id, etapa="rendicion", fecha_fin=date(2026, 12, 15)))
        s.commit()

    def override():
        with Session(eng) as s:
            yield s

    main.app.dependency_overrides[get_session] = override
    return TestClient(main.app)


PERFIL = {"tipo": "junta_vecinos", "comuna": "Santiago", "fecha_vigencia_directiva": "2027-01-01",
          "inscrita_19862": True, "inscrita_registro_municipal": True}


def test_crear_y_editar_perfil():
    c = _client()
    r = c.post("/organizaciones", json=PERFIL)
    assert r.status_code == 201 and r.json()["ficticia"] is False and r.json()["nombre"] == "Mi organización"
    oid = r.json()["id"]
    r = c.put(f"/organizaciones/{oid}", json={**PERFIL, "comuna": "Ñuñoa"})
    assert r.status_code == 200 and r.json()["comuna"] == "Ñuñoa"
    m = c.post("/match", json={"organizacion_id": oid, "fecha_referencia": "2026-03-20"}).json()
    assert m["califica_n"] == 0  # FONDEVE es solo para Santiago


def test_validaciones_y_demo_protegida():
    c = _client()
    assert c.post("/organizaciones", json={**PERFIL, "tipo": "empresa"}).status_code == 422
    assert c.post("/organizaciones", json={**PERFIL, "comuna": ""}).status_code == 422
    assert c.put("/organizaciones/1", json=PERFIL).status_code == 403
    assert c.put("/organizaciones/999", json=PERFIL).status_code == 404


def test_calendario_fecha_real_muestra_rendicion_pendiente():
    c = _client()
    oid = c.post("/organizaciones", json=PERFIL).json()["id"]
    cal = c.get("/calendario", params={"organizacion_id": oid, "fecha_referencia": "2026-12-05"}).json()
    assert cal["proxima"]["etapa"] == "rendicion" and cal["proxima"]["fecha_fin"] == "2026-12-15"
    cal = c.get("/calendario", params={"organizacion_id": oid, "fecha_referencia": "2026-12-20"}).json()
    assert cal["proxima"] is None and cal["eventos"] == []


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _limpiar_overrides():
    yield
    main.app.dependency_overrides.clear()


def test_match_perfil_ad_hoc_no_modifica_bd():
    c = _client()
    m = c.post("/match", json={"organizacion_id": 1, "fecha_referencia": "2026-03-20", "comuna": "Ñuñoa"})
    assert m.status_code == 200 and m.json()["califica_n"] == 0
    orgs = c.get("/organizaciones").json()
    assert orgs[0]["comuna"] == "Santiago"


def test_solo_comunas_habilitadas():
    c = _client()
    assert c.get("/config").json()["comunas"] == ["Santiago", "Ñuñoa", "La Pintana", "Pudahuel"]
    assert c.post("/organizaciones", json={**PERFIL, "comuna": "Providencia"}).status_code == 422
    r = c.post("/organizaciones", json={**PERFIL, "comuna": "nunoa"})
    assert r.status_code == 201 and r.json()["comuna"] == "Ñuñoa"  # se normaliza al nombre oficial
    assert c.post("/match", json={"organizacion_id": 1, "comuna": "Maipú"}).status_code == 422
