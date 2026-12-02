"""Serve the local pilot and save submissions under pseudonymous IDs."""

import hmac
import os
from contextlib import closing
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field

from .serve import Scores, family_artifact, predict
from .submissions import EMAIL_FORMAT, UNKNOWN_FAMILY, connect, save_submission, write_csv

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("VOCAPREDICT_PILOT_DIR", ROOT / "artifacts" / "piloto"))
BUILD = ROOT.parent / "frontend" / "build-pilot"
FAMILIES = list(family_artifact["families"])

app = FastAPI(title="VocaPredict · piloto local", docs_url=None, redoc_url=None, openapi_url=None)


class Submission(Scores):
    participant_email: str = Field(max_length=254)
    prior_family: str


@app.get("/pilot/families")
def pilot_families():
    return FAMILIES


@app.post("/pilot/submit")
def submit(data: Submission):
    email = data.participant_email.strip().lower()
    if not EMAIL_FORMAT.fullmatch(email):
        raise HTTPException(status_code=422, detail="Escribe un correo electrónico válido.")
    if data.prior_family not in [*FAMILIES, UNKNOWN_FAMILY]:
        raise HTTPException(status_code=422, detail="Elige una familia o indica que aún no lo sabes.")
    if data.answers is None:
        raise HTTPException(status_code=422, detail="Completa las 48 actividades antes de guardar.")

    resultado = predict(data)
    with closing(connect(DATA)) as db, db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS pilot_identity_key (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                secret BLOB NOT NULL
            )
        """)
        db.execute("""
            INSERT INTO pilot_identity_key VALUES (1, randomblob(32))
            ON CONFLICT(id) DO NOTHING
        """)
        secret, = db.execute("SELECT secret FROM pilot_identity_key WHERE id = 1").fetchone()
        participant_id = hmac.digest(secret, email.encode("utf-8"), "sha256").hex()
        saved = save_submission(db, participant_id, os.getenv("VOCAPREDICT_PILOT_VERSION", "local"),
                                data.prior_family, data.answers, resultado)
        if saved is None:
            raise HTTPException(status_code=409, detail="Ese correo ya se usó para otra prueba.")
    return saved


def export_csv():
    salida = DATA / "respuestas.csv"
    with closing(connect(DATA)) as db, salida.open("w", encoding="utf-8", newline="") as archivo:
        write_csv(db, archivo)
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
