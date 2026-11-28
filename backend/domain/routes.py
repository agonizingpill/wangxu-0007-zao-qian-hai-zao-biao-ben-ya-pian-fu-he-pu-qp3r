"""Mount independently operated archive routes."""
from fastapi import APIRouter

from domain import attestations, benchmarks, calibration, exchange, inspections, intake, sleeves

router = APIRouter()
for module in (intake, sleeves, benchmarks, calibration, inspections, attestations, exchange):
    router.include_router(module.router)
