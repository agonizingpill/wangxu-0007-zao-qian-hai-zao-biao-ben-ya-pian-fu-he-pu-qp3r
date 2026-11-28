"""Record custody and exchange rights from the donor's dry-sheet ledger."""
from fastapi import APIRouter, Depends, Query

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from domain.contracts import AccessionIn

router = APIRouter(prefix="/accessions", tags=["Archive accessions"])
FIELDS = "accession,cabinet,donor_ledger,material_label,exchange_allowed,received_on"


def get_accession(conn, accession, *, lock=False):
    statement = "SELECT * FROM archive_accessions WHERE accession=%s"
    row = conn.execute(statement + (" FOR UPDATE" if lock else ""), (accession,)).fetchone()
    if row is None:
        raise DomainError(404, "Accession not found")
    return row


@router.post("", status_code=201)
def register(body: AccessionIn, actor=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        return conn.execute(f"""
            INSERT INTO archive_accessions
                (accession,cabinet,donor_ledger,material_label,exchange_allowed,received_on,recorded_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING {FIELDS}
            """, (body.accession, body.cabinet, body.donor_ledger, body.material_label,
                  body.exchange_allowed, body.received_on, actor["id"])).fetchone()


@router.get("")
def accessions(limit: int = Query(30, ge=1, le=100), _actor=Depends(allow())):
    with transaction() as conn:
        rows = conn.execute(f"SELECT {FIELDS} FROM archive_accessions ORDER BY received_on DESC,accession LIMIT %s",
                            (limit,)).fetchall()
        return {"accessions": rows}


@router.get("/{accession}")
def accession_card(accession: str, _actor=Depends(allow())):
    with transaction() as conn:
        row = get_accession(conn, accession)
        row.pop("recorded_by")
        stages = conn.execute("""
            SELECT
               (SELECT count(*) FROM sheet_views WHERE accession=%(accession)s) AS sheet_count,
               (SELECT count(*) FROM pair_attestations WHERE accession=%(accession)s) AS attestation_count,
               EXISTS (SELECT 1 FROM pair_inspections WHERE accession=%(accession)s) AS inspected,
               EXISTS (SELECT 1 FROM exchange_certificates WHERE accession=%(accession)s) AS certified
            """, {"accession": accession}).fetchone()
        return {**row, **stages}
