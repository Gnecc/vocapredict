"""Serve the local pilot and save submissions under pseudonymous IDs."""

import csv
import hmac
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field

from .serve import Scores, family_artifact, predict

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("VOCAPREDICT_PILOT_DIR", ROOT / "artifacts" / "piloto"))
BUILD = ROOT.parent / "frontend" / "build-pilot"
FAMILIES = list(family_artifact["families"])

app = FastAPI(title="VocaPredict · piloto local", docs_url=None, redoc_url=None, openapi_url=None)


class Submission(Scores):
    participant_email: str = Field(max_length=254)
    prior_family: str


def connect():
    DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(DATA / "respuestas.sqlite3")
    db.execute("""
        CREATE TABLE IF NOT EXISTS submissions (
            participant_code TEXT PRIMARY KEY,
            submitted_at TEXT NOT NULL,
            version TEXT NOT NULL,
            prior_family TEXT NOT NULL,
            answers TEXT NOT NULL,
            result TEXT NOT NULL
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS pilot_identity_key (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            secret BLOB NOT NULL
        )
    """)
    return db


@app.get("/pilot/families")
def pilot_families():
    return FAMILIES


@app.post("/pilot/submit")
def submit(data: Submission):
    email = data.participant_email.strip().lower()
    if not re.fullmatch(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+", email):
        raise HTTPException(status_code=422, detail="Escribe un correo electrónico válido.")
    if data.prior_family not in [*FAMILIES, "Aún no lo sé"]:
        raise HTTPException(status_code=422, detail="Elige una familia o indica que aún no lo sabes.")
    if data.answers is None:
        raise HTTPException(status_code=422, detail="Completa las 48 actividades antes de guardar.")

    resultado = predict(data)
    respuestas = json.dumps(data.answers)
    with closing(connect()) as db, db:
        db.execute("""
            INSERT INTO pilot_identity_key VALUES (1, randomblob(32))
            ON CONFLICT(id) DO NOTHING
        """)
        secret, = db.execute("SELECT secret FROM pilot_identity_key WHERE id = 1").fetchone()
        participant_id = hmac.digest(secret, email.encode("utf-8"), "sha256").hex()
        db.execute(
            "INSERT INTO submissions VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(participant_code) DO NOTHING",
            (participant_id, datetime.now(timezone.utc).isoformat(),
             os.environ.get("VOCAPREDICT_PILOT_VERSION", "local"), data.prior_family,
             respuestas, json.dumps(resultado, ensure_ascii=False)),
        )
        previo = db.execute(
            "SELECT prior_family, answers, result FROM submissions WHERE participant_code = ?",
            (participant_id,),
        ).fetchone()
        if previo[:2] != (data.prior_family, respuestas):
            raise HTTPException(status_code=409, detail="Ese correo ya se usó para otra prueba.")
    return json.loads(previo[2])


def export_csv():
    salida = DATA / "respuestas.csv"
    with closing(connect()) as db, salida.open("w", encoding="utf-8", newline="") as archivo:
        writer = csv.writer(archivo)
        writer.writerow(["codigo", "fecha_utc", "version", "familia_previa",
                         *(f"{area}{i}" for area in "RIASEC" for i in range(1, 9)),
                         "familia_sugerida_1", "familia_sugerida_2", "familia_sugerida_3",
                         "familia_sugerida_4", "coincidencia_top4"])
        for codigo, fecha, version, previa, respuestas, resultado in db.execute(
            "SELECT * FROM submissions ORDER BY submitted_at, participant_code"
        ):
            familias = json.loads(resultado)["family_recommendations"]
            coincide = int(previa in familias) if previa != "Aún no lo sé" else ""
            writer.writerow([codigo, fecha, version, previa, *json.loads(respuestas), *familias, coincide])
    return salida


if __name__ == "__main__":
    print(export_csv())
else:
    portal_url = os.environ.get("VOCAPREDICT_PILOT_PORTAL_URL")
    if portal_url:
        def show_portal():
            return RedirectResponse(portal_url, status_code=302,
                                    headers={"Cache-Control": "no-store"})

        # A redirect tells the device that its connectivity check reached a portal.
        for probe in ("/hotspot-detect.html", "/library/test/success.html",
                      "/generate_204", "/gen_204", "/connecttest.txt", "/ncsi.txt"):
            app.add_api_route(probe, show_portal, methods=["GET", "HEAD"],
                              include_in_schema=False)

    for url in ("/", "/home", "/questions", "/results", "/prediction"):
        app.add_api_route(url, lambda: FileResponse(BUILD / "index.html"), methods=["GET"],
                          include_in_schema=False)
    app.mount("/", StaticFiles(directory=BUILD), name="frontend")
