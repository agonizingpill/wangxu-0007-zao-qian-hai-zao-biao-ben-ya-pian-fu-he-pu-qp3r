"""Check pairs before queueing, then persist model evidence for both sheets.

The optical check is scored against the version that was active when the
inspection was submitted.  That version number is stored in the job payload, so
a restarted worker or a run that only begins after a later release still scores
against the submission-time snapshot instead of the newly active one.
"""
from fastapi import APIRouter, Depends
from psycopg.types.json import Jsonb

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from core.jobs import enqueue
from domain.calibration import require_active, version_cards
from domain.contracts import Orientation
from domain.intake import get_accession
from domain.quality_model import CUTOFF, run_model
from domain.sleeves import read_pair

router = APIRouter(tags=["Optical inspection"])


def inspectable_pair(conn, accession):
    pair = read_pair(conn, accession)
    if len(pair) != 2:
        raise DomainError(409, "A retained sheet and an exchange sheet are both required")
    if any(sheet["orientation"] != Orientation.LABEL_UP for sheet in pair):
        raise DomainError(409, "Scan orientation mismatch: place both shelf labels at the top")
    return pair


def read_inspection(conn, accession):
    row = conn.execute("SELECT * FROM pair_inspections WHERE accession=%s", (accession,)).fetchone()
    if row is None:
        raise DomainError(404, "A scored pair inspection has not been recorded")
    return row


@router.get("/accessions/{accession}/inspection")
def inspection_detail(accession: str, _actor=Depends(allow())):
    with transaction() as conn:
        return read_inspection(conn, accession)


@router.post("/accessions/{accession}/inspection", status_code=202)
def schedule_inspection(accession: str, _actor=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        get_accession(conn, accession, lock=True)
        inspectable_pair(conn, accession)
        if conn.execute("SELECT 1 FROM pair_inspections WHERE accession=%s", (accession,)).fetchone():
            raise DomainError(409, "This accession already has a sealed inspection")
        queued = conn.execute("""
            SELECT id,kind,status FROM jobs WHERE kind='sheet_optics' AND status='queued' AND payload->>'accession'=%s
            """, (accession,)).fetchone()
        if queued:
            return queued
        version = require_active(conn)
        return enqueue(conn, "sheet_optics", {
            "accession": accession,
            "calibration_version": version["version_no"],
        })


def finish_inspection(conn, accession, calibration_version):
    get_accession(conn, accession, lock=True)
    observations = inspectable_pair(conn, accession)
    archive = version_cards(conn, calibration_version)
    scores, provenance = run_model(archive, observations)
    provenance["calibration_version"] = calibration_version
    recommended = min(scores.values()) >= CUTOFF and provenance["folds_validated"]
    job = conn.execute("""
        SELECT id FROM jobs WHERE kind='sheet_optics' AND status='queued' AND payload->>'accession'=%s
        """, (accession,)).fetchone()
    conn.execute("""
        INSERT INTO pair_inspections
            (accession,job_id,retained_probability,exchange_probability,recommended,
             calibration_version,model_evidence)
        VALUES (%s,%s,%s,%s,%s,%s,%s)
        """, (accession, job["id"], scores["retained"], scores["exchange"], recommended,
              calibration_version, Jsonb(provenance))
    )
    return {"accession": accession, "calibration_version": calibration_version,
            "probabilities": scores, "recommended": recommended, "model_evidence": provenance}
