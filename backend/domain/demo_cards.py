"""Generate synthetic, read-only optical quality card measurements."""
from random import Random

from domain.contracts import BenchmarkIn


def portfolios():
    random = Random(884)
    for group in range(1, 6):
        for sample in range(1, 17):
            accepted = sample % 2 == 0
            yield BenchmarkIn(
                benchmark_code=f"CARD-{group}-{sample:02}",
                archive_portfolio=f"FOLIO-{group}",
                accepted=accepted,
                scan_dpi=random.choice((300, 400, 450, 600)),
                background=random.choice(("neutral", "warm", "dark")),
                edge_clearance_mm=random.uniform(12, 16) if accepted else random.uniform(0.5, 3),
                fold_pct=random.uniform(1, 4) if accepted else random.uniform(14, 32),
                reflection_pct=random.uniform(0.5, 4) if accepted else random.uniform(15, 39),
                label_visible=accepted or sample % 3 == 0,
            )
