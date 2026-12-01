"""
Tests for reports API endpoints.
"""
import pytest


class TestReportsEndpoints:
    """Test suite for reports-related endpoints."""

    def test_get_quarterly_reports(self, client):
        """Test getting quarterly reports."""
        response = client.get("/api/reports/quarterly")
        assert response.status_code == 200

        data = response.json()
        assert isinstance(data, list)
        assert len(data) > 0

        for q in data:
            for field in ["quarter", "total_orders", "total_revenue",
                          "delivered_orders", "avg_order_value", "fulfillment_rate"]:
                assert field in q, f"Missing field: {field}"
            assert isinstance(q["total_orders"], int)
            assert isinstance(q["total_revenue"], (int, float))
            assert 0 <= q["fulfillment_rate"] <= 100

    def test_quarterly_reports_sorted(self, client):
        """Test that quarters are returned in chronological order."""
        data = client.get("/api/reports/quarterly").json()
        keys = [(q["quarter"][3:], q["quarter"][:2]) for q in data]
        assert keys == sorted(keys)

    def test_get_monthly_trends(self, client):
        """Test getting monthly trends."""
        response = client.get("/api/reports/monthly-trends")
        assert response.status_code == 200

        data = response.json()
        assert isinstance(data, list)
        assert len(data) > 0

        for m in data:
            for field in ["month", "order_count", "revenue", "delivered_count"]:
                assert field in m, f"Missing field: {field}"
            assert isinstance(m["order_count"], int)
            assert isinstance(m["revenue"], (int, float))

        months = [m["month"] for m in data]
        assert months == sorted(months)

    def test_monthly_trends_match_orders(self, client):
        """Test that monthly totals match the raw orders data."""
        orders = client.get("/api/orders").json()
        trends = client.get("/api/reports/monthly-trends").json()

        assert sum(m["order_count"] for m in trends) == len(orders)
        assert abs(sum(m["revenue"] for m in trends)
                   - sum(o["total_value"] for o in orders)) < 1

    def test_quarterly_totals_match_monthly(self, client):
        """Test that quarterly and monthly reports agree on totals."""
        quarterly = client.get("/api/reports/quarterly").json()
        monthly = client.get("/api/reports/monthly-trends").json()

        assert sum(q["total_orders"] for q in quarterly) == sum(m["order_count"] for m in monthly)

    @pytest.mark.parametrize("query", [
        "warehouse=Tokyo",
        "category=Sensors",
        "status=Delivered",
        "month=2025-03",
        "month=Q2-2025",
        "warehouse=London&category=Sensors&status=Shipped",
    ])
    def test_reports_respect_filters(self, client, query):
        """Test that report endpoints apply the same filters as /api/orders."""
        orders = client.get(f"/api/orders?{query}").json()
        monthly = client.get(f"/api/reports/monthly-trends?{query}").json()
        quarterly = client.get(f"/api/reports/quarterly?{query}").json()

        assert sum(m["order_count"] for m in monthly) == len(orders)
        assert sum(q["total_orders"] for q in quarterly) == len(orders)

    def test_monthly_trends_by_month(self, client):
        """Test that a month filter returns only that month."""
        data = client.get("/api/reports/monthly-trends?month=2025-03").json()
        assert [m["month"] for m in data] == ["2025-03"]

    def test_quarterly_by_quarter(self, client):
        """Test that a quarter filter returns only that quarter."""
        data = client.get("/api/reports/quarterly?month=Q2-2025").json()
        assert [q["quarter"] for q in data] == ["Q2-2025"]

    def test_reports_all_filter_values(self, client):
        """Test that 'all' filter values return unfiltered data."""
        unfiltered = client.get("/api/reports/monthly-trends").json()
        all_values = client.get(
            "/api/reports/monthly-trends?warehouse=all&category=all&status=all&month=all"
        ).json()
        assert all_values == unfiltered

    def test_reports_empty_result(self, client):
        """Test that a filter matching nothing returns an empty list."""
        assert client.get("/api/reports/quarterly?warehouse=Nowhere").json() == []
        assert client.get("/api/reports/monthly-trends?warehouse=Nowhere").json() == []
