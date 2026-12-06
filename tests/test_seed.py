import json
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "clean_sample.json"
VALIDATE = ROOT / "scripts" / "validate.py"
SEED = ROOT / "scripts" / "seed.py"
SEED_ORG = ROOT / "scripts" / "seed_demo_org.py"


def _run(script, *args):
    return subprocess.run(
        [sys.executable, str(script), *map(str, args)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def _counts(db):
    con = sqlite3.connect(db)
    try:
        return {
            t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("fondo", "requisito", "hito", "adjudicacion", "organizacion")
        }
    finally:
        con.close()


def test_validate_fixture_ok(tmp_path):
    report = tmp_path / "report.md"
    r = _run(VALIDATE, FIXTURE, "--report", report)
    assert r.returncode == 0, r.stdout + r.stderr
    text = report.read_text(encoding="utf-8")
    assert "clean_sample.json" in text
    assert "prueba-fondo-b" in text  # confianza 0.4 < 0.5


def test_validate_invalid_file_exit_1(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"fuente": "x", "fondos": [{"slug": "s"}]}), encoding="utf-8")
    r = _run(VALIDATE, bad, "--report", tmp_path / "r.md")
    assert r.returncode == 1
    assert "INVALIDO" in r.stdout


def test_seed_counts(tmp_path):
    db = tmp_path / "t.db"
    r = _run(SEED, FIXTURE, "--db", db)
    assert r.returncode == 0, r.stdout + r.stderr
    c = _counts(db)
    assert c["fondo"] == 2
    assert c["requisito"] == 3
    assert c["hito"] == 2
    assert c["adjudicacion"] == 2
    con = sqlite3.connect(db)
    # tipos_org como CSV y adjudicación enlazada por slug
    assert con.execute("SELECT tipos_org FROM fondo WHERE slug='prueba-fondo-a'").fetchone()[0] == \
        "junta_vecinos,club_deportivo"
    assert con.execute(
        "SELECT COUNT(*) FROM adjudicacion a JOIN fondo f ON a.fondo_id=f.id WHERE f.slug='prueba-fondo-a'"
    ).fetchone()[0] == 1
    assert con.execute("SELECT COUNT(*) FROM adjudicacion WHERE fondo_id IS NULL").fetchone()[0] == 1
    con.close()


def test_seed_twice_no_duplica(tmp_path):
    db = tmp_path / "t.db"
    assert _run(SEED, FIXTURE, "--db", db).returncode == 0
    first = _counts(db)
    assert _run(SEED, FIXTURE, "--db", db).returncode == 0
    assert _counts(db) == first


def test_seed_omite_fondo_sin_fuente(tmp_path):
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["fondos"][1]["fuente_url"] = "   "
    src = tmp_path / "sin_fuente.json"
    src.write_text(json.dumps(data), encoding="utf-8")
    db = tmp_path / "t.db"
    assert _run(SEED, src, "--db", db).returncode == 0
    c = _counts(db)
    assert c["fondo"] == 1
    assert c["requisito"] == 2
    assert c["hito"] == 1


def test_seed_demo_org_idempotente(tmp_path):
    db = tmp_path / "t.db"
    assert _run(SEED_ORG, "--db", db).returncode == 0
    assert _run(SEED_ORG, "--db", db).returncode == 0
    assert _counts(db)["organizacion"] == 1
    con = sqlite3.connect(db)
    row = con.execute("SELECT tipo, comuna, ficticia FROM organizacion").fetchone()
    con.close()
    assert row == ("junta_vecinos", "Santiago", 1)


def test_seed_no_toca_organizacion(tmp_path):
    db = tmp_path / "t.db"
    assert _run(SEED_ORG, "--db", db).returncode == 0
    assert _run(SEED, FIXTURE, "--db", db).returncode == 0
    assert _counts(db)["organizacion"] == 1
