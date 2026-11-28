"""Run an optical pair inspection through the shared worker."""
from core.errors import DomainError
from domain.inspections import finish_inspection


def run(conn, kind, payload):
    if kind == "sheet_optics":
        return finish_inspection(conn, payload["accession"], payload["calibration_version"])
    raise DomainError(422, f"Unsupported optical archive task {kind}")
