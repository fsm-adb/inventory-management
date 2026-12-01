# Vue 3 performance patterns: what to look for and when it matters

Each pattern has a **when it matters** note. Vue 3 is fast by default; a pattern is only worth reporting when the conditions apply in the code you're looking at.

## Contents
1. Render-time work in templates
2. Computed vs. watch vs. method
3. List rendering
4. Reactivity overhead
5. Component boundaries and re-render scope
6. Bundle size and lazy loading
7. Correctness hazards that look like perf

---

## 1. Render-time work in templates

Every expression in a template re-runs whenever the component re-renders. Methods are not cached; computed properties are.

- **Expensive calls in templates.** `v-for="x in getItemsByType('a').slice(0,5)"` or `{{ getTotal() }}` where the function filters/sorts/reduces an array. Fix: a computed (or a computed map keyed by the argument, e.g. `forecastsByTrend = computed(() => groupBy(forecasts, 'trend'))` then `forecastsByTrend.value.increasing`).
  - *When it matters:* the function iterates over data, it's called several times per render, or it's inside a `v-for` (cost × rows). The same function called once with a bigger dataset may also matter.
- **Cheap calls are fine.** `formatDate(row.date)`, `t('key')`, `translateCategory(c)`, a class lookup from a map: these are O(1) and turning them into computeds adds complexity for nothing. Don't report them as performance issues. (They may still be a *reuse* finding if duplicated across files.)
- **Same call repeated with the same args** (`getStockStatus(item)` twice in one template). Minor; a computed or a single derived field is cleaner. Low impact unless inside a big loop.

## 2. Computed vs. watch vs. method

- **Watcher that sets derived state** (`watch(a, () => { b.value = f(a.value) })`). Should be `const b = computed(() => f(a.value))`: fewer moving parts, no stale-state bugs, no extra render. Medium impact for correctness/clarity, low for speed.
- **Watcher that refetches on filter change** is legitimate. But check for: several watchers firing the same fetch (double requests), missing debounce on text inputs, and no handling of out-of-order responses (stale data from a slower earlier request).
- **`deep: true`** on large objects/arrays traverses everything on every change. Prefer watching a getter for the specific fields: `watch(() => filters.value.warehouse, ...)`. *When it matters:* large or frequently mutated objects.
- **Giant computeds** that compute several unrelated things. Every dependency change recomputes everything. Split into smaller computeds so each recomputes only when its own inputs change. *When it matters:* the computed iterates big data or is depended on by many template parts.

## 3. List rendering

- **Index keys** (`:key="index"`) break element reuse when items are inserted, removed or reordered, and cause state (inputs, transitions) to stick to the wrong row. Use a stable ID. This is also a project rule.
- **`v-if` with `v-for` on the same element.** In Vue 3, `v-if` has higher priority, so it can't access the loop variable, and it's unclear. Filter in a computed.
- **Long lists** (hundreds+ rows) with rich rows: consider pagination or virtual scrolling. *When it matters:* only when the data really is that large. Check the mock data size in `server/data/` before recommending.
- **Static subtrees inside lists** can use `v-memo` for very large lists where most rows don't change. Rarely needed here; mention only with evidence.

## 4. Reactivity overhead

- **Large datasets in `ref()`/`reactive()`** get deep proxies. If the data is replaced wholesale (e.g. fresh API response) and never mutated in place, `shallowRef` avoids proxying every nested object. *When it matters:* thousands of objects, or objects with deep nesting.
- **Static lookup tables/config** (category lists, color maps, chart constants) declared inside `setup()` as `ref`/`reactive` don't need reactivity at all. Move them to a module-level `const` (outside the component), which also stops them being re-created per instance.
- **Copying reactive data** with `JSON.parse(JSON.stringify(x))` on every change is expensive and loses Dates. Often the copy isn't needed; otherwise `structuredClone(toRaw(x))`.

## 5. Component boundaries and re-render scope

A component re-renders when any reactive state its render function reads changes. One huge component means any change re-renders the whole tree.

- **Monolithic views** (e.g. 1000+ line files with many independent sections): splitting into child components (one per card/chart/section) limits re-render scope and makes each piece testable. Pass only the props each child needs. Impact is mostly maintainability; the perf gain is real when sections update independently.
- **Props that are new objects every render** (`:options="{ a: 1 }"`, `:items="list.filter(...)"`) force the child to update every time. Hoist to a constant or computed.
- **Prop drilling** through several levels: consider `provide/inject` or a composable with shared state. Reuse/maintainability finding, not perf.

## 6. Bundle size and lazy loading

- **Eager route components.** `import Dashboard from './views/Dashboard.vue'` + `component: Dashboard` puts every view in the initial bundle. Use `component: () => import('./views/Dashboard.vue')`. Vite then code-splits per route. *When it matters:* almost always worth doing for non-landing routes; low effort, high payoff as the app grows. Keep the landing route eager if first paint matters most.
- **Conditionally shown heavy components** (modals, drawers, charts behind a tab): `defineAsyncComponent(() => import('./X.vue'))` loads them on first open. *When it matters:* the component is large or pulls in heavy dependencies. A 300-line modal with no deps is a small gain: label Low-Medium.
- **Heavy libraries** imported whole (`import _ from 'lodash'`, full chart libs): import specific functions or lazy-load.
- **`v-if` vs `v-show`:** `v-show` for things toggled often (keeps DOM), `v-if` for things rarely shown (skips render cost). Report only clear mismatches.

## 7. Correctness hazards that look like perf

Report these as **Correctness** category; they're often higher priority than perf.

- **In-place `.sort()`/`.reverse()` inside a computed** on a reactive array mutates the source, triggering other dependents and possibly render loops. Fix: `[...arr].sort(...)` or `arr.toSorted(...)`.
- **Mutating props** directly.
- **Unvalidated dates** (`new Date(x).getMonth()` on bad input gives `NaN`): project rule says validate first.
- **Event listeners / intervals** added in `onMounted` without cleanup in `onUnmounted`: leaks on route changes.
