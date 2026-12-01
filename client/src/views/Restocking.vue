<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else>
      <div v-if="orderResult" class="banner banner-success" role="status">
        <span>{{ t('restocking.orderPlaced', { orderNumber: orderResult.order_number, date: formatDate(orderResult.expected_delivery) }) }}</span>
        <router-link to="/orders" class="banner-link">{{ t('restocking.viewOrders') }}</router-link>
      </div>
      <div v-if="submitError" class="banner banner-error" role="alert">
        {{ t('restocking.orderFailed') }}<span v-if="submitError.detail">: {{ submitError.detail }}</span>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.budget') }}</h3>
        </div>
        <div class="budget-controls">
          <input
            v-model.number="budget"
            type="range"
            class="budget-slider"
            min="0"
            :max="sliderMax"
            step="100"
            :aria-label="t('restocking.budget')"
          />
          <div class="budget-input-wrap">
            <span class="currency-prefix">{{ currencySymbol }}</span>
            <input
              :value="budget"
              type="number"
              class="budget-number"
              min="0"
              :max="maxBudget"
              step="100"
              :aria-label="t('restocking.budget')"
              @input="onBudgetInput"
            />
          </div>
        </div>
        <p class="hint">
          <span>{{ t('restocking.budgetHint') }}</span>
          <span class="hint-max">{{ t('restocking.maxBudget') }}: {{ currencySymbol }}{{ formatMoney(maxBudget) }}</span>
        </p>
      </div>

      <div class="stats-grid">
        <div class="stat-card" :class="isOverBudget ? 'danger' : 'info'">
          <div class="stat-label">{{ t('restocking.selectedTotal') }}</div>
          <div class="stat-value">{{ currencySymbol }}{{ formatMoney(selectedTotal) }}</div>
          <div v-if="isOverBudget" class="over-budget">{{ t('restocking.overBudget') }}</div>
        </div>
        <div class="stat-card" :class="remaining < 0 ? 'danger' : 'success'">
          <div class="stat-label">{{ t('restocking.remaining') }}</div>
          <div class="stat-value">{{ currencySymbol }}{{ formatMoney(remaining) }}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.itemsSelected') }}</div>
          <div class="stat-value">{{ selectedCount }}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.longestLeadTime') }}</div>
          <div class="stat-value">{{ selectedCount ? t('orders.daysCount', { count: longestLeadTime }) : '-' }}</div>
        </div>
      </div>

      <div class="card">
        <div class="card-header card-header-actions">
          <h3 class="card-title">{{ t('restocking.recommendations') }} ({{ rows.length }})</h3>
          <button class="place-order-btn" :disabled="!canSubmit" @click="placeOrder">
            {{ submitting ? t('restocking.placing') : t('restocking.placeOrder') }}
          </button>
        </div>

        <div v-if="refreshError" class="banner banner-error" role="alert">
          <span>{{ refreshError }}</span>
          <button class="retry-btn" @click="retryRefresh">{{ t('common.retry') }}</button>
        </div>

        <div v-if="rows.length === 0" class="empty">{{ t('restocking.noRecommendations') }}</div>
        <div v-else class="table-container" :class="{ refreshing }">
          <table class="restock-table">
            <thead>
              <tr>
                <th class="col-select">{{ t('restocking.table.select') }}</th>
                <th>{{ t('restocking.table.item') }}</th>
                <th>{{ t('restocking.table.trend') }}</th>
                <th class="num">{{ t('restocking.table.demand') }}</th>
                <th class="num">{{ t('restocking.table.unitCost') }}</th>
                <th class="col-qty">{{ t('restocking.table.quantity') }}</th>
                <th class="num">{{ t('restocking.table.lineTotal') }}</th>
                <th class="num">{{ t('restocking.table.leadTime') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in rows" :key="row.sku" :class="{ unselected: !row.selected }">
                <td class="col-select">
                  <input v-model="row.selected" type="checkbox" :aria-label="row.name" />
                </td>
                <td>
                  <div class="item-name">{{ translateProductName(row.name) }}</div>
                  <div class="item-sku">{{ row.sku }}</div>
                </td>
                <td>
                  <span :class="['badge', row.trend]">{{ t(`trends.${row.trend}`) }}</span>
                </td>
                <td class="num">{{ row.current_demand }} / {{ row.forecasted_demand }}</td>
                <td class="num">{{ currencySymbol }}{{ formatMoney(row.unit_cost) }}</td>
                <td class="col-qty">
                  <input
                    v-model.number="row.quantity"
                    type="number"
                    class="qty-input"
                    :class="{ invalid: !isQuantityValid(row) }"
                    min="1"
                    :max="row.forecasted_demand"
                    step="1"
                    :aria-label="t('restocking.table.quantity')"
                  />
                </td>
                <td class="num">
                  <strong>{{ currencySymbol }}{{ formatMoney(lineTotal(row)) }}</strong>
                </td>
                <td class="num">{{ t('orders.daysCount', { count: row.lead_time_days }) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'

const DEBOUNCE_MS = 300

export default {
  name: 'Restocking',
  setup() {
    const { t, currentCurrency, currentLocale, translateProductName } = useI18n()

    const currencySymbol = computed(() => {
      return currentCurrency.value === 'JPY' ? '¥' : '$'
    })

    const loading = ref(true)
    const refreshing = ref(false)
    // error: initial load failure only (replaces the page). refreshError: later failures, shown inline.
    const error = ref(null)
    const refreshError = ref(null)
    // True while a debounced budget change is waiting to fetch
    const pending = ref(false)
    const maxBudget = ref(0)
    const budget = ref(0)
    const recommendations = ref([])
    // Local editable state per recommendation: { ...item, selected, quantity }
    const rows = ref([])
    const submitting = ref(false)
    const orderResult = ref(null)
    const submitError = ref(null)

    let debounceTimer = null
    let requestId = 0
    let lastFetchedBudget = null

    const formatMoney = (value) => {
      const n = Number(value)
      return (Number.isFinite(n) ? n : 0).toLocaleString(currentLocale.value === 'ja' ? 'ja-JP' : 'en-US', {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
      })
    }

    const formatDate = (dateString) => {
      const date = new Date(`${dateString}T00:00:00`)
      if (isNaN(date.getTime())) return dateString
      return date.toLocaleDateString(currentLocale.value === 'ja' ? 'ja-JP' : 'en-US', {
        year: 'numeric',
        month: 'short',
        day: 'numeric'
      })
    }

    // The slider uses step 100, so its max is rounded up to a multiple of 100;
    // the budget itself is clamped to maxBudget.
    const sliderMax = computed(() => Math.ceil(maxBudget.value / 100) * 100)

    // Intentional: new recommendations replace the old set, so manual unchecks
    // and quantity edits are reset whenever the budget changes.
    const applyRecommendations = (data) => {
      recommendations.value = data.items
      rows.value = data.items.map(item => ({
        ...item,
        selected: true,
        quantity: item.recommended_quantity
      }))
    }

    const fetchRecommendations = async (value) => {
      // Stale-response guard: only the most recent request may update state,
      // so a slow earlier response can't overwrite a newer one.
      const id = ++requestId
      lastFetchedBudget = value
      refreshing.value = true
      try {
        const data = await api.getRestockRecommendations(value)
        if (id !== requestId) return
        maxBudget.value = data.max_budget
        applyRecommendations(data)
        refreshError.value = null
      } catch (err) {
        if (id !== requestId) return
        // Allow retrying the same budget (the watcher skips an already-fetched value)
        lastFetchedBudget = null
        refreshError.value = 'Failed to load recommendations: ' + err.message
      } finally {
        if (id === requestId) refreshing.value = false
      }
    }

    const initialize = async () => {
      try {
        const data = await api.getRestockRecommendations(0)
        maxBudget.value = data.max_budget
        budget.value = Math.round((data.max_budget * 0.5) / 100) * 100
        await fetchRecommendations(budget.value)
      } catch (err) {
        error.value = 'Failed to load recommendations: ' + err.message
      } finally {
        loading.value = false
      }
    }

    const retryRefresh = () => fetchRecommendations(budget.value)

    watch(budget, (value) => {
      clearTimeout(debounceTimer)
      pending.value = false
      if (!Number.isFinite(value) || value < 0) return
      if (value > maxBudget.value) {
        // Slider max is rounded up past maxBudget; clamp (re-triggers this watcher)
        budget.value = maxBudget.value
        return
      }
      if (value === lastFetchedBudget) return
      pending.value = true
      debounceTimer = setTimeout(() => {
        pending.value = false
        fetchRecommendations(value)
      }, DEBOUNCE_MS)
    })

    const onBudgetInput = (event) => {
      const raw = event.target.value
      const n = Number(raw)
      if (raw !== '' && Number.isFinite(n)) {
        budget.value = Math.min(Math.max(n, 0), maxBudget.value)
      }
      // Resync the one-way bound input when the value was clamped or ignored
      event.target.value = budget.value
    }

    const isQuantityValid = (row) => {
      const q = row.quantity
      return Number.isInteger(q) && q >= 1 && q <= row.forecasted_demand
    }

    const lineTotal = (row) => {
      const q = Number(row.quantity)
      return Number.isFinite(q) ? q * row.unit_cost : 0
    }

    const selectedRows = computed(() => rows.value.filter(r => r.selected))
    const selectedCount = computed(() => selectedRows.value.length)
    const selectedTotal = computed(() => {
      const total = selectedRows.value.reduce((sum, r) => sum + lineTotal(r), 0)
      return Math.round(total * 100) / 100
    })
    const remaining = computed(() => Math.round((budget.value - selectedTotal.value) * 100) / 100)
    const isOverBudget = computed(() => selectedTotal.value > budget.value)
    const longestLeadTime = computed(() =>
      selectedRows.value.reduce((max, r) => Math.max(max, r.lead_time_days), 0)
    )
    const hasInvalidQuantity = computed(() => selectedRows.value.some(r => !isQuantityValid(r)))
    const canSubmit = computed(() =>
      selectedCount.value > 0 &&
      !isOverBudget.value &&
      !hasInvalidQuantity.value &&
      !submitting.value &&
      !pending.value &&
      !refreshing.value
    )

    const placeOrder = async () => {
      if (!canSubmit.value) return
      submitting.value = true
      orderResult.value = null
      submitError.value = null
      try {
        const result = await api.createRestockOrder({
          budget: budget.value,
          items: selectedRows.value.map(r => ({ sku: r.sku, quantity: r.quantity }))
        })
        orderResult.value = result
        // Cancel any pending debounced fetch; we refresh immediately below
        clearTimeout(debounceTimer)
        pending.value = false
        await fetchRecommendations(budget.value)
      } catch (err) {
        const detail = err.response?.data?.detail
        submitError.value = { detail: typeof detail === 'string' ? detail : null }
      } finally {
        submitting.value = false
      }
    }

    onMounted(initialize)
    onBeforeUnmount(() => clearTimeout(debounceTimer))

    return {
      t,
      currencySymbol,
      loading,
      refreshing,
      error,
      refreshError,
      retryRefresh,
      sliderMax,
      maxBudget,
      budget,
      rows,
      submitting,
      orderResult,
      submitError,
      selectedCount,
      selectedTotal,
      remaining,
      isOverBudget,
      longestLeadTime,
      canSubmit,
      formatMoney,
      formatDate,
      onBudgetInput,
      isQuantityValid,
      lineTotal,
      placeOrder,
      translateProductName
    }
  }
}
</script>

<style scoped>
.budget-controls {
  display: flex;
  align-items: center;
  gap: var(--space-5);
  padding: var(--space-2) 0;
  flex-wrap: wrap;
}

.budget-slider {
  flex: 1 1 240px;
  min-width: 0;
  accent-color: #3b82f6;
}

.budget-input-wrap {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  color: var(--color-text-muted);
  font-weight: 600;
}

.budget-number {
  width: 9rem;
  padding: var(--space-2) 0.625rem;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  font-size: var(--text-md);
  color: var(--color-text);
}

.hint {
  margin: var(--space-3) 0 0;
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}

.hint-max {
  margin-left: var(--space-4);
  font-weight: 600;
}

.stat-card.danger .stat-value {
  color: #dc2626;
}

.over-budget {
  margin-top: 0.375rem;
  font-size: var(--text-sm);
  font-weight: 600;
  color: #dc2626;
}

.card-header-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  flex-wrap: wrap;
}

.place-order-btn {
  background: var(--color-text);
  color: white;
  border: none;
  border-radius: var(--radius-sm);
  padding: 0.625rem var(--space-5);
  font-size: var(--text-base);
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.15s ease;
}

.place-order-btn:hover:not(:disabled) {
  background: #1e293b;
}

.place-order-btn:disabled {
  background: var(--color-border-strong);
  cursor: not-allowed;
}

.banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  flex-wrap: wrap;
  padding: 0.875rem var(--space-4);
  border-radius: var(--radius-md);
  margin-bottom: var(--space-5);
  font-size: var(--text-md);
}

.banner-success {
  background: #f0fdf4;
  border: 1px solid #bbf7d0;
  color: #166534;
}

.banner-error {
  background: #fef2f2;
  border: 1px solid #fecaca;
  color: #991b1b;
}

.banner-link {
  color: #166534;
  font-weight: 600;
  text-decoration: underline;
}

.retry-btn {
  background: var(--color-surface);
  color: #991b1b;
  border: 1px solid #fecaca;
  border-radius: var(--radius-sm);
  padding: 0.375rem 0.875rem;
  font-size: var(--text-sm);
  font-weight: 600;
  cursor: pointer;
}

.empty {
  padding: var(--space-8);
  text-align: center;
  color: var(--color-text-muted);
}

.table-container {
  overflow-x: auto;
  transition: opacity 0.15s ease;
}

.table-container.refreshing {
  opacity: 0.6;
}

.restock-table {
  width: 100%;
  min-width: 760px;
}

.restock-table .num {
  text-align: right;
  white-space: nowrap;
}

.col-select {
  width: 64px;
  text-align: center;
}

.col-qty {
  width: 110px;
}

.qty-input {
  width: 90px;
  padding: 0.375rem var(--space-2);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  font-size: var(--text-base);
  color: var(--color-text);
}

.qty-input.invalid {
  border-color: #dc2626;
  background: #fef2f2;
}

tr.unselected td {
  color: #94a3b8;
}

.item-name {
  font-weight: 500;
  color: var(--color-text);
}

.item-sku {
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}

@media (max-width: 640px) {
  .budget-number {
    width: 7rem;
  }
}
</style>
