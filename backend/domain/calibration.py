"""Version the reference cards so errata cannot silently change an inspection.

Errata accumulate into a draft candidate.  Submitting a candidate freezes its
card snapshot and its validation evidence; corrections reported afterwards are
filed against a fresh draft for the next version instead of mutating the
candidate under review.  Releasing swaps the active version, but only when every
held-out portfolio fold clears the bar and the candidate was drafted from the
version that is still active.  Inspections pin the active version at submission
time, so a later release cannot re-score them.
"""
from fastapi import APIRouter, Depends
from psycopg.types.json import Jsonb

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from domain.contracts import ErratumIn
from domain.quality_model import MIN_VALIDATION, validate

router = APIRouter(prefix="/optical-benchmarks", tags=["Calibration versions"])

FIELDS = ("version_no,status,base_version,intake,created_by,created_at,submitted_at,"
          "released_at,superseded_at,merged_into,model_evidence")
CARD_FIELDS = ("benchmark_code,archive_portfolio,scan_dpi,background,edge_clearance_mm,"
               "fold_pct,reflection_pct,label_visible,accepted")
ERRATUM_FIELDS = "benchmark_code,accepted,note,reported_at"
CALIBRATION_LOCK = 884302


def _lock(conn):
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (CALIBRATION_LOCK,))


def active_version(conn, *, lock=False):
    return conn.execute(
        "SELECT * FROM calibration_versions WHERE status='active'"
        + (" FOR UPDATE" if lock else "")
    ).fetchone()


def require_active(conn, *, lock=False):
    row = active_version(conn, lock=lock)
    if row is None:
        raise DomainError(409, "No active calibration version has been released")
    return row


def get_version(conn, version_no, *, lock=False):
    row = conn.execute(
        "SELECT * FROM calibration_versions WHERE version_no=%s"
        + (" FOR UPDATE" if lock else ""), (version_no,)
    ).fetchone()
    if row is None:
        raise DomainError(404, "Calibration version not found")
    return row


def frozen_cards(conn, version_no):
    rows = conn.execute(f"""
        SELECT {CARD_FIELDS} FROM calibration_cards
        WHERE version_no=%s ORDER BY benchmark_code
        """, (version_no,)).fetchall()
    if not rows:
        raise DomainError(409, "Calibration version has no frozen card snapshot")
    return rows


def version_cards(conn, version_no):
    """Cards that score an inspection: the frozen snapshot when the candidate has
    one, otherwise the live draft (errata plus any newly registered cards)."""
    if conn.execute("SELECT 1 FROM calibration_cards WHERE version_no=%s LIMIT 1",
                    (version_no,)).fetchone():
        return frozen_cards(conn, version_no)
    return _materialize(conn, version_no, get_version(conn, version_no)["base_version"])


def _snapshot(conn, base_version):
    """Start from the active snapshot so earlier errata stay in force, then add
    reference cards registered after that snapshot."""
    registry = {row["benchmark_code"]: dict(row)
                for row in conn.execute(f"SELECT {CARD_FIELDS} FROM optical_benchmarks")}
    if base_version is None:
        return registry
    cards = {row["benchmark_code"]: dict(row) for row in conn.execute(
        f"SELECT {CARD_FIELDS} FROM calibration_cards WHERE version_no=%s", (base_version,))}
    for code, row in registry.items():
        cards.setdefault(code, row)
    return cards


def _apply_errata(conn, version_no, cards):
    for erratum in conn.execute("""
        SELECT benchmark_code, accepted FROM benchmark_errata
        WHERE version_no=%s ORDER BY reported_at, id
        """, (version_no,)):
        if erratum["benchmark_code"] in cards:
            cards[erratum["benchmark_code"]]["accepted"] = erratum["accepted"]


def _materialize(conn, version_no, base_version):
    cards = _snapshot(conn, base_version)
    _apply_errata(conn, version_no, cards)
    conn.execute("DELETE FROM calibration_cards WHERE version_no=%s", (version_no,))
    for code in sorted(cards):
        card = cards[code]
        conn.execute(f"""
            INSERT INTO calibration_cards (version_no,{CARD_FIELDS})
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """, (version_no, code, card["archive_portfolio"], card["scan_dpi"], card["background"],
                  card["edge_clearance_mm"], card["fold_pct"], card["reflection_pct"],
                  card["label_visible"], card["accepted"]))
    return [cards[code] | {"benchmark_code": code} for code in sorted(cards)]


def _evidence(conn, version_no):
    folds, evidence = validate(frozen_cards(conn, version_no))
    evidence["validation"] = folds
    return evidence


def _detail(conn, version):
    body = dict(version)
    body["errata"] = conn.execute(f"""
        SELECT {ERRATUM_FIELDS} FROM benchmark_errata
        WHERE version_no=%s ORDER BY benchmark_code
        """, (version["version_no"],)).fetchall()
    body["card_count"] = conn.execute(
        "SELECT count(*) AS n FROM calibration_cards WHERE version_no=%s",
        (version["version_no"],)).fetchone()["n"]
    return body


def _new_draft(conn, actor, base_version):
    return conn.execute("""
        INSERT INTO calibration_versions(status,base_version,created_by)
        VALUES ('draft',%s,%s) RETURNING *
        """, (base_version, actor["id"])).fetchone()


def next_draft(conn, actor):
    """The inbox candidate for un-targeted errata: the newest open draft from the
    active version that was not opened as a parallel candidate."""
    active = active_version(conn, lock=True)
    active_no = active["version_no"] if active else None
    draft = conn.execute("""
        SELECT * FROM calibration_versions
        WHERE status='draft' AND intake AND base_version IS NOT DISTINCT FROM %s
        ORDER BY version_no DESC LIMIT 1
        """, (active_no,)).fetchone()
    if draft is not None:
        return draft
    return conn.execute("""
        INSERT INTO calibration_versions(status,base_version,intake,created_by)
        VALUES ('draft',%s,true,%s) RETURNING *
        """, (active_no, actor["id"])).fetchone()


def ensure_baseline(conn, actor_id):
    """Install a first active version for a fresh archive (demo seed)."""
    if conn.execute("SELECT 1 FROM calibration_versions LIMIT 1").fetchone():
        return
    if not conn.execute("SELECT 1 FROM optical_benchmarks LIMIT 1").fetchone():
        return
    version = conn.execute("""
        INSERT INTO calibration_versions(status,base_version,created_by,submitted_at,released_at)
        VALUES ('active',NULL,%s,now(),now()) RETURNING version_no
        """, (actor_id,)).fetchone()
    _materialize(conn, version["version_no"], None)
    conn.execute("UPDATE calibration_versions SET model_evidence=%s WHERE version_no=%s",
                 (Jsonb(_evidence(conn, version["version_no"])), version["version_no"]))


@router.post("/errata", status_code=201)
def report_erratum(body: ErratumIn, actor=Depends(allow("admin"))):
    """A correction lands in a draft candidate.  Target one with `version_no` to
    work on two candidates in parallel; leave it out and a correction reported
    after a candidate was submitted opens the next draft instead."""
    with transaction() as conn:
        _lock(conn)
        if not conn.execute("SELECT 1 FROM optical_benchmarks WHERE benchmark_code=%s",
                            (body.benchmark_code,)).fetchone():
            raise DomainError(404, "Reference card not found")
        if body.version_no is None:
            draft = next_draft(conn, actor)
        else:
            draft = get_version(conn, body.version_no, lock=True)
            if draft["status"] != "draft":
                raise DomainError(409, "Errata can only be filed against a draft candidate")
            active = active_version(conn, lock=True)
            if draft["base_version"] != (active["version_no"] if active else None):
                raise DomainError(409, "This candidate started from a version that is no longer "
                                       "active; rebase it before adding more errata")
        erratum = conn.execute(f"""
            INSERT INTO benchmark_errata(version_no,benchmark_code,accepted,note,reported_by)
            VALUES (%s,%s,%s,%s,%s)
            ON CONFLICT (version_no,benchmark_code) DO UPDATE SET
                accepted=excluded.accepted,note=excluded.note,
                reported_by=excluded.reported_by,reported_at=now()
            RETURNING {ERRATUM_FIELDS}
            """, (draft["version_no"], body.benchmark_code, body.accepted, body.note,
                  actor["id"])).fetchone()
        return {"version_no": draft["version_no"], "status": draft["status"], **erratum}


@router.get("/versions")
def list_versions(_actor=Depends(allow())):
    with transaction() as conn:
        return {"versions": conn.execute(
            f"SELECT {FIELDS} FROM calibration_versions ORDER BY version_no").fetchall()}


@router.get("/versions/active")
def current_version(_actor=Depends(allow())):
    with transaction() as conn:
        return _detail(conn, require_active(conn))


@router.post("/versions", status_code=201)
def open_candidate(actor=Depends(allow("admin"))):
    """Start an independent candidate from the current active version, so two
    drafts can be worked on and submitted side by side."""
    with transaction() as conn:
        _lock(conn)
        active = active_version(conn, lock=True)
        candidate = conn.execute("""
            INSERT INTO calibration_versions(status,base_version,created_by)
            VALUES ('draft',%s,%s) RETURNING *
            """, (active["version_no"] if active else None, actor["id"])).fetchone()
        return _detail(conn, candidate)


@router.get("/versions/{version_no}")
def version_detail(version_no: int, _actor=Depends(allow())):
    with transaction() as conn:
        return _detail(conn, get_version(conn, version_no))


@router.get("/versions/{version_no}/cards")
def card_snapshot(version_no: int, _actor=Depends(allow())):
    with transaction() as conn:
        get_version(conn, version_no)
        rows = conn.execute(f"""
            SELECT {CARD_FIELDS} FROM calibration_cards
            WHERE version_no=%s ORDER BY benchmark_code
            """, (version_no,)).fetchall()
        return {"version_no": version_no, "cards": rows}


@router.post("/versions/{version_no}/submit")
def submit_version(version_no: int, _actor=Depends(allow("admin"))):
    with transaction() as conn:
        _lock(conn)
        version = get_version(conn, version_no, lock=True)
        if version["status"] != "draft":
            raise DomainError(409, "Only a draft candidate can be submitted for review")
        active = active_version(conn, lock=True)
        if version["base_version"] != (active["version_no"] if active else None):
            raise DomainError(409, "This draft started from a version that is no longer active; "
                                   "rebase it onto the active version before review")
        _materialize(conn, version_no, version["base_version"])
        return _detail(conn, conn.execute(f"""
            UPDATE calibration_versions
            SET status='submitted',submitted_at=now(),model_evidence=%s
            WHERE version_no=%s RETURNING {FIELDS}
            """, (Jsonb(_evidence(conn, version_no)), version_no)).fetchone())


@router.post("/versions/{version_no}/release")
def release_version(version_no: int, _actor=Depends(allow("admin"))):
    """Release a candidate validated against its own frozen snapshot.  A sibling
    drafted from the same base is superseded and must be rebased for re-review;
    its own errata were frozen at submission, so they are not silently folded in.
    """
    with transaction() as conn:
        _lock(conn)
        version = get_version(conn, version_no, lock=True)
        if version["status"] != "submitted":
            raise DomainError(409, "Only a submitted candidate can be released")
        active = active_version(conn, lock=True)
        if version["base_version"] != (active["version_no"] if active else None):
            raise DomainError(409, "Another candidate from this base is already active; "
                                   "fold this one into the new active version and review it again")
        evidence = _evidence(conn, version_no)
        if not evidence["folds_validated"]:
            failing = [fold for fold in evidence["validation"]
                       if fold["balanced_accuracy"] < MIN_VALIDATION]
            raise DomainError(409, f"Every held-out portfolio fold must reach {MIN_VALIDATION}; "
                                   f"{len(failing)} fold(s) did not")
        if active is not None:
            conn.execute("""
                UPDATE calibration_versions
                SET status='superseded',superseded_at=now(),merged_into=%s
                WHERE version_no=%s
                """, (version_no, active["version_no"]))
        return _detail(conn, conn.execute(f"""
            UPDATE calibration_versions
            SET status='active',released_at=now(),model_evidence=%s
            WHERE version_no=%s RETURNING {FIELDS}
            """, (Jsonb(evidence), version_no)).fetchone())


@router.post("/versions/{version_no}/rebase")
def rebase_version(version_no: int, actor=Depends(allow("admin"))):
    """Fold a candidate that lost the race (or never released) into the active
    version's snapshot, then send the merged candidate back through review."""
    with transaction() as conn:
        _lock(conn)
        old = get_version(conn, version_no, lock=True)
        if old["status"] not in ("draft", "submitted"):
            raise DomainError(409, "Only a draft or submitted candidate can be rebased")
        active = require_active(conn, lock=True)
        if old["base_version"] == active["version_no"]:
            raise DomainError(409, "This candidate already starts from the active version")
        merged = _new_draft(conn, actor, active["version_no"])
        conn.execute("""
            INSERT INTO benchmark_errata(version_no,benchmark_code,accepted,note,reported_by,reported_at)
            SELECT %s,benchmark_code,accepted,note,reported_by,reported_at
            FROM benchmark_errata WHERE version_no=%s
            ON CONFLICT (version_no,benchmark_code) DO UPDATE SET
                accepted=excluded.accepted,note=excluded.note,
                reported_by=excluded.reported_by,reported_at=excluded.reported_at
            WHERE excluded.reported_at > benchmark_errata.reported_at
            """, (merged["version_no"], version_no))
        conn.execute("""
            UPDATE calibration_versions SET status='merged',merged_into=%s WHERE version_no=%s
            """, (merged["version_no"], version_no))
        _materialize(conn, merged["version_no"], active["version_no"])
        return _detail(conn, conn.execute(f"""
            UPDATE calibration_versions
            SET status='submitted',submitted_at=now(),model_evidence=%s
            WHERE version_no=%s RETURNING {FIELDS}
            """, (Jsonb(_evidence(conn, merged["version_no"])), merged["version_no"])).fetchone())
