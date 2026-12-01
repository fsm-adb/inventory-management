# Restocking Tab: Design and Implementation Plan

**Status:** Implemented, including the follow-up fixes from code review.

## Context
The Restocking tab turns the demand forecast into a purchase decision. A user sets a budget, sees which forecast items to restock within it, adjusts the picks, and places an order. Submitted orders appear in the Orders tab with their delivery lead time.

The forecast data had no prices for most items: 8 of the 9 records in `server/data/demand_forecasts.json` had no unit cost, and only PSU-501 matched an inventory SKU. A budget can't be applied without costs, so the feature adds cost and lead-time fields to the forecast data. These values are demo data.

### Decisions

| Topic | Decision |
|---|---|
| Pricing | Add `unit_cost` and `lead_time_days` to every forecast record |
| Storage | Backend, in memory. Orders reset when the server restarts, like the rest of the demo data |
| Recommendations | Picked automatically within the budget. The user can then uncheck items or edit quantities |
| Lead time | Each item has a fixed lead time. An order's lead time is its longest item lead time, because items ship together |
| Separation | Restocking orders are kept apart from customer `orders`, so they don't skew dashboard revenue or reports |

## Backend (`server/`)

### Data: `server/data/demand_forecasts.json`

| SKU | unit_cost | lead_time_days |
|---|---|---|
| WDG-001 | 12.50 | 7 |
| BRG-102 | 34.00 | 10 |
| GSK-203 | 4.75 | 5 |
| MTR-304 | 289.00 | 21 |
| FLT-405 | 8.20 | 5 |
| VLV-506 | 46.00 | 14 |
| PSU-501 | 18.99 (matches inventory) | 7 |
| SNR-420 | 27.50 | 10 |
| CTL-330 | 112.00 | 14 |

The `DemandForecast` model in `server/main.py` gains the same two fields. `server/mock_data.py` holds submitted orders in a module-level `restocking_orders` list, which starts empty.

### Models: `server/main.py`
- `RestockRecommendation` and `RestockRecommendationsResponse` describe the recommendations endpoint's response.
- `RestockOrderItem` has `sku` and a `quantity` that must be greater than 0.
- `CreateRestockOrderRequest` has a `budget` (zero or more, finite) and `items`.
- `RestockOrderLine` and `RestockOrder` describe a submitted order. Order numbers run `RST-0001`, `RST-0002` and so on, and the status is `Submitted`.

### `GET /api/restocking/recommendations?budget=<float>`
- **Quantity:** each candidate's quantity is its `forecasted_demand`, enough to cover the next 30 days.
- **Ranking:** by trend first (increasing, then stable, then decreasing), then by demand gap (`forecasted - current`) from largest to smallest. The logic lives in `rank_forecasts_for_restock()`.
- **Filling the budget:** items are taken in ranked order at full quantity while they fit. An item that doesn't fully fit gets as many units as the remaining budget allows, and a cheaper, lower-ranked item can still use whatever is left.
- **Integer cents:** all money math uses whole cents, so rounding can never push the recommended total over the budget and get the order rejected.
- **Edge cases:** items that round to zero cents are skipped. A negative budget returns 400, and a NaN or infinite budget returns 422.
- **Response:** `{ max_budget, budget, total_cost, items }`. `max_budget` is the cost of every item at full quantity, and the frontend uses it as the slider maximum.

### `POST /api/restocking-orders`
- **Pricing:** the server prices every line from its own forecast data and ignores any cost sent by the client.
- **Rejected with 400:**
  - an empty item list
  - an unknown SKU
  - the same SKU twice in one order
  - a quantity above the item's forecasted demand
  - a total over the budget
- **Budget check:** done in integer cents, matching the recommender, so an order that fills the budget exactly is accepted.
- **Lead time:** the longest item `lead_time_days`. `expected_delivery` is today plus that many days, in `YYYY-MM-DD` form.
- **Response:** 201 with the created order.

### `GET /api/restocking-orders`
Returns submitted orders, newest first.

## Frontend (`client/`)
Per `CLAUDE.md`, the vue-expert subagent built the `.vue` files.

### API client: `client/src/api.js`
Adds `getRestockRecommendations(budget)`, `createRestockOrder({ budget, items })` and `getRestockOrders()`.

### Restocking view: `client/src/views/Restocking.vue`
- **Budget controls:** a range slider and a synced number input.
  - The budget starts at 50% of `max_budget`, rounded to 100.
  - The slider steps by 100 and its maximum is rounded up, so it can still reach the true `max_budget`.
  - The number input re-syncs when the user types a value above the maximum or clears it.
- **Fetching:** budget changes re-fetch after a 300 ms debounce. A request counter drops stale responses.
- **Table:** checkbox, item, trend badge, current and forecast demand, unit cost, editable quantity (1 up to the forecast), line total and lead time.
  - Rows are keyed by `sku`.
  - Each budget change replaces the user's unchecks and quantity edits with the new recommendations. This is intentional.
- **Summary:** selected total, remaining budget, item count and longest lead time. The total turns red if it goes over budget.
- **Place Order:** disabled when nothing is selected, the total is over budget, a quantity is invalid, a budget change is pending, a refresh is in flight, or a submit is in progress.
  - On success it shows the order number and expected delivery, with a link to the Orders tab.
  - On failure it shows the server's error detail.
- **Errors:** a failure on the initial load shows a page-level error. A failure on a later refresh shows an inline banner with a Retry button and leaves the rest of the page in place.
- **Filters:** the page ignores the global FilterBar, because forecasts have no warehouse or category.

### Orders view: `client/src/views/Orders.vue`
- **Loading:** restocking orders load alongside customer orders. If the restocking request fails, the list falls back to empty and the main table still loads.
- **Submitted Orders card:** sits above All Orders and appears only when there are submitted orders. Columns: order number, items, status, submitted date, lead time, expected delivery and total. The global filters don't affect it.
- **Dates:** `formatDate` parses date-only strings (`YYYY-MM-DD`) as local dates. Parsing them as UTC midnight would show the previous day in timezones behind UTC.

### Routing, navigation and i18n
- **Route:** `client/src/main.js` adds the `/restocking` route.
- **Nav link:** `client/src/App.vue` adds a nav link after Demand Forecast.
- **Translations:** `client/src/locales/en.js` and `ja.js` add the following keys:
  - `nav.restocking`
  - the `restocking.*` block
  - `orders.submittedOrders`, `orders.submittedNote`, `orders.leadTime`, `orders.submittedDate` and `orders.daysCount`
  - `status.submitted`
  - `common.retry`

## Tests: `tests/backend/test_restocking.py`
An autouse fixture clears `restocking_orders` between tests. The tests cover:
- **Forecast fields:** forecasts include positive `unit_cost` and `lead_time_days` values.
- **Recommendations:**
  - the response structure
  - a zero budget returns nothing, and `max_budget` covers every item at full quantity
  - the `max_budget` calculation
  - ranking order and priority numbers
  - the partial-quantity case
  - the total never exceeds the budget, across several budgets
- **Orders:**
  - successful creation, with the right total, lead time and delivery date
  - server-side pricing
  - newest-first listing
  - rejections for an unknown SKU, empty items, an over-budget total, zero quantity, a duplicate SKU and a quantity above forecast
  - an order that fills the budget exactly is accepted
- **Input validation:** NaN and infinite budgets return 422.

## Known limitations
- **Concurrent orders:** order numbers come from the list length, so two orders submitted at the same moment could get the same number. That's acceptable for a single-user demo.
- **Currency:** Japanese mode shows ¥ in front of unconverted USD amounts, matching the existing Orders page. Converting properly would also mean converting the budget sent to the server.
- **Persistence:** submitted orders don't survive a server restart.

## Verification
1. **Backend tests:** from `tests/`, run `uv run pytest backend -v`. If you don't have `uv`, run pytest from a virtualenv that has `server/requirements.txt`, `pytest` and `httpx` installed.
2. **API docs:** start the backend and check `http://localhost:8001/docs` for the three restocking endpoints.
3. **Browser check:** at `http://localhost:3000/restocking`, confirm that:
   - the slider changes the recommendations and the total stays within the budget
   - unchecking a row and editing a quantity update the summary
   - Place Order is disabled while the budget is changing
   - Place Order returns an order number
   - the order appears under Submitted Orders on `/orders` with the right lead time and expected delivery
   - Japanese mode shows the translated labels
