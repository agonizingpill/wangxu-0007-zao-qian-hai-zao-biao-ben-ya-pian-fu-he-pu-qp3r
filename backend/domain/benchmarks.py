"""Maintain historically graded optical cards and their validation portfolios."""
from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain.contracts import BenchmarkIn
from domain.measurements import values

router = APIRouter(prefix="/optical-benchmarks", tags=["Reference quality cards"])


def insert_benchmark(conn, body: BenchmarkIn, demo=False):
    repeat = "ON CONFLICT DO NOTHING" if demo else ""
    return conn.execute(f"""
        INSERT INTO optical_benchmarks (benchmark_code,archive_portfolio,scan_dpi,background,
            edge_clearance_mm,fold_pct,reflection_pct,label_visible,accepted)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) {repeat}
        RETURNING benchmark_code,archive_portfolio,accepted
        """, (body.benchmark_code, body.archive_portfolio, *values(body), body.accepted)).fetchone()


def latest_benchmarks(conn):
    return conn.execute("SELECT * FROM optical_benchmarks ORDER BY benchmark_code LIMIT 1000").fetchall()


@router.post("", status_code=201)
def add_benchmark(body: BenchmarkIn, _actor=Depends(allow("admin"))):
    with transaction() as conn:
        return insert_benchmark(conn, body)


@router.get("/portfolios")
def archive_portfolios(_actor=Depends(allow())):
    with transaction() as conn:
        rows = conn.execute("""
            SELECT archive_portfolio,count(*) AS samples,count(*) FILTER (WHERE accepted) AS approved
            FROM optical_benchmarks GROUP BY archive_portfolio ORDER BY archive_portfolio
            """).fetchall()
        return {"portfolios": rows}
