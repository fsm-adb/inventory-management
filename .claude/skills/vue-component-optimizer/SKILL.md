---
name: vue-component-optimizer
description: Analyze Vue 3 component structure and produce a prioritized Markdown report of performance optimizations and code-reuse opportunities (duplicated markup/CSS/logic to extract into base components, composables or utils; render-cost, reactivity and bundle-size fixes). Use this whenever someone asks to audit, review, analyze, profile or "clean up" Vue components or views; asks why a Vue page is slow, re-renders too much or has a big bundle; asks what could be refactored, deduplicated, extracted into a composable or shared component; mentions components that "look the same" or copy-pasted modals; or wants a tech-debt / refactoring plan for the frontend — even if they don't say "optimize" or "performance". Report only: it recommends changes, it does not edit files.
---

# Vue Component Optimizer

Produce an evidence-backed, prioritized optimization report for Vue 3 components. The value of this report is that every recommendation is **real** (verified in the source, with file:line), **worth doing** (impact stated honestly, including "low"), and **actionable** (a concrete sketch of the change). A short report of five true, high-value findings beats a long list of generic Vue advice.

This skill is report-only. Don't edit `.vue`/`.js` files while running it; the user decides what to apply. (In this repo, applying `.vue` changes later goes through the `vue-expert` subagent per CLAUDE.md, so say that in the report's "Next steps".)

## Workflow

### 1. Scope

Work out what to analyze from the request: one component, a group (e.g. "the modals"), a view and its children, or the whole `client/src`. If the request names a component, include the components it renders and the composables it uses, because reuse and render-cost problems usually span the parent/child boundary. Note which focus the user asked for (performance, reuse, or both); default to both.

### 2. Run the scanner

```bash
node .claude/skills/vue-component-optimizer/scripts/scan-vue.mjs <paths...> --json <scratch>/scan.json
```

Pass directories or individual files. For a single-component request, still pass the sibling directory too (e.g. `client/src/components`) so cross-file duplication is detected, then focus the report on the requested component. Always include the router entry (`client/src/main.js` or `src/router/`) for whole-app audits.

The scanner reports: component sizes and API style, `v-for` key problems, functions called from render expressions (and whether inside a `v-for`), `v-for` over function calls, deep watchers, in-place sorts inside computeds, large reactive literals, duplicated blocks across files (template/script/style), identical inline SVGs, function names defined in several components, local re-implementations of existing utils/composables, eager route imports, and statically imported modals.

**The scanner is a lead generator, not a judge.** It's regex-based and has false positives and blind spots. Treat its output as a list of places to look.

### 3. Verify and judge

Open the source for every lead you intend to report. For each, decide:

- **Is it real?** E.g. a "template function call" to `formatDate(x)` is fine; a call to `getForecastsByTrend('increasing')` that filters and sorts an array on every render is not. A duplicated CSS block in two files may be intentional divergence soon; five identical modal shells are not.
- **How much does it matter here?** Weigh data size (a 10-row list vs. hundreds of orders), how often it re-renders (inside a frequently-updating view vs. a modal opened once), and how many places would benefit from extraction. Read `references/performance.md` for the patterns and when each one actually pays off.
- **What's the fix?** For reuse, pick the right extraction shape: base component with slots, composable, plain util, shared stylesheet, or icon component. Read `references/reuse.md` for how to choose, and check what already exists (`client/src/composables/`, `client/src/utils/`, global styles in `App.vue`) before proposing something new; extending an existing helper beats inventing a parallel one.

Also look past the scanner. Read the largest components and the requested ones directly. Things the scanner can't see: computed properties that do too much or depend on more than they need, watchers that just copy derived state (should be computed), props drilled through several levels, components doing several unrelated jobs, data fetched in many views the same way, and correctness hazards that look like perf issues (mutating props, sorting a reactive array in place).

Drop leads that don't hold up. Don't pad the report with them.

### 4. Prioritize

Score each finding by impact (user-visible speed, bundle size, or lines/places de-duplicated) against effort and risk. Order the report by that, highest value first. Use these labels:

- **High**: measurable user-facing gain or removes substantial duplication (roughly 100+ lines or 3+ copies), low-to-moderate effort.
- **Medium**: real but smaller gain, or high gain with meaningful effort/risk.
- **Low**: hygiene; worth doing when touching the file anyway.

Be honest when the app is small: if a "performance" issue won't be noticeable at current data sizes, say so and label it Low, or frame it as scalability.

### 5. Write the report

Save it as a Markdown file: the path the user gives, otherwise `vue-optimization-report.md` at the repo root. Don't commit it (the repo is public; let the user decide). Then give a short summary in chat: the top 3 findings and the file path.

Use this structure:

```markdown
# Vue Component Optimization Report

**Scope:** <what was analyzed> · **Date:** <YYYY-MM-DD> · **Focus:** <performance / reuse / both>

## Summary
<2–4 sentences: overall health, the biggest opportunities, estimated lines removable.>

| # | Finding | Category | Impact | Effort | Files |
|---|---------|----------|--------|--------|-------|
| 1 | ... | Reuse / Performance / Bundle / Correctness | High | S/M/L | ... |

## Findings

### 1. <Title stating the problem and the fix>
**Category:** ... · **Impact:** High · **Effort:** S
**Where:** [file.vue:12-40](client/src/...#L12-L40), ...

**What's happening:** <the evidence, with a short excerpt if it helps>
**Why it matters:** <concrete consequence in this app>
**Suggested change:** <what to do, with a code sketch of the new component/composable/computed and how a call site changes>

(repeat)

## Not worth changing (optional)
<Scanner leads you checked and deliberately rejected, one line each, so the user knows they were considered.>

## Next steps
<Suggested order of work; note that .vue edits should go through the vue-expert agent; suggest verifying with the app running (/start) and existing tests (/test).>
```

Keep code sketches short and specific to this codebase: use the real prop names, class names and data shapes you saw. Generic textbook snippets aren't useful.

## Project conventions to respect in recommendations

These come from the repo's CLAUDE.md, and recommendations that violate them will be rejected:

- Composition API. Prefer `<script setup>` for new or extracted components; migrating existing `setup()` components is only worth recommending alongside another change, not on its own.
- Raw data in refs, derived data in computed properties. This is the main reactivity rule; findings about watchers or template functions computing derived data are violations of it.
- `v-for` keys must be stable IDs (`sku`, `month`, `id`), never the index.
- Validate dates before `.getMonth()`; a shared date helper should keep that guard.
- Design system: slate/gray palette, custom SVG charts, CSS Grid, no emojis. Extracted components should use the existing CSS variables (`--space-*`, `--text-*`, etc.), not new hard-coded values.
- Comment non-obvious logic in any suggested code.
