-- Calibration candidates: errata accumulate into a draft, are frozen at review,
-- and only a fully validated candidate may replace the active version.
CREATE TABLE calibration_versions (
    version_no bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    status text NOT NULL DEFAULT 'draft'
        CHECK (status IN ('draft', 'submitted', 'active', 'superseded', 'merged')),
    base_version bigint REFERENCES calibration_versions(version_no),
    intake boolean NOT NULL DEFAULT false,
    created_by bigint NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    submitted_at timestamptz,
    released_at timestamptz,
    superseded_at timestamptz,
    merged_into bigint REFERENCES calibration_versions(version_no),
    model_evidence jsonb
);
CREATE UNIQUE INDEX one_active_calibration_version
    ON calibration_versions(status) WHERE status = 'active';
CREATE INDEX calibration_versions_base ON calibration_versions(base_version);

-- Immutable card snapshot used for review and for scoring pinned inspections.
CREATE TABLE calibration_cards (
    version_no bigint NOT NULL REFERENCES calibration_versions(version_no),
    benchmark_code text NOT NULL,
    archive_portfolio text NOT NULL,
    scan_dpi integer NOT NULL,
    background text NOT NULL CHECK (background IN ('neutral','warm','dark')),
    edge_clearance_mm double precision NOT NULL,
    fold_pct double precision NOT NULL,
    reflection_pct double precision NOT NULL,
    label_visible boolean NOT NULL,
    accepted boolean NOT NULL,
    PRIMARY KEY (version_no, benchmark_code)
);

-- Corrections reported after a candidate was submitted open a fresh draft, so
-- they belong to the next version rather than mutating the candidate under review.
CREATE TABLE benchmark_errata (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    version_no bigint NOT NULL REFERENCES calibration_versions(version_no),
    benchmark_code text NOT NULL REFERENCES optical_benchmarks(benchmark_code),
    accepted boolean NOT NULL,
    note text,
    reported_by bigint NOT NULL REFERENCES users(id),
    reported_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (version_no, benchmark_code)
);
CREATE INDEX benchmark_errata_version ON benchmark_errata(version_no);

ALTER TABLE pair_inspections
    ADD COLUMN calibration_version bigint REFERENCES calibration_versions(version_no);
