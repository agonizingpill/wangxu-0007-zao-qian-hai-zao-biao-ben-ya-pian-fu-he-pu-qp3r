"""Check pairs before queueing, then persist model evidence for both sheets."""
from fastapi import APIRouter, Depends
from psycopg.types.json import Jsonb

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from core.jobs import enqueue
from domain.benchmarks import latest_benchmarks
from domain.contracts import Orientation
from domain.intake import get_accession
from domain.quality_model import CUTOFF, MIN_VALIDATION, run_model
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
        return queued or enqueue(conn, "sheet_optics", {"accession": accession})


def finish_inspection(conn, accession):
    get_accession(conn, accession, lock=True)
    observations = inspectable_pair(conn, accession)
    scores, provenance = run_model(latest_benchmarks(conn), observations)
    recommended = min(scores.values()) >= CUTOFF and provenance["balanced_accuracy"] >= MIN_VALIDATION
    job = conn.execute("""
        SELECT id FROM jobs WHERE kind='sheet_optics' AND status='queued' AND payload->>'accession'=%s
        """, (accession,)).fetchone()
    conn.execute("""
        INSERT INTO pair_inspections
            (accession,job_id,retained_probability,exchange_probability,recommended,model_evidence)
        VALUES (%s,%s,%s,%s,%s,%s)
        """, (accession, job["id"], scores["retained"], scores["exchange"], recommended, Jsonb(provenance))
    )
    return {"accession": accession, "probabilities": scores, "recommended": recommended, "model_evidence": provenance}
