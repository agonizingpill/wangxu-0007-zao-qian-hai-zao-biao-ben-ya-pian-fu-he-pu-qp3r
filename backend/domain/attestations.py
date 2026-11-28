"""An assessor records one optical judgement for each original sleeve."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from domain.contracts import AttestationIn, Side
from domain.inspections import read_inspection
from domain.intake import get_accession

router = APIRouter(tags=["Sheet attestation"])
FIELDS = "side,approve,observations,signed_at"


def get_attestations(conn, accession):
    return conn.execute(f"SELECT {FIELDS} FROM pair_attestations WHERE accession=%s ORDER BY side",
                        (accession,)).fetchall()


@router.get("/accessions/{accession}/attestations")
def read_attestations(accession: str, _actor=Depends(allow())):
    with transaction() as conn:
        get_accession(conn, accession)
        return {"attestations": get_attestations(conn, accession)}


@router.post("/accessions/{accession}/attestations/{side}", status_code=201)
def attest_sheet(accession: str, side: Side, body: AttestationIn, actor=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        get_accession(conn, accession, lock=True)
        read_inspection(conn, accession)
        original = conn.execute("""
            SELECT entered_by, label_visible FROM sheet_views WHERE accession=%s AND side=%s
            """, (accession, side.value)).fetchone()
        if original["entered_by"] == actor["id"]:
            raise DomainError(409, "The scan recorder cannot attest their own sheet")
        if body.approve and not original["label_visible"]:
            raise DomainError(409, "An unreadable accession label cannot be approved")
        return conn.execute(f"""
            INSERT INTO pair_attestations(accession,side,approve,observations,assessor)
            VALUES (%s,%s,%s,%s,%s) RETURNING {FIELDS}
            """, (accession, side.value, body.approve, body.observations, actor["id"])).fetchone()
