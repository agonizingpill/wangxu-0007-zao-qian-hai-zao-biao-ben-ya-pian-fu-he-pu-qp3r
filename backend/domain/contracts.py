"""Input vocabulary for sheets in an existing dried reference archive."""
from datetime import date
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

AssetCode = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9-]{2,34}$")]


class Side(StrEnum):
    RETAINED = "retained"
    EXCHANGE = "exchange"


class Orientation(StrEnum):
    LABEL_UP = "label_up"
    LABEL_DOWN = "label_down"


class AccessionIn(BaseModel):
    accession: AssetCode
    cabinet: AssetCode
    donor_ledger: AssetCode
    material_label: str = Field(min_length=3, max_length=100)
    exchange_allowed: bool
    received_on: date


class OpticalIn(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    scan_dpi: int = Field(ge=150, le=1200)
    background: Literal["neutral", "warm", "dark"]
    edge_clearance_mm: float = Field(ge=0, le=45)
    fold_pct: float = Field(ge=0, le=100)
    reflection_pct: float = Field(ge=0, le=100)
    label_visible: bool


class ViewIn(OpticalIn):
    sleeve: AssetCode
    scan_file: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}\.(tif|tiff|png)$")
    orientation: Orientation


class BenchmarkIn(OpticalIn):
    benchmark_code: AssetCode
    archive_portfolio: AssetCode
    accepted: bool


class ErratumIn(BaseModel):
    benchmark_code: AssetCode
    accepted: bool
    note: str = Field(min_length=3, max_length=280)
    version_no: int | None = Field(default=None, ge=1)


class AttestationIn(BaseModel):
    approve: bool
    observations: str = Field(min_length=5, max_length=280)


class ExchangeIn(BaseModel):
    destination: str = Field(min_length=3, max_length=120)
