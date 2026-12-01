# Patterns: tokens, shell, drawer, icons

Starting points to adapt, not paste blindly. Rename classes to fit the project, swap colors for the project's palette, and translate to Tailwind utilities if the project uses Tailwind.

## Contents
1. Design tokens
2. App shell template
3. Shell script (Composition API)
4. Shell CSS
5. Shared view patterns
6. Inline SVG icons

---

## 1. Design tokens

```css
:root {
  /* Spacing: 4px scale. Use these for every margin, padding and gap. */
  --space-1: 4px;  --space-2: 8px;  --space-3: 12px; --space-4: 16px;
  --space-5: 20px; --space-6: 24px; --space-8: 32px; --space-10: 40px;
  --space-12: 48px;

  /* Surfaces and borders */
  --color-bg: #f8fafc;          /* app background behind content */
  --color-surface: #ffffff;     /* cards, sidebar */
  --color-surface-muted: #f1f5f9; /* hover rows, table header */
  --color-border: #e2e8f0;
  --color-border-strong: #cbd5e1;

  /* Text */
  --color-text: #0f172a;
  --color-text-secondary: #475569;
  --color-text-muted: #64748b;

  /* Accent (one brand color) */
  --color-accent: #2563eb;
  --color-accent-hover: #1d4ed8;
  --color-accent-soft: #eff6ff;

  /* Status: solid + soft background for badges */
  --color-success: #15803d; --color-success-soft: #dcfce7;
  --color-info:    #1d4ed8; --color-info-soft:    #dbeafe;
  --color-warning: #a16207; --color-warning-soft: #fef9c3;
  --color-danger:  #b91c1c; --color-danger-soft:  #fee2e2;

  /* Type */
  --font-sans: 'Inter', system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif;
  --text-xs: 12px; --text-sm: 13px; --text-base: 14px; --text-md: 15px;
  --text-lg: 18px; --text-xl: 20px; --text-2xl: 24px; --text-3xl: 30px;

  /* Shape and depth */
  --radius-sm: 6px; --radius-md: 8px; --radius-lg: 12px; --radius-full: 999px;
  --shadow-sm: 0 1px 2px rgb(15 23 42 / 0.05);
  --shadow-md: 0 4px 12px rgb(15 23 42 / 0.08);
  --focus-ring: 0 0 0 3px rgb(37 99 235 / 0.35);

  /* Layout */
  --sidebar-width: 248px;
  --mobile-topbar-height: 56px;
  --content-max-width: 1440px;
}
```

Only load a web font if the project already does or the user wants one; the system stack looks fine.

## 2. App shell template

```vue
<template>
  <div class="app-shell" :class="{ 'is-drawer-open': drawerOpen }">
    <aside id="app-sidebar" class="sidebar" aria-label="Main navigation">
      <div class="sidebar-brand">
        <span class="brand-mark" aria-hidden="true">F</span>
        <div class="brand-text">
          <span class="brand-name">{{ t('nav.companyName') }}</span>
          <span class="brand-subtitle">{{ t('nav.subtitle') }}</span>
        </div>
      </div>

      <nav class="sidebar-nav">
        <router-link
          v-for="item in navItems"
          :key="item.to"
          :to="item.to"
          class="sidebar-link"
          :class="{ 'is-active': isActive(item.to) }"
        >
          <span class="sidebar-icon" aria-hidden="true" v-html="item.icon"></span>
          <span class="sidebar-label">{{ item.label }}</span>
        </router-link>
      </nav>

      <div class="sidebar-footer">
        <!-- relocated header utilities, e.g. <LanguageSwitcher /> <ProfileMenu /> -->
      </div>
    </aside>

    <div class="sidebar-backdrop" @click="drawerOpen = false" aria-hidden="true"></div>

    <div class="main-area">
      <header class="mobile-topbar">
        <button
          type="button"
          class="icon-button"
          :aria-expanded="drawerOpen"
          aria-controls="app-sidebar"
          aria-label="Open navigation"
          @click="drawerOpen = !drawerOpen"
        >
          <!-- hamburger icon -->
        </button>
        <span class="brand-name">{{ t('nav.companyName') }}</span>
      </header>

      <!-- global filter bar, if any -->

      <main class="main-content">
        <router-view />
      </main>
    </div>

    <!-- modals stay here, unchanged -->
  </div>
</template>
```

`v-html` with a static, hardcoded SVG string from your own code is safe. Never pass user or API data through `v-html`. Alternatively render icons as small components or `<svg>` inline per item.

Labels: build `navItems` as a `computed` so i18n labels react to locale changes (`computed(() => [{ to: '/', label: t('nav.overview'), icon: icons.dashboard }, ...])`).

## 3. Shell script (Composition API)

```js
import { ref, watch, onBeforeUnmount, onMounted } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
const drawerOpen = ref(false)

// Exact match for the root route, prefix match for others,
// so '/' isn't highlighted on every page.
const isActive = (to) =>
  to === '/' ? route.path === '/' : route.path === to || route.path.startsWith(to + '/')

// Close the drawer after navigating on mobile.
watch(() => route.path, () => { drawerOpen.value = false })

// Lock page scroll behind the open drawer.
watch(drawerOpen, (open) => {
  document.body.style.overflow = open ? 'hidden' : ''
})

const onKeydown = (e) => {
  if (e.key === 'Escape' && drawerOpen.value) drawerOpen.value = false
}
onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  document.body.style.overflow = ''
})
```

Adapt to Options API or `setup()`-returning style if that's what the file uses.

## 4. Shell CSS

```css
body { margin: 0; background: var(--color-bg); color: var(--color-text);
       font-family: var(--font-sans); font-size: var(--text-base); }

.app-shell {
  display: grid;
  grid-template-columns: var(--sidebar-width) minmax(0, 1fr);
  min-height: 100vh;
}

.sidebar {
  position: sticky; top: 0; height: 100vh;
  display: flex; flex-direction: column;
  background: var(--color-surface);
  border-right: 1px solid var(--color-border);
  padding: var(--space-4) var(--space-3);
  overflow-y: auto;
}

.sidebar-brand {
  display: flex; align-items: center; gap: var(--space-3);
  padding: var(--space-2) var(--space-3) var(--space-6);
}
.brand-mark {
  width: 32px; height: 32px; border-radius: var(--radius-md);
  display: grid; place-items: center;
  background: var(--color-text); color: #fff; font-weight: 600;
}
.brand-name { font-weight: 600; font-size: var(--text-md); }
.brand-subtitle { display: block; font-size: var(--text-xs); color: var(--color-text-muted); }

.sidebar-nav { display: flex; flex-direction: column; gap: var(--space-1); flex: 1; }

.sidebar-link {
  display: flex; align-items: center; gap: var(--space-3);
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-md);
  color: var(--color-text-secondary);
  font-weight: 500; text-decoration: none;
  transition: background-color 120ms, color 120ms;
}
.sidebar-link:hover { background: var(--color-surface-muted); color: var(--color-text); }
.sidebar-link.is-active { background: var(--color-accent-soft); color: var(--color-accent); }
.sidebar-link:focus-visible { outline: none; box-shadow: var(--focus-ring); }
.sidebar-icon { display: inline-flex; width: 20px; height: 20px; flex-shrink: 0; }
/* In a scoped <style>, v-html content has no scope attribute: write .sidebar-icon :deep(svg) instead. */
.sidebar-icon svg { width: 100%; height: 100%; }

.sidebar-footer {
  display: flex; flex-direction: column; gap: var(--space-2);
  padding-top: var(--space-4); margin-top: var(--space-4);
  border-top: 1px solid var(--color-border);
}

.main-area { min-width: 0; display: flex; flex-direction: column; }

.main-content {
  width: 100%; max-width: var(--content-max-width);
  margin: 0 auto; box-sizing: border-box;
  padding: var(--space-8);
}

.mobile-topbar, .sidebar-backdrop { display: none; }

@media (max-width: 1023px) {
  .app-shell { grid-template-columns: minmax(0, 1fr); }

  .sidebar {
    position: fixed; inset: 0 auto 0 0; z-index: 50;
    width: min(var(--sidebar-width), 85vw);
    transform: translateX(-100%);
    transition: transform 200ms ease;
    box-shadow: var(--shadow-md);
  }
  .is-drawer-open .sidebar { transform: translateX(0); }

  .sidebar-backdrop {
    display: block; position: fixed; inset: 0; z-index: 40;
    background: rgb(15 23 42 / 0.4);
    opacity: 0; pointer-events: none; transition: opacity 200ms;
  }
  .is-drawer-open .sidebar-backdrop { opacity: 1; pointer-events: auto; }

  .mobile-topbar {
    display: flex; align-items: center; gap: var(--space-3);
    position: sticky; top: 0; z-index: 30;
    height: var(--mobile-topbar-height);
    padding: 0 var(--space-4);
    background: var(--color-surface);
    border-bottom: 1px solid var(--color-border);
  }

  .main-content { padding: var(--space-5) var(--space-4); }
}

@media (prefers-reduced-motion: reduce) {
  .sidebar, .sidebar-backdrop, .sidebar-link { transition: none; }
}
```

Z-index: keep modals above the drawer (e.g. modals at 100+). Check existing modal z-indexes.

## 5. Shared view patterns

```css
.page-header {
  display: flex; align-items: flex-start; justify-content: space-between;
  gap: var(--space-4); flex-wrap: wrap; margin-bottom: var(--space-6);
}
.page-header h2 { margin: 0; font-size: var(--text-2xl); font-weight: 600; letter-spacing: -0.01em; }
.page-header p  { margin: var(--space-1) 0 0; color: var(--color-text-secondary); }

.card {
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  padding: var(--space-6);
  box-shadow: var(--shadow-sm);
}
.card-header { display: flex; align-items: center; justify-content: space-between;
               margin-bottom: var(--space-4); }
.card-title  { margin: 0; font-size: var(--text-md); font-weight: 600; }

.stats-grid { display: grid; gap: var(--space-4);
              grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); }
.stat-label { font-size: var(--text-sm); color: var(--color-text-secondary); }
.stat-value { font-size: var(--text-3xl); font-weight: 600;
              font-variant-numeric: tabular-nums; margin-top: var(--space-1); }

.table-container { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; }
th { text-align: left; font-size: var(--text-xs); font-weight: 600;
     text-transform: uppercase; letter-spacing: 0.04em;
     color: var(--color-text-muted); background: var(--color-surface-muted);
     padding: var(--space-3) var(--space-4); border-bottom: 1px solid var(--color-border); }
td { padding: var(--space-3) var(--space-4); border-bottom: 1px solid var(--color-border); }
tbody tr:hover { background: var(--color-surface-muted); }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }

.badge { display: inline-flex; align-items: center; padding: 2px var(--space-2);
         border-radius: var(--radius-full); font-size: var(--text-xs); font-weight: 600; }
.badge.success { background: var(--color-success-soft); color: var(--color-success); }
.badge.info    { background: var(--color-info-soft);    color: var(--color-info); }
.badge.warning { background: var(--color-warning-soft); color: var(--color-warning); }
.badge.danger  { background: var(--color-danger-soft);  color: var(--color-danger); }
```

## 6. Inline SVG icons

24x24 viewBox, stroke-based, inheriting `currentColor`. Wrap each path set in:

```html
<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75"
     stroke-linecap="round" stroke-linejoin="round">...</svg>
```

| Use for | Inner markup |
|---|---|
| Dashboard / overview | `<rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/>` |
| Inventory / products | `<path d="M21 8l-9-5-9 5v8l9 5 9-5z"/><path d="M3 8l9 5 9-5"/><path d="M12 13v8"/>` |
| Orders / cart | `<circle cx="9" cy="20" r="1"/><circle cx="18" cy="20" r="1"/><path d="M2 3h3l2.7 12.4a2 2 0 0 0 2 1.6h7.6a2 2 0 0 0 2-1.6L21 7H6"/>` |
| Finance / spending | `<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M2 10h20"/><path d="M6 15h4"/>` |
| Forecast / trends | `<path d="M3 17l6-6 4 4 8-8"/><path d="M14 7h7v7"/>` |
| Restock / shipping | `<path d="M1 3h15v13H1z"/><path d="M16 8h4l3 3v5h-7z"/><circle cx="5.5" cy="18.5" r="2.5"/><circle cx="18.5" cy="18.5" r="2.5"/>` |
| Reports / documents | `<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M8 13h8"/><path d="M8 17h5"/>` |
| Backlog / list | `<path d="M8 6h13"/><path d="M8 12h13"/><path d="M8 18h13"/><circle cx="4" cy="6" r="1"/><circle cx="4" cy="12" r="1"/><circle cx="4" cy="18" r="1"/>` |
| Settings | `<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>` |
| Users / team | `<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.9"/><path d="M16 3.1a4 4 0 0 1 0 7.8"/>` |
| Hamburger (mobile button) | `<path d="M3 6h18"/><path d="M3 12h18"/><path d="M3 18h18"/>` |
| Close | `<path d="M18 6L6 18"/><path d="M6 6l12 12"/>` |

Pick the closest match for each route; if nothing fits, a simple circle or square is better than a misleading icon.
