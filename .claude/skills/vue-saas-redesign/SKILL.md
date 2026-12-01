---
name: vue-saas-redesign
description: Redesign a Vue 3 app's UI into a modern SaaS-style interface - replace a horizontal top nav bar with a fixed vertical sidebar on the left (with a mobile slide-in drawer), introduce shared design tokens, and make spacing, typography, cards, tables and page headers consistent across every view. Use this whenever someone wants their Vue app to look more modern, professional, polished or "like Linear/Stripe/Vercel", wants to move navigation into a sidebar or side menu, says the top nav is crowded, asks for a layout/app-shell overhaul, or asks to clean up inconsistent spacing or styling across a Vue 3 frontend - even if they don't say "SaaS" or "sidebar".
---

# Vue 3 SaaS Sidebar Redesign

Turn an existing Vue 3 app into a clean, modern SaaS layout: a fixed left sidebar for navigation, a content area with a consistent page rhythm, and one shared set of design tokens that every view uses. The goal is a visual and structural upgrade. Behavior, routes, data flow, and text stay the same.

Why this order matters: most "polish" problems in older Vue apps come from each view inventing its own padding, colors and header styles. If you restyle views one by one without shared tokens first, you get a prettier version of the same inconsistency. So: survey, then tokens, then shell, then sweep views, then verify.

## 1. Survey before touching anything

Find out how the app is put together. Read, don't guess:

- **Project rules**: any `CLAUDE.md` / `AGENTS.md` at the repo root and in the client folder. Follow them. They may name a design palette, forbid emojis, require delegating `.vue` edits to a particular subagent, or forbid new dependencies.
- **Shell**: the root component (usually `App.vue`, sometimes a `layouts/` component) that holds the nav and `<router-view>`.
- **Nav items**: every link in the current nav, its route, its label source (i18n key like `t('nav.orders')` vs. a hardcoded string), and how the active state is computed.
- **Everything else in the header**: logo/brand, language switcher, profile menu, notifications, global filter bars, modals triggered from the header. Each of these needs a new home; losing one is the most common regression.
- **Router**: `router/index.js` or wherever `createRouter` lives (could be `main.js`). Note route paths and names.
- **Styling setup**: where global CSS lives (often a non-scoped `<style>` in `App.vue`, or `src/assets/*.css`), whether CSS variables already exist, whether Tailwind or a UI library is installed (check `package.json`). Work with what's there: if the app uses plain CSS, stay with plain CSS; if it uses Tailwind, use Tailwind utilities and its config.
- **Views and components**: list `views/*.vue` and `components/*.vue`, and skim each for repeated patterns (page headers, cards, stat tiles, tables, badges, buttons) and for hardcoded hex colors and pixel spacing.
- **Tests that depend on markup**: grep tests (Playwright, Vitest, Cypress) for selectors like `.top-nav`, `nav a`, or text matching. If tests target old class names, either keep those classes on the new elements or update the tests, and say which you did.

Write a short inventory for yourself (nav items, header extras, global style location, recurring patterns) before editing.

## 2. Establish design tokens

Put one block of CSS custom properties on `:root` in the global stylesheet. If the project already defines a palette (in CLAUDE.md or existing CSS), map those values into tokens rather than replacing the brand. If there is no palette, use a neutral slate scale with one accent color.

Token groups to define (see `references/patterns.md` for a ready-to-adapt block):

- **Spacing**: a 4px-based scale (`--space-1` = 4px through `--space-12` = 48px). Every margin, padding and gap in the redesign should come from this scale. This one change is what makes the app feel "consistent".
- **Color**: surfaces (app background, sidebar, card), borders, text (primary/secondary/muted), accent, and status colors (success/info/warning/danger, each with a soft background variant for badges).
- **Radius**, **shadow** (keep shadows subtle: borders do most of the separation work in SaaS UIs), **font sizes** and **line heights**, and layout sizes (`--sidebar-width`, `--content-max-width`).

Then replace hardcoded values in the global styles with tokens. Leave chart-specific colors (SVG series fills) alone unless they clash, since they often encode meaning.

## 3. Build the sidebar shell

Replace the top nav with this structure (full markup and CSS in `references/patterns.md`):

```
.app-shell (grid: sidebar | main)
├── aside.sidebar            fixed, full height, own scroll
│   ├── brand                logo/name + optional subtitle
│   ├── nav                  vertical list of router-links, icon + label
│   └── sidebar-footer       relocated header utilities (language, profile)
├── .sidebar-backdrop        mobile only, closes drawer on click
└── .main-area
    ├── .mobile-topbar       mobile only: hamburger + brand
    ├── (global filter bar, if the app has one)
    └── main.main-content    max-width container, consistent padding
        └── router-view
```

Key decisions and why:

- **Flat nav list.** One link per route in the existing order. Don't invent groups or new destinations.
- **Icons.** Each nav item gets a simple inline SVG icon (stroke style, 18-20px, `currentColor`) so it inherits active/hover colors. Use the icon set already in the project if there is one; otherwise inline SVGs. Don't add an icon package unless the project already uses one. No emojis as icons.
- **Active state.** Use vue-router's `router-link-active` / `router-link-exact-active` classes (exact for `/`, otherwise the root link is always active) or keep the app's existing active logic. Style it with a soft accent background plus accent text, and `aria-current="page"` comes free from router-link.
- **Header utilities move to the sidebar footer.** Language switcher, profile menu, etc. go in the footer area of the sidebar. Dropdowns that used to open downward may now need to open upward or to the right; check their positioning CSS and fix it, otherwise they will clip off-screen.
- **Global filter bars stay at the top of the content area**, styled as a toolbar row aligned with the content container, not as a full-width app bar.
- **Labels keep their source.** If a label used `t('nav.x')`, keep that call. If one was hardcoded while the others are translated, keep it as-is but mention it in your summary as an i18n gap rather than silently adding locale keys.
- **Modals and anything teleported** stay where they were in the tree so their state wiring doesn't break.

### Mobile drawer

Below the breakpoint (default 1024px; match an existing breakpoint if the app has one):

- The sidebar is off-canvas (`transform: translateX(-100%)`) and slides in when open. The grid collapses to one column.
- A slim `.mobile-topbar` shows a hamburger button and the brand. The button has `aria-label`, `aria-expanded` and `aria-controls` pointing at the sidebar's id.
- A semi-transparent backdrop covers the content while open; clicking it closes the drawer.
- The drawer also closes on route change (watch `route.path`) and on Escape.
- Lock body scroll while open, and remove the lock on close and on unmount.
- Respect `prefers-reduced-motion` by dropping the slide transition.

Keep drawer state in the shell component (a `ref(false)`); it doesn't need a store.

## 4. Sweep the views for consistency

Go through every view and shared component and bring them onto the tokens and shared patterns. This is where most of the visual improvement comes from, so don't stop after the shell.

- **Page header**: same structure on every page: title (`--text-2xl`, semibold), one-line description in secondary text, optional actions on the right, consistent bottom margin.
- **Cards**: white surface, 1px border, `--radius-lg`, `--space-5`/`--space-6` padding, subtle or no shadow. Card headers use one consistent title size.
- **Stat/KPI tiles**: label (small, secondary), value (large, semibold, tabular numbers), optional delta.
- **Tables**: uppercase or small-caps muted header row, comfortable row height, light row dividers, hover background, numeric columns right-aligned with `font-variant-numeric: tabular-nums`.
- **Badges**: pill shape, soft status background with matching text color.
- **Buttons and inputs**: consistent height, radius, focus ring (`:focus-visible` with the accent color). Never remove focus outlines without a replacement.
- **Grids**: page-level layouts use CSS Grid with token gaps and collapse sensibly at narrow widths.

Prefer moving repeated styles into the global stylesheet as shared classes over copying the same block into every scoped style. Remove styles that the redesign made dead (old `.top-nav`, `.nav-tabs`, etc.) unless tests still depend on them.

Don't change data, API calls, computed logic, props/emits, route paths, or user-facing text. If you notice a real bug while sweeping, note it in the summary instead of fixing it inside a styling change.

## 5. Verify

A redesign isn't done until you've seen it render.

1. Build: run the project's build command (e.g. `npm run build`) and fix any errors.
2. Run the app (the project's dev command; start the backend too if views need data) and check every route at a desktop width (about 1440px) and a mobile width (about 390px). Use the Playwright MCP tools if available, otherwise whatever browser tooling the environment offers. Take screenshots.
3. On each page check: sidebar active state matches the route; nothing overflows horizontally at mobile width; drawer opens, closes on backdrop click, Escape and navigation; profile/language menus open fully on-screen; filters still change the data; modals still open.
4. Check the browser console for new errors or Vue warnings.

## 6. Summarize

Finish with a short report:

- What changed structurally (shell, where each header item went).
- The token set and where it lives.
- Which views/components were restyled.
- Anything you deliberately left alone (chart colors, a component you weren't sure about) and any issues spotted but not fixed (e.g. hardcoded labels missing translations).
- Where the screenshots are, if you took them.
