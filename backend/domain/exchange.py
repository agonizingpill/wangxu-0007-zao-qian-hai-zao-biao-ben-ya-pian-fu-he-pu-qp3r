"""Issue an exchange-facility certificate only for a cleared, matching pair."""
from fastapi import APIRouter, Depends, Query

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from domain.attestations import get_attestations
from domain.contracts import ExchangeIn
from domain.inspections import read_inspection
from domain.intake import get_accession

router = APIRouter(tags=["Exchange certificate"])
CERTIFICATE_FIELDS = "certificate_no,accession,destination,signed_at"


@router.post("/accessions/{accession}/exchange", status_code=201)
def issue_certificate(accession: str, body: ExchangeIn, actor=Depends(allow("admin"))):
    with transaction() as conn:
        entry = get_accession(conn, accession, lock=True)
        if not entry["exchange_allowed"]:
            raise DomainError(409, "Donor ledger does not permit exchanging the duplicate")
        inspection = read_inspection(conn, accession)
        attestations = get_attestations(conn, accession)
        if len(attestations) != 2:
            raise DomainError(409, "Separate attestations are required for the retained and exchange sheets")
        if any(not attestation["approve"] for attestation in attestations):
            raise DomainError(409, "Both sheets must have concordant approval")
        if not inspection["recommended"]:
            raise DomainError(409, "The optical bench did not clear both sheets")
        return conn.execute(f"""
            INSERT INTO exchange_certificates(accession,destination,signed_by) VALUES (%s,%s,%s)
            RETURNING {CERTIFICATE_FIELDS}
            """, (accession, body.destination, actor["id"])).fetchone()


@router.get("/exchange/certificates")
def manifest(destination: str | None = None, limit: int = Query(25, ge=1, le=100), _actor=Depends(allow())):
    with transaction() as conn:
        rows = conn.execute(f"""
            SELECT {CERTIFICATE_FIELDS} FROM exchange_certificates WHERE (%s::text IS NULL OR destination=%s)
            ORDER BY certificate_no DESC LIMIT %s
            """, (destination, destination, limit)).fetchall()
        return {"certificates": rows}
