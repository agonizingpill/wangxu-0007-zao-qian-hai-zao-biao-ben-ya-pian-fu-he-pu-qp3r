CREATE TABLE optical_benchmarks (
    benchmark_code text PRIMARY KEY,
    archive_portfolio text NOT NULL,
    scan_dpi integer NOT NULL,
    background text NOT NULL CHECK (background IN ('neutral','warm','dark')),
    edge_clearance_mm double precision NOT NULL,
    fold_pct double precision NOT NULL,
    reflection_pct double precision NOT NULL,
    label_visible boolean NOT NULL,
    accepted boolean NOT NULL
);
CREATE INDEX optical_benchmark_portfolios ON optical_benchmarks(archive_portfolio);
CREATE TABLE pair_inspections (
    accession text PRIMARY KEY REFERENCES archive_accessions(accession),
    job_id bigint NOT NULL UNIQUE REFERENCES jobs(id),
    retained_probability double precision NOT NULL CHECK (retained_probability BETWEEN 0 AND 1),
    exchange_probability double precision NOT NULL CHECK (exchange_probability BETWEEN 0 AND 1),
    recommended boolean NOT NULL,
    model_evidence jsonb NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX one_pending_pair_inspection
    ON jobs((payload->>'accession')) WHERE kind='sheet_optics' AND status='queued';
