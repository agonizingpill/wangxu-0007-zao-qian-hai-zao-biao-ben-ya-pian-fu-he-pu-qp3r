"""Attach the two independently labeled scan records to one accession."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from domain.contracts import Side, ViewIn
from domain.intake import get_accession
from domain.measurements import values

router = APIRouter(tags=["Optical sheet pair"])
FIELDS = """accession,side,sleeve,scan_file,orientation,scan_dpi,background,
edge_clearance_mm,fold_pct,reflection_pct,label_visible,recorded_at"""


def read_pair(conn, accession):
    return conn.execute("SELECT * FROM sheet_views WHERE accession=%s ORDER BY side", (accession,)).fetchall()


@router.get("/accessions/{accession}/sheets")
def view_sheets(accession: str, _actor=Depends(allow())):
    with transaction() as conn:
        get_accession(conn, accession)
        rows = conn.execute(f"SELECT {FIELDS} FROM sheet_views WHERE accession=%s ORDER BY side", (accession,)).fetchall()
        return {"sheets": rows}


@router.put("/accessions/{accession}/sheets/{side}", status_code=201)
def save_scan(accession: str, side: Side, body: ViewIn, actor=Depends(allow("admin", "operator"))):
    with transaction() as conn:
        get_accession(conn, accession, lock=True)
        inspected = conn.execute("SELECT 1 FROM pair_inspections WHERE accession=%s", (accession,)).fetchone()
        queued = conn.execute("""
            SELECT 1 FROM jobs WHERE kind='sheet_optics' AND status='queued' AND payload->>'accession'=%s
            """, (accession,)).fetchone()
        if inspected or queued:
            raise DomainError(409, "Scan measurements are frozen for the optical inspection")
        return conn.execute(f"""
            INSERT INTO sheet_views (accession,side,sleeve,scan_file,orientation,scan_dpi,background,
                                      edge_clearance_mm,fold_pct,reflection_pct,label_visible,entered_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (accession,side) DO UPDATE SET
                sleeve=excluded.sleeve,scan_file=excluded.scan_file,orientation=excluded.orientation,
                scan_dpi=excluded.scan_dpi,background=excluded.background,edge_clearance_mm=excluded.edge_clearance_mm,
                fold_pct=excluded.fold_pct,reflection_pct=excluded.reflection_pct,label_visible=excluded.label_visible,
                entered_by=excluded.entered_by,recorded_at=now()
            RETURNING {FIELDS}
            """, (accession, side.value, body.sleeve, body.scan_file, body.orientation.value,
                  *values(body), actor["id"])).fetchone()
