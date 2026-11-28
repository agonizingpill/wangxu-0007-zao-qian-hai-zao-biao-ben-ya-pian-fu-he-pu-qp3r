CREATE TABLE archive_accessions (
    accession text PRIMARY KEY,
    cabinet text NOT NULL,
    donor_ledger text NOT NULL,
    material_label text NOT NULL,
    exchange_allowed boolean NOT NULL,
    recorded_by bigint NOT NULL REFERENCES users(id),
    received_on date NOT NULL
);
CREATE TABLE sheet_views (
    accession text NOT NULL REFERENCES archive_accessions(accession),
    side text NOT NULL CHECK (side IN ('retained', 'exchange')),
    sleeve text NOT NULL UNIQUE,
    scan_file text NOT NULL,
    orientation text NOT NULL CHECK (orientation IN ('label_up', 'label_down')),
    scan_dpi integer NOT NULL CHECK (scan_dpi BETWEEN 150 AND 1200),
    background text NOT NULL CHECK (background IN ('neutral','warm','dark')),
    edge_clearance_mm double precision NOT NULL CHECK (edge_clearance_mm BETWEEN 0 AND 45),
    fold_pct double precision NOT NULL CHECK (fold_pct BETWEEN 0 AND 100),
    reflection_pct double precision NOT NULL CHECK (reflection_pct BETWEEN 0 AND 100),
    label_visible boolean NOT NULL,
    entered_by bigint NOT NULL REFERENCES users(id),
    recorded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(accession,side),
    UNIQUE(accession,scan_file)
);
