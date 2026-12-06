"""Extrae el texto de cada PDF de data/pdf/ página por página a data/pdf_text/<nombre>.json.

Formato: {"archivo", "fuente_url", "paginas": [{"pagina": 1, "texto": "..."}], "escaneado": bool}
Un PDF con < 100 caracteres de texto por página en promedio se marca escaneado (sin OCR en la demo).
Sin red: no gasta créditos. Es la base para verificar `cita_textual` y `pagina`.
"""
from __future__ import annotations

import json
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
PDF_DIR = ROOT / "data" / "pdf"
OUT_DIR = ROOT / "data" / "pdf_text"

FUENTES = {
    "munistgo_bases_2026.pdf": "https://documentos.munistgo.cl/wp-content/uploads/2026/03/Fondos-Concursables-2026-mod23.pdf",
    "munistgo_nomina_beneficiarios_2026.pdf": "https://documentos.munistgo.cl/wp-content/uploads/2026/07/NOMINA-BENEFICIARIOS-FONDOS-CONCURSABLES-2026.pdf",
    "lapintana_bases_pmv_2026.pdf": "https://pmv.dideco.cl/Bases-Fondo-PMV-2026-Con-Todas-Las-Organizaciones.pdf",
    "nunoa_adjudicados.pdf": "https://www.nunoa.cl/app/uploads/2025/11/FONDOS-CONCURSABLES-ADJUDICADOS.pdf",
    "nunoa_no_adjudicados.pdf": "https://www.nunoa.cl/app/uploads/2025/10/FONDOS-CONCURSABLES-NO-ADJUDICADOS.pdf",
    # Bases 2026 de Ñuñoa (convocatoria: nunoa.cl/nunoa-abre-la-convocatoria-a-los-fondos-concursables-2026/)
    "nunoa_bases_fondeve_2026.pdf": "https://www.nunoa.cl/app/uploads/2026/05/BASES-FONDEVE-2026-OK.pdf",
    "nunoa_bases_corazon_barrio_2026.pdf": "https://www.nunoa.cl/app/uploads/2026/05/BASES-CORAZON-DE-BARRIO-2026-0K.pdf",
    "nunoa_bases_mas_segura_2026.pdf": "https://www.nunoa.cl/app/uploads/2026/05/BASES-NUNOA-MAS-SEGURA-2026-OK.pdf",
}


def descargar_faltantes() -> None:
    """Descarga (sin Firecrawl) los PDFs de FUENTES que no estén en data/pdf/."""
    import httpx

    PDF_DIR.mkdir(parents=True, exist_ok=True)
    for nombre, url in FUENTES.items():
        destino = PDF_DIR / nombre
        if destino.exists():
            continue
        print(f"Descargando {nombre} …")
        with httpx.stream("GET", url, follow_redirects=True, timeout=300) as r:
            r.raise_for_status()
            with destino.open("wb") as fh:
                for chunk in r.iter_bytes():
                    fh.write(chunk)


def main() -> None:
    descargar_faltantes()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for pdf in sorted(PDF_DIR.glob("*.pdf")):
        reader = PdfReader(str(pdf))
        paginas = []
        for i, page in enumerate(reader.pages, start=1):
            try:
                txt = page.extract_text() or ""
            except Exception as e:  # noqa: BLE001
                txt = ""
                print(f"  {pdf.name} p{i}: {e}")
            paginas.append({"pagina": i, "texto": txt})
        total = sum(len(p["texto"]) for p in paginas)
        escaneado = total / max(len(paginas), 1) < 100
        out = {"archivo": pdf.name, "fuente_url": FUENTES.get(pdf.name), "paginas": paginas, "escaneado": escaneado}
        (OUT_DIR / f"{pdf.stem}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{pdf.name}: {len(paginas)} págs, {total} chars, escaneado={escaneado}")


if __name__ == "__main__":
    main()
