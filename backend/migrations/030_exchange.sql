CREATE TABLE pair_attestations (
    accession text NOT NULL REFERENCES pair_inspections(accession),
    side text NOT NULL,
    approve boolean NOT NULL,
    observations text NOT NULL,
    assessor bigint NOT NULL REFERENCES users(id),
    signed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(accession,side),
    FOREIGN KEY(accession,side) REFERENCES sheet_views(accession,side)
);
CREATE TABLE exchange_certificates (
    certificate_no bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    accession text NOT NULL UNIQUE REFERENCES pair_inspections(accession),
    destination text NOT NULL,
    signed_by bigint NOT NULL REFERENCES users(id),
    signed_at timestamptz NOT NULL DEFAULT now()
);
