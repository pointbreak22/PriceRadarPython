from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from priceradar.api.main import app
from priceradar.container import get_service
from priceradar.models import AlertRuleIn, ProductIn
from priceradar.service import NotFoundError


@pytest.fixture
def client(seeded):
    app.dependency_overrides[get_service] = lambda: seeded
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_seed_creates_catalog_and_rules(seeded):
    products = seeded.list_products()
    assert len(products) == 6
    assert all(p.last_price for p in products)
    assert len(seeded.list_rules()) == 3
    assert seeded.seed_demo(days=10) == 0  # idempotent


def test_collect_appends_and_fires_alerts(seeded, notifier):
    seeded.add_rule(AlertRuleIn(product_id=1, kind="target_price", threshold=10**6))
    ok, failed, events = seeded.collect(now=datetime.now() + timedelta(minutes=1))
    assert (ok, failed) == (6, 0)
    assert any(e.product_id == 1 for e in events)
    assert notifier.sent
    # cooldown: the same rule does not fire twice in a row
    _, _, again = seeded.collect(now=datetime.now() + timedelta(minutes=2))
    assert not any(e.rule_id == events[0].rule_id for e in again)


def test_add_and_delete_product(service):
    p = service.add_product(ProductIn(source="demo", external_id="demo-lego", target_price=5000))
    assert p.title.startswith("Конструктор")
    assert service.list_rules()[0].kind == "target_price"
    service.delete_product(p.id)
    with pytest.raises(NotFoundError):
        service.get_product(p.id)


def test_api_endpoints(client):
    assert client.get("/health").json()["status"] == "ok"
    products = client.get("/products").json()
    pid = products[0]["id"]
    history = client.get(f"/products/{pid}/history?days=60").json()
    assert 55 <= len(history) <= 61
    forecast = client.get(f"/products/{pid}/forecast").json()
    assert len(forecast["points"]) == 14
    advice = client.get(f"/products/{pid}/advice").json()
    assert advice["verdict"] in {"buy_now", "wait", "neutral"}
    assert client.get("/products/999").status_code == 404


def test_api_rules_and_errors(client):
    rule = client.post("/alerts", json={"product_id": 1, "kind": "drop_pct", "threshold": 5}).json()
    assert client.delete(f"/alerts/{rule['id']}").status_code == 204
    assert client.post("/alerts", json={"product_id": 1, "kind": "bogus"}).status_code == 422
    bad = client.post("/products", json={"source": "demo", "external_id": "missing"})
    assert bad.status_code == 422
