"""Persist questionnaire submissions and export them from the coordinator's terminal."""

import argparse
import csv
import json
import re
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


UNKNOWN_FAMILY = "Aún no lo sé"
EMAIL_FORMAT = re.compile(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+", re.ASCII | re.IGNORECASE)


def connect(directory):
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(directory / "respuestas.sqlite3", timeout=10)
    db.execute("PRAGMA foreign_keys = ON")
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
        CREATE TABLE IF NOT EXISTS followup_contacts (
            participant_code TEXT NOT NULL PRIMARY KEY
                REFERENCES submissions(participant_code),
            email TEXT NOT NULL
        )
    """)
    return db


def save_submission(db, participant_id, version, prior_family, answers, prediction):
    encoded_answers = json.dumps(answers)
    db.execute(
        """INSERT INTO submissions VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT(participant_code) DO NOTHING""",
        (participant_id, datetime.now(timezone.utc).isoformat(), version, prior_family,
         encoded_answers, json.dumps(prediction, ensure_ascii=False)),
    )
    previous_family, previous_answers, previous_result = db.execute(
        "SELECT prior_family, answers, result FROM submissions WHERE participant_code = ?",
        (participant_id,),
    ).fetchone()
    if (previous_family, previous_answers) == (prior_family, encoded_answers):
        return json.loads(previous_result)
    return None


def save_contact(db, participant_id, email):
    db.execute(
        """INSERT INTO followup_contacts VALUES (?, ?)
           ON CONFLICT(participant_code) DO NOTHING""",
        (participant_id, email),
    )
    previous, = db.execute(
        "SELECT email FROM followup_contacts WHERE participant_code = ?", (participant_id,)
    ).fetchone()
    return previous.casefold() == email.casefold()


def write_csv(db, output):
    writer = csv.writer(output)
    writer.writerow(["codigo", "fecha_utc", "version", "familia_previa",
                     *(f"{area}{i}" for area in "RIASEC" for i in range(1, 9)),
                     "familia_sugerida_1", "familia_sugerida_2", "familia_sugerida_3",
                     "familia_sugerida_4", "coincidencia_top4"])
    for code, date, version, prior, answers, result in db.execute(
        "SELECT * FROM submissions ORDER BY submitted_at, participant_code"
    ):
        families = json.loads(result)["family_recommendations"]
        match = int(prior in families) if prior != UNKNOWN_FAMILY else ""
        writer.writerow([code, date, version, prior, *json.loads(answers), *families, match])


def write_contacts_csv(db, output):
    writer = csv.writer(output)
    writer.writerow(["codigo", "correo_seguimiento"])
    for code, email in db.execute("SELECT participant_code, email FROM followup_contacts ORDER BY participant_code"):
        # Some spreadsheet apps interpret even quoted CSV cells beginning with a formula marker.
        writer.writerow([code, "'" + email if email[0] in "=+-@" else email])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--contacts", action="store_true", help="Export follow-up contacts instead of responses.")
    args = parser.parse_args()
    with closing(connect(args.directory)) as database:
        export = write_contacts_csv if args.contacts else write_csv
        export(database, sys.stdout)
