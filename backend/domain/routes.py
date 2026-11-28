"""Mount independently operated archive routes."""
from fastapi import APIRouter

from domain import attestations, benchmarks, exchange, inspections, intake, sleeves

router = APIRouter()
for module in (intake, sleeves, benchmarks, inspections, attestations, exchange):
    router.include_router(module.router)
