"""REST API for PriceRadar."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, Query, Request
from fastapi.responses import JSONResponse

from priceradar import __version__
from priceradar.container import get_service
from priceradar.models import (
    Advice,
    AlertEvent,
    AlertRuleIn,
    AlertRuleOut,
    Forecast,
    PricePoint,
    ProductIn,
    ProductOut,
)
from priceradar.service import NotFoundError, PriceRadarService
from priceradar.sources import SourceError

app = FastAPI(
    title="PriceRadar API",
    version=__version__,
    description="Track marketplace prices, forecast them with ML and get buy/wait signals.",
)

Service = Annotated[PriceRadarService, Depends(get_service)]


@app.exception_handler(NotFoundError)
async def _not_found(_: Request, exc: NotFoundError) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(SourceError)
async def _source_error(_: Request, exc: SourceError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/products", response_model=list[ProductOut])
def list_products(service: Service) -> list[ProductOut]:
    return service.list_products()


@app.post("/products", response_model=ProductOut, status_code=201)
def add_product(data: ProductIn, service: Service) -> ProductOut:
    return service.add_product(data)


@app.get("/products/{product_id}", response_model=ProductOut)
def get_product(product_id: int, service: Service) -> ProductOut:
    return service.get_product(product_id)


@app.delete("/products/{product_id}", status_code=204)
def delete_product(product_id: int, service: Service) -> None:
    service.delete_product(product_id)


@app.get("/products/{product_id}/history", response_model=list[PricePoint])
def history(product_id: int, service: Service, days: int = Query(180, ge=1, le=730)) -> list[PricePoint]:
    return service.history(product_id, days)


@app.get("/products/{product_id}/forecast", response_model=Forecast)
def forecast(product_id: int, service: Service) -> Forecast:
    return service.forecast(product_id)


@app.get("/products/{product_id}/advice", response_model=Advice)
def advice(product_id: int, service: Service) -> Advice:
    return service.advice(product_id)


@app.post("/collect", response_model=list[AlertEvent])
def collect(service: Service) -> list[AlertEvent]:
    """Fetch fresh prices for all products now and return the alerts that fired."""
    _, _, events = service.collect()
    return events


@app.get("/alerts", response_model=list[AlertRuleOut])
def list_rules(service: Service) -> list[AlertRuleOut]:
    return service.list_rules()


@app.post("/alerts", response_model=AlertRuleOut, status_code=201)
def add_rule(data: AlertRuleIn, service: Service) -> AlertRuleOut:
    return service.add_rule(data)


@app.delete("/alerts/{rule_id}", status_code=204)
def delete_rule(rule_id: int, service: Service) -> None:
    service.delete_rule(rule_id)
