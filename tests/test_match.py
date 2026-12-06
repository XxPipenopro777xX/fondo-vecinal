from datetime import date
from types import SimpleNamespace

import pytest

from backend.app.match import evaluar, ordenar, region_de_comuna, region_fondo

HOY = date(2026, 3, 20)


def org(**kw):
    base = dict(
        tipo="junta_vecinos",
        comuna="Santiago",
        fecha_vigencia_directiva=date(2027, 6, 30),
        inscrita_19862=True,
        inscrita_registro_municipal=True,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def fondo(**kw):
    base = dict(
        id=1,
        nombre="Fondo de prueba",
        comuna="Santiago",
        alcance="comunal",
        monto_max=1_000_000,
        fecha_fin=date(2026, 4, 10),
        tipos_org=None,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def req(documento, codigo=None):
    return SimpleNamespace(documento=documento, codigo=codigo)


REQS_COMPLETOS = [
    req("Certificado de vigencia de directiva", "vigencia_directiva"),
    req("Registro 19.862", "registro_19862"),
    req("Registro municipal", "registro_municipal"),
    req("Personalidad jurídica", "personalidad_juridica"),
    req("Carta de compromiso"),  # sin código
]


def test_caso_1_fondo_abierto_califica_con_pendientes():
    r = evaluar(org(), fondo(), REQS_COMPLETOS, HOY)
    assert r.califica is True
    assert r.bloqueos == []
    assert r.dias_para_cierre == 21
    assert "Personalidad jurídica" in r.por_verificar
    assert "Carta de compromiso" in r.por_verificar
    assert len(r.por_verificar) == 2


def test_caso_2_fondo_cerrado_no_califica():
    r = evaluar(org(), fondo(), REQS_COMPLETOS, date(2026, 4, 11))
    assert r.califica is False
    assert any("cerrada" in b for b in r.bloqueos)
    assert r.dias_para_cierre == -1


def test_caso_3_fecha_fin_igual_a_hoy_es_borde_abierto():
    r = evaluar(org(), fondo(fecha_fin=HOY), REQS_COMPLETOS, HOY)
    assert r.califica is True
    assert r.dias_para_cierre == 0


def test_caso_4_comuna_distinta_bloquea():
    r = evaluar(org(), fondo(comuna="Pudahuel"), [], HOY)
    assert r.califica is False
    assert any("Pudahuel" in b for b in r.bloqueos)


@pytest.mark.parametrize("comuna_fondo, comuna_org", [
    ("ÑUÑOA", "Ñuñoa"),
    ("Nunoa", "Ñuñoa"),
    ("ñuñoa", "NUÑOA"),
])
def test_caso_4_comparacion_comuna_tolera_tildes_y_mayusculas(comuna_fondo, comuna_org):
    r = evaluar(org(comuna=comuna_org), fondo(comuna=comuna_fondo), [], HOY)
    assert r.califica is True
    assert r.bloqueos == []


def test_caso_5_fondo_regional_otra_region_bloquea():
    f = fondo(alcance="regional", comuna=None, region="Tarapacá")
    r = evaluar(org(), f, [], HOY)
    assert r.califica is False
    assert any("Tarapacá" in b for b in r.bloqueos)


def test_caso_5_fondo_regional_misma_region_no_bloquea():
    f = fondo(alcance="regional", comuna=None, region="Metropolitana")
    r = evaluar(org(), f, [], HOY)
    assert r.califica is True
    assert r.bloqueos == []
    assert any("Fondo regional de tu región" in m for m in r.motivos)


def test_caso_5_fondo_regional_sin_region_va_a_por_verificar():
    f = fondo(alcance="regional", comuna=None, region=None)
    r = evaluar(org(), f, [], HOY)
    assert r.califica is True
    assert r.bloqueos == []
    assert any("Región del fondo no identificada" in p for p in r.por_verificar)


def test_caso_6_tipo_no_aceptado_bloquea():
    r = evaluar(org(tipo="club_deportivo"), fondo(tipos_org="junta_vecinos"), [], HOY)
    assert r.califica is False
    assert any("tipo de organización" in b for b in r.bloqueos)


@pytest.mark.parametrize("tipos_org", ["", None])
def test_caso_6_tipos_org_vacio_no_bloquea(tipos_org):
    r = evaluar(org(tipo="club_deportivo"), fondo(tipos_org=tipos_org), [], HOY)
    assert r.califica is True
    assert r.bloqueos == []


def test_caso_7_directiva_vence_antes_del_cierre_bloquea():
    o = org(fecha_vigencia_directiva=date(2026, 4, 1))
    r = evaluar(o, fondo(), [req("Directiva", "vigencia_directiva")], HOY)
    assert r.califica is False
    assert any("vence el 2026-04-01" in b for b in r.bloqueos)


def test_caso_7_directiva_vence_justo_en_cierre_no_bloquea():
    o = org(fecha_vigencia_directiva=date(2026, 4, 10))
    r = evaluar(o, fondo(), [req("Directiva", "vigencia_directiva")], HOY)
    assert r.califica is True
    assert r.bloqueos == []


def test_caso_7_directiva_sin_fecha_bloquea():
    o = org(fecha_vigencia_directiva=None)
    r = evaluar(o, fondo(), [req("Directiva", "vigencia_directiva")], HOY)
    assert r.califica is False
    assert any("no tiene fecha de vigencia" in b for b in r.bloqueos)


def test_caso_8_registro_19862_no_inscrita_bloquea():
    o = org(inscrita_19862=False)
    r = evaluar(o, fondo(), [req("Registro 19.862", "registro_19862")], HOY)
    assert r.califica is False
    assert any("19.862" in b for b in r.bloqueos)


def test_caso_9_fecha_fin_none_no_bloquea_por_plazo():
    f = fondo(fecha_fin=None)
    r = evaluar(org(), f, [], HOY)
    assert r.califica is True
    assert r.dias_para_cierre is None
    assert any("Fecha de cierre no publicada" in p for p in r.por_verificar)


def _res(fondo_id, califica, dias, nombre=None):
    from backend.app.match import ResultadoMatch

    return ResultadoMatch(
        fondo_id=fondo_id,
        nombre=nombre or f"F{fondo_id}",
        califica=califica,
        dias_para_cierre=dias,
    )


def test_caso_10_ordenar_califican_primero_luego_dias_luego_monto():
    a = _res(1, True, 30)
    b = _res(2, True, 5)
    c = _res(3, True, 5)   # empate de dias con b, mayor monto
    d = _res(4, False, 2)  # no califica, abierto
    e = _res(5, False, -3)  # no califica, cerrado
    montos = {1: 100, 2: 100, 3: 900, 4: 1000, 5: 1000}
    lista = [e, a, d, b, c]
    out = ordenar(lista, montos)
    assert [x.fondo_id for x in out] == [3, 2, 1, 4, 5]


def test_caso_10_cerrados_al_final_de_su_grupo_calificando():
    cerrado = _res(1, True, -1)  # sintético: calificando con dias negativos
    abierto = _res(2, True, 10)
    out = ordenar([cerrado, abierto], {})
    assert [x.fondo_id for x in out] == [2, 1]


def test_caso_11_region_fondo_desde_institucion():
    assert region_fondo("Gobierno Regional de Tarapacá", None) == "Tarapacá"


def test_caso_11_region_fondo_por_comuna_tiene_prioridad():
    assert region_fondo("X", "Santiago") == "Metropolitana"


def test_caso_11_region_de_comuna_tolera_tildes_y_mayusculas():
    assert region_de_comuna("ñuñoa") == "Metropolitana"


def test_caso_11_region_de_comuna_desconocida_es_none():
    assert region_de_comuna("Arica") is None


def test_estado_postulacion():
    from backend.app.match import estado_postulacion as ep
    hoy = date(2026, 3, 20)
    assert ep(date(2026, 3, 16), date(2026, 4, 10), hoy) == "abierta"
    assert ep(date(2026, 3, 16), date(2026, 3, 20), hoy) == "abierta"  # borde: cierra hoy
    assert ep(date(2026, 3, 21), date(2026, 4, 10), hoy) == "proxima"
    assert ep(date(2026, 1, 1), date(2026, 3, 19), hoy) == "cerrada"
    assert ep(None, None, hoy) == "sin_fecha"
    assert ep(None, date(2026, 4, 1), hoy) == "abierta"
