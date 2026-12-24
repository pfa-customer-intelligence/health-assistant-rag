"""Page web servie par FastAPI : fichiers, politique de sécurité et routes préservées (T20)."""

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app

WEB = Path(__file__).resolve().parents[1] / "frontend" / "web"
TEXTES = sorted(p for p in WEB.rglob("*") if p.suffix in {".html", ".css", ".js", ".svg"})


@pytest.fixture
def client():
    with TestClient(app) as ouvert:
        yield ouvert


def test_page_et_fichiers_servis(client):
    page = client.get("/")
    assert page.status_code == 200 and page.headers["content-type"].startswith("text/html")
    for chemin in re.findall(r'(?:src|href)="(/static/[^"]+)"', page.text):
        assert client.get(chemin).status_code == 200, chemin
    for fichier in WEB.rglob("*"):
        if fichier.is_file():
            assert client.get(f"/static/{fichier.relative_to(WEB).as_posix()}").status_code == 200
    assert "javascript" in client.get("/static/app.js").headers["content-type"]


def test_politique_de_securite_de_la_page(client):
    entetes = client.get("/").headers
    regles = dict(regle.strip().split(" ", 1) for regle in entetes["content-security-policy"].split(";"))
    assert regles["default-src"] == "'self'"
    assert {source for valeur in regles.values() for source in valeur.split()} <= {"'self'", "'none'", "blob:"}
    assert entetes["x-content-type-options"] == "nosniff"
    # Une politique sans 'unsafe-inline' interdit les scripts, styles et gestionnaires écrits dans la page.
    assert not re.search(r"<style|\sstyle=|\son\w+=|<script(?![^>]*\ssrc=)", (WEB / "index.html").read_text(encoding="utf-8"))


def test_routes_api_alias_et_docs_toujours_accessibles(client):
    assert client.get("/api/v1/health").json() == {"status": "ok"}
    assert client.get("/docs").status_code == client.get("/openapi.json").status_code == 200
    assert "/" not in client.get("/openapi.json").json()["paths"]
    for methode, chemin in (
        ("GET", "/api/v1/documents"), ("GET", "/api/v1/history"), ("POST", "/api/v1/questions"),
        ("GET", "/api/documents"), ("POST", "/api/documents"), ("POST", "/api/questions"), ("GET", "/api/history"),
        ("POST", "/api/search"), ("POST", "/api/summarize"), ("POST", "/api/classify"),
    ):
        reponse = client.request(methode, chemin)
        assert reponse.status_code == 401, chemin
        assert reponse.json()["detail"]["code"] == "not_authenticated"
    assert client.get("/static/absent.js").status_code == client.get("/static/../../.env").status_code == 404


def test_aucune_adresse_externe():
    assert TEXTES
    for fichier in TEXTES:
        texte = fichier.read_text(encoding="utf-8").replace("http://www.w3.org/2000/svg", "")
        assert not re.search(r"""(?:https?:|["'(=]\s*)//[a-z0-9-]""", texte, re.I), fichier.name


def test_aucune_insertion_de_html():
    for fichier in WEB.glob("*.js"):
        code = "\n".join(ligne for ligne in fichier.read_text(encoding="utf-8").splitlines() if not ligne.startswith("//"))
        assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(|localStorage|sessionStorage", code), fichier.name
