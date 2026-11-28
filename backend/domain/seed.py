"""Install reference folios and a demonstration accession under a natural key."""
from domain.benchmarks import insert_benchmark
from domain.calibration import ensure_baseline
from domain.demo_cards import portfolios


def seed(conn):
    user_id = conn.execute("SELECT id FROM users WHERE username='operator'").fetchone()["id"]
    conn.execute("""
        INSERT INTO archive_accessions
            (accession,cabinet,donor_ledger,material_label,exchange_allowed,received_on,recorded_by)
        VALUES ('ALGA-1129','CABS-3','LEDGER-41','182号旧海藻标本双份档',true,'2026-11-29',%s),
               ('ALGA-KEEP','CABS-7','LEDGER-22','194号限定馆藏双份档',false,'2026-11-28',%s)
        ON CONFLICT DO NOTHING
        """, (user_id, user_id))
    conn.execute("""
        INSERT INTO sheet_views
            (accession,side,sleeve,scan_file,orientation,scan_dpi,background,
             edge_clearance_mm,fold_pct,reflection_pct,label_visible,entered_by)
        VALUES ('ALGA-1129','retained','SLEEVE-18-R','alga-1129-r.tif','label_up',450,'neutral',13.5,2.4,1.8,true,%s),
               ('ALGA-1129','exchange','SLEEVE-18-E','alga-1129-e.tif','label_down',450,'neutral',13.2,2.6,1.6,true,%s)
        ON CONFLICT DO NOTHING
        """, (user_id, user_id))
    for card in portfolios():
        insert_benchmark(conn, card, demo=True)
    ensure_baseline(conn, user_id)
