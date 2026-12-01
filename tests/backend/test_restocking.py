"""
Tests for restocking API endpoints.
"""
from datetime import date, timedelta

import pytest

import mock_data


@pytest.fixture(autouse=True)
def clear_restocking_orders():
    """Restocking orders live in a module-level list; reset it so tests stay independent."""
    mock_data.restocking_orders.clear()
    yield
    mock_data.restocking_orders.clear()


def get_recommendations(client, budget):
    response = client.get(f"/api/restocking/recommendations?budget={budget}")
    assert response.status_code == 200
    return response.json()


class TestDemandForecastPricing:
    """The demand forecast now carries the fields restocking depends on."""

    def test_demand_forecast_includes_cost_and_lead_time(self, client):
        """Test that every forecast has a positive unit cost and lead time."""
        response = client.get("/api/demand")
        assert response.status_code == 200

        data = response.json()
        assert len(data) > 0
        for forecast in data:
            assert isinstance(forecast["unit_cost"], (int, float))
            assert isinstance(forecast["lead_time_days"], int)
            assert forecast["unit_cost"] > 0
            assert forecast["lead_time_days"] > 0


class TestRestockRecommendations:
    """Test suite for GET /api/restocking/recommendations."""

    def test_recommendations_structure(self, client):
        """Test the response shape and the fields on each recommended item."""
        data = get_recommendations(client, 5000)
        for field in ("max_budget", "budget", "total_cost", "items"):
            assert field in data

        assert len(data["items"]) > 0
        for item in data["items"]:
            for field in (
                "sku", "name", "trend", "current_demand", "forecasted_demand",
                "unit_cost", "lead_time_days", "recommended_quantity",
                "line_total", "priority",
            ):
                assert field in item
            assert item["recommended_quantity"] > 0

    def test_zero_budget_returns_no_items(self, client):
        """Test that a zero budget recommends nothing."""
        data = get_recommendations(client, 0)
        assert data["items"] == []
        assert data["total_cost"] == 0

    def test_max_budget_covers_every_forecast(self, client):
        """Test that the max budget buys the full forecast quantity of every item."""
        forecasts = client.get("/api/demand").json()
        max_budget = get_recommendations(client, 0)["max_budget"]

        data = get_recommendations(client, max_budget)
        assert len(data["items"]) == len(forecasts)
        for item in data["items"]:
            assert item["recommended_quantity"] == item["forecasted_demand"]
        assert abs(data["total_cost"] - max_budget) < 0.01

    def test_max_budget_calculation(self, client):
        """Test that max_budget equals the cost of every forecast at full quantity."""
        forecasts = client.get("/api/demand").json()
        expected = sum(f["forecasted_demand"] * f["unit_cost"] for f in forecasts)
        assert abs(get_recommendations(client, 0)["max_budget"] - expected) < 0.01

    def test_priority_order_by_trend_then_gap(self, client):
        """Test that increasing trends come first, and larger demand gaps rank higher within a trend."""
        max_budget = get_recommendations(client, 0)["max_budget"]
        items = get_recommendations(client, max_budget)["items"]

        trend_rank = {"increasing": 0, "stable": 1, "decreasing": 2}
        keys = [
            (trend_rank[i["trend"]], -(i["forecasted_demand"] - i["current_demand"]))
            for i in items
        ]
        assert keys == sorted(keys)
        assert [i["priority"] for i in items] == list(range(1, len(items) + 1))

    def test_partial_quantity_when_budget_runs_short(self, client):
        """Test that the top item gets a partial quantity when its full forecast doesn't fit."""
        max_budget = get_recommendations(client, 0)["max_budget"]
        top = get_recommendations(client, max_budget)["items"][0]
        full_cost = top["forecasted_demand"] * top["unit_cost"]

        # Enough for about half of the top item only.
        budget = round(full_cost / 2, 2)
        items = get_recommendations(client, budget)["items"]

        assert items[0]["sku"] == top["sku"]
        assert 0 < items[0]["recommended_quantity"] < top["forecasted_demand"]

    @pytest.mark.parametrize("budget", [1, 99.99, 1234.56, 5000, 20000, 33333.33])
    def test_total_never_exceeds_budget(self, client, budget):
        """Test that recommendations always fit within the budget."""
        data = get_recommendations(client, budget)
        assert data["total_cost"] <= budget
        line_sum = sum(i["line_total"] for i in data["items"])
        assert abs(data["total_cost"] - line_sum) < 0.01

    def test_negative_budget_rejected(self, client):
        """Test that a negative budget returns 400."""
        response = client.get("/api/restocking/recommendations?budget=-5")
        assert response.status_code == 400


class TestRestockOrders:
    """Test suite for POST and GET /api/restocking-orders."""

    def test_get_restock_orders_empty(self, client):
        """Test that no orders exist before any are submitted."""
        response = client.get("/api/restocking-orders")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_restock_order(self, client):
        """Test creating an order from recommendations: totals, lead time and delivery date."""
        rec = get_recommendations(client, 10000)
        payload = {
            "budget": 10000,
            "items": [{"sku": i["sku"], "quantity": i["recommended_quantity"]} for i in rec["items"]],
        }

        response = client.post("/api/restocking-orders", json=payload)
        assert response.status_code == 201

        order = response.json()
        assert order["order_number"] == "RST-0001"
        assert order["status"] == "Submitted"
        assert abs(order["total_value"] - rec["total_cost"]) < 0.01

        expected_lead = max(i["lead_time_days"] for i in rec["items"])
        assert order["lead_time_days"] == expected_lead
        assert order["order_date"] == date.today().isoformat()
        assert order["expected_delivery"] == (date.today() + timedelta(days=expected_lead)).isoformat()

    def test_create_order_uses_server_prices(self, client):
        """Test that line totals use the server's unit cost."""
        forecast = client.get("/api/demand").json()[0]
        response = client.post("/api/restocking-orders", json={
            "budget": 100000,
            "items": [{"sku": forecast["item_sku"], "quantity": 10, "unit_cost": 0.01}],
        })
        assert response.status_code == 201

        line = response.json()["items"][0]
        assert line["unit_cost"] == forecast["unit_cost"]
        assert abs(line["line_total"] - 10 * forecast["unit_cost"]) < 0.01

    def test_created_order_appears_in_list_newest_first(self, client):
        """Test that submitted orders are listed newest first."""
        forecast = client.get("/api/demand").json()[0]
        for _ in range(2):
            client.post("/api/restocking-orders", json={
                "budget": 100000,
                "items": [{"sku": forecast["item_sku"], "quantity": 1}],
            })

        orders = client.get("/api/restocking-orders").json()
        assert [o["order_number"] for o in orders] == ["RST-0002", "RST-0001"]

    def test_create_order_unknown_sku(self, client):
        """Test that an unknown SKU returns 400."""
        response = client.post("/api/restocking-orders", json={
            "budget": 1000,
            "items": [{"sku": "NOPE-999", "quantity": 1}],
        })
        assert response.status_code == 400
        assert "unknown sku" in response.json()["detail"].lower()

    def test_create_order_empty_items(self, client):
        """Test that an order with no items returns 400."""
        response = client.post("/api/restocking-orders", json={"budget": 1000, "items": []})
        assert response.status_code == 400

    def test_create_order_over_budget(self, client):
        """Test that an order costing more than the budget returns 400 and is not saved."""
        forecast = client.get("/api/demand").json()[0]
        response = client.post("/api/restocking-orders", json={
            "budget": 1,
            "items": [{"sku": forecast["item_sku"], "quantity": 100}],
        })
        assert response.status_code == 400
        assert "exceeds budget" in response.json()["detail"].lower()
        assert client.get("/api/restocking-orders").json() == []

    def test_create_order_zero_quantity_rejected(self, client):
        """Test that a zero quantity fails validation."""
        forecast = client.get("/api/demand").json()[0]
        response = client.post("/api/restocking-orders", json={
            "budget": 1000,
            "items": [{"sku": forecast["item_sku"], "quantity": 0}],
        })
        assert response.status_code == 422

    def test_create_order_duplicate_sku_rejected(self, client):
        """Test that the same SKU twice in one order returns 400."""
        sku = client.get("/api/demand").json()[0]["item_sku"]
        response = client.post("/api/restocking-orders", json={
            "budget": 100000,
            "items": [{"sku": sku, "quantity": 1}, {"sku": sku, "quantity": 2}],
        })
        assert response.status_code == 400
        assert "duplicate sku" in response.json()["detail"].lower()

    def test_create_order_quantity_above_forecast_rejected(self, client):
        """Test that ordering more than the forecasted demand returns 400."""
        forecast = client.get("/api/demand").json()[0]
        response = client.post("/api/restocking-orders", json={
            "budget": 10_000_000,
            "items": [{"sku": forecast["item_sku"], "quantity": forecast["forecasted_demand"] + 1}],
        })
        assert response.status_code == 400
        assert "exceeds forecasted demand" in response.json()["detail"].lower()

    def test_order_at_exact_recommended_budget_accepted(self, client):
        """Test that an order filling the budget exactly, as recommended, is accepted."""
        for budget in (1000, 1234.56, 9999.99):
            rec = get_recommendations(client, budget)
            response = client.post("/api/restocking-orders", json={
                "budget": budget,
                "items": [{"sku": i["sku"], "quantity": i["recommended_quantity"]} for i in rec["items"]],
            })
            assert response.status_code == 201


class TestRestockInputValidation:
    """Non-finite budgets must be rejected, not crash the server."""

    @pytest.mark.parametrize("budget", ["nan", "inf", "-inf"])
    def test_recommendations_non_finite_budget(self, client, budget):
        """Test that NaN and infinite budgets return 422 instead of 500."""
        response = client.get(f"/api/restocking/recommendations?budget={budget}")
        assert response.status_code == 422
