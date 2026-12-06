"""Demo de punta a punta (hito 5) contra la app corriendo.

Requiere backend (:8000) y, por defecto, Vite (:5173) para probar el mismo camino que el navegador (/api).
Uso: python scripts/demo_e2e.py [--base http://localhost:5173/api]
Sale con código 1 si algún paso falla. No llama a Firecrawl ni gasta créditos de Croma
(las respuestas de Croma usadas aquí ya están en data/cache/croma/).
"""
from __future__ import annotations

import argparse
import sys
from datetime import date

import httpx

PASOS_OK: list[str] = []


def paso(n: int, titulo: str, ok: bool, detalle: str) -> None:
    marca = "OK " if ok else "FALLA"
    print(f"\n[{marca}] Paso {n}: {titulo}\n        {detalle}")
    if not ok:
        raise SystemExit(1)
    PASOS_OK.append(titulo)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:5173/api")
    base = ap.parse_args().base.rstrip("/")
    c = httpx.Client(base_url=base, timeout=60)

    cfg = c.get("/config").json()
    hoy = cfg["fecha_simulada"]
    print(f"Fecha simulada de la demo: {hoy} (hoy real: {cfg['fecha_real']})")

    # 1. Perfil
    org = c.get("/organizaciones").json()[0]
    paso(1, "Perfil de la organización", org["ficticia"] and org["comuna"] == "Santiago",
         f"{org['nombre']} · tipo {org['tipo']} · directiva vigente hasta {org['fecha_vigencia_directiva']}")

    # 2. Match
    m = c.post("/match", json={"organizacion_id": org["id"], "fecha_referencia": hoy}).json()
    califican = [r for r in m["resultados"] if r["califica"]]
    paso(2, f"Calificas a {m['califica_n']} fondos", m["califica_n"] > 0 and all(r["fondo"]["fuente_url"] for r in califican),
         "; ".join(f"{r['fondo']['nombre']} (cierra en {r['dias_para_cierre']} días)" for r in califican[:3]) + " …")
    bloqueado = next((r for r in m["resultados"] if not r["califica"]), None)
    if bloqueado:
        print(f"        Ejemplo no califica: {bloqueado['fondo']['nombre']} → {bloqueado['bloqueos'][0]}")

    # 3. Ficha con requisitos citados
    fondeve = next(r for r in califican if "FONDEVE" in r["fondo"]["nombre"].upper())
    fid = fondeve["fondo"]["id"]
    ficha = c.get(f"/fondos/{fid}").json()
    citados = [q for q in ficha["requisitos"] if q["cita_textual"] and q["pagina"]]
    ck = c.get(f"/fondos/{fid}/checklist", params={"organizacion_id": org["id"]}).json()
    ej = citados[0]
    paso(3, "Ficha con requisitos citados", len(citados) >= 5 and bool(ficha["fuente_url"]),
         f"{ficha['nombre']}: {len(citados)} requisitos con cita · checklist {ck['resumen']}\n"
         f"        «{ej['cita_textual'][:110]}…» (bases, pág. {ej['pagina']})")

    # 4. Norma explicada desde Croma
    n = c.get("/normas", params={"ley": "19418"}).json()
    ok4 = bool(n["articulos"]) or bool(n["dictamenes"])
    det = (f"{len(n['articulos'])} artículos" if n["disponible"] else n.get("nota", "")) + "\n        " + \
        "\n        ".join(f"Dictamen {d['numero']} ({d['fecha']}): arts. {', '.join(d.get('articulos_citados') or []) or '—'} · {d['materia'][:90]}…"
                         for d in n["dictamenes"])
    paso(4, f"Normativa Ley 19.418 vía {n['fuente']}", ok4, det)

    # 5. Calendario con la próxima fecha límite
    cal = c.get("/calendario", params={"organizacion_id": org["id"], "fecha_referencia": hoy}).json()
    p = cal["proxima"]
    dias = (date.fromisoformat(p["fecha_fin"] or p["fecha_inicio"]) - date.fromisoformat(hoy)).days if p else None
    paso(5, "Próxima fecha límite", p is not None,
         f"{p['etapa']} · {p['fondo']} · {p['fecha_fin']} (faltan {dias} días) · {len(cal['eventos'])} hitos en calendario" if p else "sin hitos")

    # 6. Mapa de adjudicaciones Santiago y Ñuñoa
    a = c.get("/adjudicaciones", params={"limit": 1}).json()
    comunas = {f["properties"]["comuna"]: f["properties"] for f in a["geojson"]["features"]}
    paso(6, "Mapa de adjudicaciones", {"Santiago", "Ñuñoa"} <= set(comunas),
         " · ".join(f"{k}: {v['adjudicados']} adjudicados, {v['no_adjudicados']} no adjudicados, años {v['anios']}"
                    for k, v in comunas.items()) + "\n        (nivel comuna: las nóminas no publican direcciones)")

    print(f"\nDemo completa: {len(PASOS_OK)}/6 pasos OK.")


if __name__ == "__main__":
    try:
        main()
    except httpx.ConnectError:
        print("No hay conexión: levanta el backend (:8000) y Vite (:5173), o usa --base http://127.0.0.1:8000")
        sys.exit(1)
