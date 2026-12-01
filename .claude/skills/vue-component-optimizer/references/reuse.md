# Code reuse in Vue 3: choosing the right extraction

Duplication is only worth removing when the copies change together. Before recommending an extraction, ask: if one copy changes, should the others change too? If yes, extract. If the copies are just coincidentally similar and serve different purposes, leave them, or extract only the truly shared core.

## Pick the extraction shape

| Duplicated thing | Extract into | Example |
|---|---|---|
| Same markup structure + styles, different content | **Base component with slots** | Modal shell (overlay, container, header with title + close button, body, footer) → `BaseModal.vue` with `title` prop and `default` / `footer` slots |
| Same visual element, small variations | **Presentational component with props** | Status badge, stat/summary card, empty state, close-icon button |
| Same stateful logic (refs + computed + watchers + lifecycle) | **Composable** (`useX()` in `src/composables/`) | Fetch-on-filter-change with loading/error state; dropdown open/close + click-outside/blur handling |
| Same stateless function | **Util module** (`src/utils/`) | `formatDate`, percentage calc, category/priority translation lookups |
| Same CSS rules on unrelated markup | **Shared stylesheet or global utility classes / design tokens** | Button styles (`.btn-secondary`), table styles. Prefer existing global styles in `App.vue` if they're already there |
| Same inline SVG icon | **Icon component** (or a small `icons/` folder) | `<IconClose />`, `<IconChevron />` |
| Same data-shaping code across views | **Composable or util close to `api.js`** | Mapping API response to chart series |

Rules of thumb:

- **Slots over boolean props.** A base component that grows `showFooter`, `isLarge`, `hasIcon`, `variant2` flags is a smell. Expose slots for the parts that vary and keep props for data (`title`, `open`).
- **Composables own state, utils don't.** If the shared code doesn't touch `ref`/`computed`/lifecycle, it's a util, not a composable.
- **Extend before you add.** Check `src/composables/` (here: `useFilters`, `useI18n`, `useAuth`) and `src/utils/` (here: `currency.js`) first. E.g. translation helpers repeated in several views (`translateCategory`, `translatePriority`) likely belong next to `useI18n`, not in a brand-new module.
- **Same name ≠ same function.** The scanner flags function names defined in several files. Open each one: `close()` in six modals that each just emit `'close'` is part of the modal-shell duplication; two `formatDate` functions with different output formats need a decision (one helper with an option, or keep both deliberately), so say which formats differ.
- **Scoped CSS duplication.** Identical scoped style blocks in several components usually mean a missing base component (the styles belong to the shared shell) rather than a missing global class. Moving the markup into a base component removes the CSS duplication for free.

## Sizing the win

When you report a reuse finding, quantify it from the scanner's duplicated-block output plus your own reading:

- number of copies,
- approximate lines removed (sum of duplicate lines minus the size of the new shared piece),
- the consistency benefit (e.g. "the close button has 6 copies; a fix to its focus/aria behavior currently needs 6 edits").

Point out drift: copies that started identical but have diverged slightly (a different padding, a missing `@click.stop`, one modal lacking Escape-to-close) are both a reuse finding and often a latent bug.

## Sketch format

Show the new shared piece briefly and one call site before/after. Use real names from the code. For example, for a modal shell:

```vue
<!-- components/BaseModal.vue -->
<script setup>
defineProps({ open: Boolean, title: String })
const emit = defineEmits(['close'])
</script>

<template>
  <Teleport to="body">
    <Transition name="modal">
      <div v-if="open" class="modal-overlay" @click="emit('close')">
        <div class="modal-container" @click.stop>
          <div class="modal-header">
            <h3 class="modal-title"><slot name="title">{{ title }}</slot></h3>
            <button class="close-button" @click="emit('close')"><IconClose /></button>
          </div>
          <div class="modal-body"><slot /></div>
          <div v-if="$slots.footer" class="modal-footer"><slot name="footer" /></div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
```

```vue
<!-- CostDetailModal.vue after -->
<BaseModal :open="isOpen && !!costData" :title="`${costData?.month} Cost Breakdown`" @close="close">
  ...cost breakdown markup only...
</BaseModal>
```

Adapt this to what the actual components contain; don't paste it verbatim if the real modals differ.
