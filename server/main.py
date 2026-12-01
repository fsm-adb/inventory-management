import math
from datetime import date, timedelta
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from typing import List, Optional
from pydantic import BaseModel, Field
from mock_data import inventory_items, orders, demand_forecasts, backlog_items, spending_summary, monthly_spending, category_spending, recent_transactions, purchase_orders, restocking_orders

app = FastAPI(title="Factory Inventory Management System")

# Quarter mapping for date filtering
QUARTER_MAP = {
    'Q1-2025': ['2025-01', '2025-02', '2025-03'],
    'Q2-2025': ['2025-04', '2025-05', '2025-06'],
    'Q3-2025': ['2025-07', '2025-08', '2025-09'],
    'Q4-2025': ['2025-10', '2025-11', '2025-12']
}

def filter_by_month(items: list, month: Optional[str]) -> list:
    """Filter items by month/quarter based on order_date field"""
    if not month or month == 'all':
        return items

    if month.startswith('Q'):
        # Handle quarters
        if month in QUARTER_MAP:
            months = QUARTER_MAP[month]
            return [item for item in items if any(m in item.get('order_date', '') for m in months)]
    else:
        # Direct month match
        return [item for item in items if month in item.get('order_date', '')]

    return items

def apply_filters(items: list, warehouse: Optional[str] = None, category: Optional[str] = None,
                 status: Optional[str] = None) -> list:
    """Apply common filters to a list of items"""
    filtered = items

    if warehouse and warehouse != 'all':
        filtered = [item for item in filtered if item.get('warehouse') == warehouse]

    if category and category != 'all':
        filtered = [item for item in filtered if item.get('category', '').lower() == category.lower()]

    if status and status != 'all':
        filtered = [item for item in filtered if item.get('status', '').lower() == status.lower()]

    return filtered

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Data models
class InventoryItem(BaseModel):
    id: str
    sku: str
    name: str
    category: str
    warehouse: str
    quantity_on_hand: int
    reorder_point: int
    unit_cost: float
    location: str
    last_updated: str

class Order(BaseModel):
    id: str
    order_number: str
    customer: str
    items: List[dict]
    status: str
    order_date: str
    expected_delivery: str
    total_value: float
    actual_delivery: Optional[str] = None
    warehouse: Optional[str] = None
    category: Optional[str] = None

class DemandForecast(BaseModel):
    id: str
    item_sku: str
    item_name: str
    current_demand: int
    forecasted_demand: int
    trend: str
    period: str
    unit_cost: float
    lead_time_days: int

class BacklogItem(BaseModel):
    id: str
    order_id: str
    item_sku: str
    item_name: str
    quantity_needed: int
    quantity_available: int
    days_delayed: int
    priority: str
    has_purchase_order: Optional[bool] = False

class PurchaseOrder(BaseModel):
    id: str
    backlog_item_id: str
    supplier_name: str
    quantity: int
    unit_cost: float
    expected_delivery_date: str
    status: str
    created_date: str
    notes: Optional[str] = None

class CreatePurchaseOrderRequest(BaseModel):
    backlog_item_id: str
    supplier_name: str
    quantity: int
    unit_cost: float
    expected_delivery_date: str
    notes: Optional[str] = None

class RestockRecommendation(BaseModel):
    sku: str
    name: str
    trend: str
    current_demand: int
    forecasted_demand: int
    unit_cost: float
    lead_time_days: int
    recommended_quantity: int
    line_total: float
    priority: int

class RestockRecommendationsResponse(BaseModel):
    max_budget: float
    budget: float
    total_cost: float
    items: List[RestockRecommendation]

class RestockOrderItem(BaseModel):
    sku: str
    quantity: int = Field(gt=0)

class CreateRestockOrderRequest(BaseModel):
    budget: float = Field(ge=0, allow_inf_nan=False)
    items: List[RestockOrderItem]

class RestockOrderLine(BaseModel):
    sku: str
    name: str
    quantity: int
    unit_cost: float
    line_total: float
    lead_time_days: int

class RestockOrder(BaseModel):
    id: str
    order_number: str
    items: List[RestockOrderLine]
    total_value: float
    budget: float
    status: str
    order_date: str
    lead_time_days: int
    expected_delivery: str

# Lower rank = restock first. Rising demand is the most urgent to cover.
TREND_RANK = {'increasing': 0, 'stable': 1, 'decreasing': 2}

def rank_forecasts_for_restock() -> list:
    """Sort forecasts by restock urgency: trend first, then by how much demand is growing."""
    return sorted(
        demand_forecasts,
        key=lambda f: (
            TREND_RANK.get(f['trend'], len(TREND_RANK)),
            -(f['forecasted_demand'] - f['current_demand']),
        ),
    )

# API endpoints
@app.get("/")
def root():
    return {"message": "Factory Inventory Management System API", "version": "1.0.0"}

@app.get("/api/inventory", response_model=List[InventoryItem])
def get_inventory(
    warehouse: Optional[str] = None,
    category: Optional[str] = None
):
    """Get all inventory items with optional filtering"""
    return apply_filters(inventory_items, warehouse, category)

@app.get("/api/inventory/{item_id}", response_model=InventoryItem)
def get_inventory_item(item_id: str):
    """Get a specific inventory item"""
    item = next((item for item in inventory_items if item["id"] == item_id), None)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    return item

@app.get("/api/orders", response_model=List[Order])
def get_orders(
    warehouse: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    month: Optional[str] = None
):
    """Get all orders with optional filtering"""
    filtered_orders = apply_filters(orders, warehouse, category, status)
    filtered_orders = filter_by_month(filtered_orders, month)
    return filtered_orders

@app.get("/api/orders/{order_id}", response_model=Order)
def get_order(order_id: str):
    """Get a specific order"""
    order = next((order for order in orders if order["id"] == order_id), None)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order

@app.get("/api/demand", response_model=List[DemandForecast])
def get_demand_forecasts():
    """Get demand forecasts"""
    return demand_forecasts

@app.get("/api/backlog", response_model=List[BacklogItem])
def get_backlog():
    """Get backlog items with purchase order status"""
    # Add has_purchase_order flag to each backlog item
    result = []
    for item in backlog_items:
        item_dict = dict(item)
        # Check if this backlog item has a purchase order
        has_po = any(po["backlog_item_id"] == item["id"] for po in purchase_orders)
        item_dict["has_purchase_order"] = has_po
        result.append(item_dict)
    return result

@app.get("/api/dashboard/summary")
def get_dashboard_summary(
    warehouse: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    month: Optional[str] = None
):
    """Get summary statistics for dashboard with optional filtering"""
    # Filter inventory
    filtered_inventory = apply_filters(inventory_items, warehouse, category)

    # Filter orders
    filtered_orders = apply_filters(orders, warehouse, category, status)
    filtered_orders = filter_by_month(filtered_orders, month)

    total_inventory_value = sum(item["quantity_on_hand"] * item["unit_cost"] for item in filtered_inventory)
    low_stock_items = len([item for item in filtered_inventory if item["quantity_on_hand"] <= item["reorder_point"]])
    pending_orders = len([order for order in filtered_orders if order["status"] in ["Processing", "Backordered"]])
    total_backlog_items = len(backlog_items)

    return {
        "total_inventory_value": round(total_inventory_value, 2),
        "low_stock_items": low_stock_items,
        "pending_orders": pending_orders,
        "total_backlog_items": total_backlog_items,
        "total_orders_value": sum(order["total_value"] for order in filtered_orders)
    }

@app.get("/api/spending/summary")
def get_spending_summary():
    """Get spending summary statistics"""
    return spending_summary

@app.get("/api/spending/monthly")
def get_monthly_spending():
    """Get monthly spending breakdown"""
    return monthly_spending

@app.get("/api/spending/categories")
def get_category_spending():
    """Get spending by category"""
    return category_spending

@app.get("/api/spending/transactions")
def get_recent_transactions():
    """Get recent transactions"""
    return recent_transactions

class QuarterlyReport(BaseModel):
    quarter: str
    total_orders: int
    total_revenue: float
    delivered_orders: int
    avg_order_value: float
    fulfillment_rate: float

class MonthlyTrend(BaseModel):
    month: str
    order_count: int
    revenue: float
    delivered_count: int

def get_filtered_report_orders(warehouse, category, status, month) -> list:
    """Apply the global filter bar to orders, same as /api/orders and the dashboard."""
    filtered = apply_filters(orders, warehouse, category, status)
    return filter_by_month(filtered, month)

@app.get("/api/reports/quarterly", response_model=List[QuarterlyReport])
def get_quarterly_reports(
    warehouse: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    month: Optional[str] = None
):
    """Get quarterly performance reports"""
    quarters = {}

    for order in get_filtered_report_orders(warehouse, category, status, month):
        order_date = order.get('order_date', '')
        # Derive the quarter from the date itself (YYYY-MM...) instead of hardcoding
        # 2025 months, so orders from any year are reported rather than silently dropped.
        try:
            year = int(order_date[:4])
            month_num = int(order_date[5:7])
        except ValueError:
            continue
        if not 1 <= month_num <= 12:
            continue
        quarter = f"Q{(month_num - 1) // 3 + 1}-{year}"

        if quarter not in quarters:
            quarters[quarter] = {
                'quarter': quarter,
                'total_orders': 0,
                'total_revenue': 0,
                'delivered_orders': 0,
                'avg_order_value': 0,
                'fulfillment_rate': 0
            }

        quarters[quarter]['total_orders'] += 1
        quarters[quarter]['total_revenue'] += order.get('total_value', 0)
        if order.get('status') == 'Delivered':
            quarters[quarter]['delivered_orders'] += 1

    # Calculate averages and fulfillment rate
    result = []
    for data in quarters.values():
        data['total_revenue'] = round(data['total_revenue'], 2)
        data['avg_order_value'] = round(data['total_revenue'] / data['total_orders'], 2)
        data['fulfillment_rate'] = round((data['delivered_orders'] / data['total_orders']) * 100, 1)
        result.append(data)

    # "Q1-2025" doesn't sort chronologically as a string across years; sort by (year, quarter)
    result.sort(key=lambda x: (x['quarter'][3:], x['quarter'][:2]))
    return result

@app.get("/api/reports/monthly-trends", response_model=List[MonthlyTrend])
def get_monthly_trends(
    warehouse: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    month: Optional[str] = None
):
    """Get month-over-month trends"""
    months = {}

    for order in get_filtered_report_orders(warehouse, category, status, month):
        order_date = order.get('order_date', '')
        if not order_date:
            continue

        # Extract month (format: YYYY-MM-DD)
        order_month = order_date[:7]  # Gets YYYY-MM

        if order_month not in months:
            months[order_month] = {
                'month': order_month,
                'order_count': 0,
                'revenue': 0,
                'delivered_count': 0
            }

        months[order_month]['order_count'] += 1
        months[order_month]['revenue'] += order.get('total_value', 0)
        if order.get('status') == 'Delivered':
            months[order_month]['delivered_count'] += 1

    # Convert to list and sort
    result = list(months.values())
    for data in result:
        data['revenue'] = round(data['revenue'], 2)
    result.sort(key=lambda x: x['month'])
    return result

@app.get("/api/restocking/recommendations", response_model=RestockRecommendationsResponse)
def get_restock_recommendations(budget: float = Query(0, allow_inf_nan=False)):
    """Recommend forecast items to restock within the given budget."""
    if budget < 0:
        raise HTTPException(status_code=400, detail="Budget cannot be negative")

    # The slider's upper bound: the cost of restocking every item to cover its full 30-day forecast.
    max_budget = round(sum(f['forecasted_demand'] * f['unit_cost'] for f in demand_forecasts), 2)

    # Greedy fill in priority order. If an item's full forecast quantity doesn't fit,
    # buy as many units as the remaining budget allows rather than skipping it, so
    # the budget goes to the most urgent items first. Lower-priority items that are
    # cheaper can still be picked up afterwards with whatever is left.
    # Money is tracked in integer cents so float rounding can never push the
    # recommended total over the budget (which the order endpoint would reject).
    remaining_cents = math.floor(round(budget * 100, 6))
    items = []
    for priority, forecast in enumerate(rank_forecasts_for_restock(), start=1):
        unit_cost = forecast['unit_cost']
        unit_cents = round(unit_cost * 100)
        if unit_cents <= 0:
            # A free (or sub-cent) item would divide by zero; it can't be budgeted, so skip it.
            continue
        quantity = min(forecast['forecasted_demand'], remaining_cents // unit_cents)
        if quantity <= 0:
            continue
        remaining_cents -= quantity * unit_cents
        line_total = round(quantity * unit_cents / 100, 2)
        items.append({
            'sku': forecast['item_sku'],
            'name': forecast['item_name'],
            'trend': forecast['trend'],
            'current_demand': forecast['current_demand'],
            'forecasted_demand': forecast['forecasted_demand'],
            'unit_cost': unit_cost,
            'lead_time_days': forecast['lead_time_days'],
            'recommended_quantity': quantity,
            'line_total': line_total,
            'priority': priority,
        })

    return {
        'max_budget': max_budget,
        'budget': budget,
        'total_cost': round(sum(i['line_total'] for i in items), 2),
        'items': items,
    }

@app.get("/api/restocking-orders", response_model=List[RestockOrder])
def get_restock_orders():
    """Get submitted restocking orders, newest first."""
    return list(reversed(restocking_orders))

@app.post("/api/restocking-orders", response_model=RestockOrder, status_code=201)
def create_restock_order(request: CreateRestockOrderRequest):
    """Submit a restocking order. Prices come from the server's forecast data, not the client."""
    if not request.items:
        raise HTTPException(status_code=400, detail="Order must contain at least one item")

    forecasts_by_sku = {f['item_sku']: f for f in demand_forecasts}
    lines = []
    seen_skus = set()
    for item in request.items:
        forecast = forecasts_by_sku.get(item.sku)
        if not forecast:
            raise HTTPException(status_code=400, detail=f"Unknown SKU: {item.sku}")
        if item.sku in seen_skus:
            raise HTTPException(status_code=400, detail=f"Duplicate SKU: {item.sku}")
        seen_skus.add(item.sku)
        # Same cap the UI enforces: restock at most the 30-day forecast for each item.
        if item.quantity > forecast['forecasted_demand']:
            raise HTTPException(
                status_code=400,
                detail=f"Quantity for {item.sku} exceeds forecasted demand of {forecast['forecasted_demand']}",
            )
        lines.append({
            'sku': item.sku,
            'name': forecast['item_name'],
            'quantity': item.quantity,
            'unit_cost': forecast['unit_cost'],
            'line_total': round(item.quantity * forecast['unit_cost'], 2),
            'lead_time_days': forecast['lead_time_days'],
        })

    total = round(sum(line['line_total'] for line in lines), 2)
    # Compare in integer cents, matching the recommendation logic, so a budget the
    # recommender filled exactly is never rejected by float noise.
    if round(total * 100) > math.floor(round(request.budget * 100, 6)):
        raise HTTPException(status_code=400, detail=f"Order total {total:.2f} exceeds budget {request.budget:.2f}")

    # Items ship together, so the order arrives when its slowest item does.
    lead_time = max(line['lead_time_days'] for line in lines)
    today = date.today()
    number = len(restocking_orders) + 1
    order = {
        'id': f"rst-{number}",
        'order_number': f"RST-{number:04d}",
        'items': lines,
        'total_value': total,
        'budget': request.budget,
        'status': 'Submitted',
        'order_date': today.isoformat(),
        'lead_time_days': lead_time,
        'expected_delivery': (today + timedelta(days=lead_time)).isoformat(),
    }
    restocking_orders.append(order)
    return order

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
