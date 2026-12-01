#!/usr/bin/env node
// scan-vue.mjs — zero-dependency static scanner for Vue 3 SFCs.
//
// Gathers the mechanical facts an optimization review needs (sizes, v-for keys,
// template function calls, watchers, duplicated blocks, duplicated SVGs, eager
// route imports, re-implemented helpers) so the reviewer can spend its effort on
// judgment instead of grepping. It is heuristic: regex + a small tag tokenizer,
// not a real compiler. Every finding is a lead to verify, not a verdict.
//
// Usage:
//   node scan-vue.mjs <dir-or-file> [more...] [--json out.json] [--window 6]
// Prints a Markdown summary to stdout; --json also writes the full data.

import fs from 'node:fs';
import path from 'node:path';

// ---------- args ----------
const args = process.argv.slice(2);
let jsonOut = null;
let WINDOW = 6; // meaningful lines per duplication window
const roots = [];
for (let i = 0; i < args.length; i++) {
  if (args[i] === '--json') jsonOut = args[++i];
  else if (args[i] === '--window') WINDOW = parseInt(args[++i], 10) || 6;
  else roots.push(args[i]);
}
if (!roots.length) {
  console.error('usage: node scan-vue.mjs <dir-or-file> [...] [--json out.json] [--window 6]');
  process.exit(1);
}

const SKIP_DIRS = new Set(['node_modules', 'dist', '.git', 'coverage', '.nuxt', '.output']);
function walk(p, out) {
  const st = fs.statSync(p);
  if (st.isDirectory()) {
    for (const e of fs.readdirSync(p)) if (!SKIP_DIRS.has(e)) walk(path.join(p, e), out);
  } else if (/\.(vue|js|ts|mjs)$/.test(p) && !/\.(spec|test)\.[jt]s$/.test(p)) out.push(p);
  return out;
}
const allFiles = roots.flatMap((r) => walk(path.resolve(r), []));
const vueFiles = allFiles.filter((f) => f.endsWith('.vue'));
const jsFiles = allFiles.filter((f) => !f.endsWith('.vue'));
const cwd = process.cwd();
const rel = (f) => path.relative(cwd, f) || f;

// ---------- helpers ----------
const lineAt = (text, idx) => text.slice(0, idx).split('\n').length;

// Split an SFC into blocks, remembering each block's starting line in the file.
function splitSfc(src) {
  const blocks = { template: null, scripts: [], styles: [] };
  const tOpen = src.search(/<template[\s>]/);
  const tClose = src.lastIndexOf('</template>');
  if (tOpen !== -1 && tClose > tOpen) {
    const bodyStart = src.indexOf('>', tOpen) + 1;
    blocks.template = { text: src.slice(bodyStart, tClose), line: lineAt(src, bodyStart) };
  }
  for (const m of src.matchAll(/<script([^>]*)>([\s\S]*?)<\/script>/g)) {
    const bodyStart = m.index + m[0].indexOf('>') + 1;
    blocks.scripts.push({ attrs: m[1], text: m[2], line: lineAt(src, bodyStart) });
  }
  for (const m of src.matchAll(/<style([^>]*)>([\s\S]*?)<\/style>/g)) {
    const bodyStart = m.index + m[0].indexOf('>') + 1;
    blocks.styles.push({ attrs: m[1], text: m[2], line: lineAt(src, bodyStart) });
  }
  return blocks;
}

// Tokenize start/end tags of a template, respecting quoted attribute values
// (so `=>` inside @click="() => x" doesn't end the tag).
const VOID = new Set(['area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr']);
function tokenizeTags(t) {
  const tags = [];
  let i = 0;
  while ((i = t.indexOf('<', i)) !== -1) {
    if (t.startsWith('<!--', i)) { const e = t.indexOf('-->', i); i = e === -1 ? t.length : e + 3; continue; }
    const m = /^<(\/?)([a-zA-Z][\w.-]*)/.exec(t.slice(i, i + 80));
    if (!m) { i++; continue; }
    let j = i + m[0].length, q = null;
    for (; j < t.length; j++) {
      const c = t[j];
      if (q) { if (c === q) q = null; }
      else if (c === '"' || c === "'") q = c;
      else if (c === '>') break;
    }
    const raw = t.slice(i, j + 1);
    tags.push({ start: i, end: j + 1, close: !!m[1], name: m[2], raw, selfClose: /\/>$/.test(raw) || VOID.has(m[2].toLowerCase()) });
    i = j + 1;
  }
  return tags;
}

// Pair tags into elements with [start, end) ranges so we know what sits inside a v-for.
function elements(t) {
  const tags = tokenizeTags(t);
  const stack = [], els = [];
  for (const tag of tags) {
    if (tag.close) {
      for (let k = stack.length - 1; k >= 0; k--) {
        if (stack[k].name === tag.name) {
          const open = stack[k]; stack.length = k;
          els.push({ ...open, innerEnd: tag.start, end: tag.end });
          break;
        }
      }
    } else if (tag.selfClose) els.push({ ...tag, innerEnd: tag.end });
    else stack.push(tag);
  }
  for (const open of stack) els.push({ ...open, innerEnd: t.length, end: t.length }); // unclosed
  return els;
}

const attr = (raw, re) => { const m = re.exec(raw); return m ? m[1] : null; };

// Names declared as functions in script (setup, <script setup>, or Options API methods).
const NOT_FN = new Set(['if', 'for', 'while', 'switch', 'catch', 'function', 'return', 'setup', 'data', 'computed', 'watch', 'methods', 'mounted', 'created', 'unmounted', 'beforeUnmount', 'beforeMount', 'updated', 'props', 'emits', 'components', 'render']);
function scriptFunctions(text) {
  const names = new Map(); // name -> line (relative)
  const add = (n, idx) => { if (n && !NOT_FN.has(n) && !names.has(n)) names.set(n, lineAt(text, idx)); };
  for (const m of text.matchAll(/(?:^|[^.\w])function\s+([A-Za-z_$][\w$]*)\s*\(/g)) add(m[1], m.index);
  for (const m of text.matchAll(/(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>/g)) add(m[1], m.index);
  for (const m of text.matchAll(/^[ \t]{2,}(?:async\s+)?([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*\{/gm)) add(m[1], m.index);
  return names;
}
const computedNames = (text) => new Set([...text.matchAll(/(?:const|let)\s+([A-Za-z_$][\w$]*)\s*=\s*computed\s*\(/g)].map((m) => m[1]));

// Calls that are cheap/expected in templates and not worth flagging.
const CHEAP_CALLS = new Set(['t', '$t', 'String', 'Number', 'Boolean', 'Math', 'Date', 'JSON', 'Array', 'Object', 'emit', '$emit', 'parseInt', 'parseFloat']);

// ---------- per-file analysis ----------
const files = [];
const dupLines = []; // { file, section, line, norm }
const svgs = []; // { file, line, norm, lines }

for (const f of vueFiles) {
  const src = fs.readFileSync(f, 'utf8');
  const b = splitSfc(src);
  const scriptText = b.scripts.map((s) => s.text).join('\n');
  const scriptLine = b.scripts[0]?.line ?? 1;
  const info = {
    file: rel(f),
    lines: src.split('\n').length,
    templateLines: b.template ? b.template.text.split('\n').length : 0,
    scriptLines: b.scripts.reduce((a, s) => a + s.text.split('\n').length, 0),
    styleLines: b.styles.reduce((a, s) => a + s.text.split('\n').length, 0),
    api: b.scripts.some((s) => /\bsetup\b/.test(s.attrs)) ? 'script-setup' : /\bsetup\s*\(/.test(scriptText) ? 'setup()' : scriptText ? 'options' : 'none',
    scopedStyle: b.styles.some((s) => /\bscoped\b/.test(s.attrs)),
    computed: computedNames(scriptText).size,
    watchers: (scriptText.match(/\bwatch(Effect)?\s*\(/g) || []).length + (/^\s*watch\s*:\s*\{/m.test(scriptText) ? 1 : 0),
    issues: [],
  };
  const issue = (kind, line, detail) => info.issues.push({ kind, line, detail });

  // ---- template checks ----
  if (b.template) {
    const t = b.template.text;
    const L = (idx) => b.template.line + lineAt(t, idx) - 1;
    const els = elements(t);
    const vfors = [];
    for (const el of els) {
      const vfor = attr(el.raw, /\sv-for\s*=\s*"([^"]*)"/);
      if (vfor === null) continue;
      vfors.push(el);
      const key = attr(el.raw, /\s(?::key|v-bind:key)\s*=\s*"([^"]*)"/);
      const idxVar = (/^\s*\(\s*[^,]+,\s*([A-Za-z_$][\w$]*)/.exec(vfor) || [])[1];
      if (key === null) issue('vfor-missing-key', L(el.start), `<${el.name} v-for="${vfor}"> has no :key`);
      else if (idxVar && new RegExp(`^\\s*\`?\\$?\\{?\\s*${idxVar}\\s*\\}?\`?\\s*$`).test(key)) issue('vfor-index-key', L(el.start), `:key="${key}" uses the loop index (v-for="${vfor}")`);
      if (/\sv-if\s*=/.test(el.raw)) issue('vfor-with-vif', L(el.start), `v-if on the same element as v-for="${vfor}" (filter in a computed instead)`);
      if (/^\s*\(?\s*\w+(?:\s*,\s*\w+)?\s*\)?\s+(?:in|of)\s+\d+\s*$/.test(vfor) === false && /\(.*\)/.test(vfor.split(/\s+(?:in|of)\s+/)[1] || '')) issue('vfor-call-source', L(el.start), `v-for source is a function call: "${vfor}" (re-runs every render; use a computed)`);
    }
    const insideVfor = (idx) => vfors.some((el) => idx > el.start && idx < el.end);

    // Function calls in render expressions ({{ }} and bound attributes, not event handlers).
    const fnNames = scriptFunctions(scriptText);
    const exprs = [];
    for (const m of t.matchAll(/\{\{([\s\S]*?)\}\}/g)) exprs.push({ text: m[1], idx: m.index });
    for (const m of t.matchAll(/\s(?::[\w.-]+|v-bind:[\w.-]+|v-if|v-else-if|v-show|v-html|v-text)\s*=\s*"([^"]*)"/g)) exprs.push({ text: m[1], idx: m.index });
    const calls = new Map(); // name -> {count, inLoop, lines}
    for (const e of exprs) {
      for (const c of e.text.matchAll(/(^|[^.\w$])([A-Za-z_$][\w$]*)\s*\(/g)) {
        const name = c[2];
        if (CHEAP_CALLS.has(name) || !fnNames.has(name)) continue;
        const rec = calls.get(name) || { count: 0, inLoop: 0, lines: [] };
        rec.count++; if (insideVfor(e.idx)) rec.inLoop++;
        if (rec.lines.length < 5) rec.lines.push(L(e.idx));
        calls.set(name, rec);
      }
    }
    for (const [name, r] of calls) {
      issue('template-fn-call', r.lines[0], `${name}() called ${r.count}x in render expressions${r.inLoop ? ` (${r.inLoop} inside v-for)` : ''}; lines ${r.lines.join(', ')}`);
    }

    // Inline SVGs: collected for cross-file duplication; large ones flagged.
    for (const el of els.filter((e) => e.name === 'svg' && !e.close)) {
      const body = t.slice(el.start, el.end);
      const n = body.split('\n').length;
      svgs.push({ file: info.file, line: L(el.start), norm: body.replace(/\s+/g, ' ').trim(), lines: n });
      if (n > 15) issue('large-inline-svg', L(el.start), `inline <svg> spans ${n} lines`);
    }
    if (info.templateLines > 250) issue('large-template', b.template.line, `template is ${info.templateLines} lines`);

    t.split('\n').forEach((ln, i) => dupLines.push({ file: info.file, section: 'template', line: b.template.line + i, raw: ln }));
  }

  // ---- script checks ----
  for (const s of b.scripts) {
    const st = s.text;
    const SL = (idx) => s.line + lineAt(st, idx) - 1;
    for (const m of st.matchAll(/deep\s*:\s*true/g)) issue('deep-watch', SL(m.index), 'deep watcher (consider watching specific fields or a getter)');
    for (const m of st.matchAll(/JSON\.parse\(\s*JSON\.stringify/g)) issue('json-clone', SL(m.index), 'JSON deep clone (expensive on large data; consider structuredClone/toRaw or avoiding the copy)');
    // In-place sort/reverse inside a computed mutates the source ref and can loop renders.
    for (const m of st.matchAll(/computed\s*\(\s*\(\s*\)\s*=>\s*\{?([\s\S]*?)\n\s*\}?\s*\)/g)) {
      const body = m[1];
      for (const sm of body.matchAll(/([\w$.\]\)]+)\.(sort|reverse)\s*\(/g)) {
        const before = body.slice(Math.max(0, sm.index - 40), sm.index + sm[0].length);
        if (/\.\.\.|slice\(\)|toSorted|filter\(|map\(|Object\.(entries|values|keys)|Array\.from/.test(before)) continue;
        issue('computed-in-place-sort', SL(m.index + m[0].indexOf(body) + sm.index), `.${sm[2]}() inside computed may mutate reactive source (${sm[1]})`);
      }
    }
    const watchCount = (st.match(/\bwatch\s*\(/g) || []).length;
    if (watchCount > 3) issue('many-watchers', s.line, `${watchCount} watch() calls (check whether some are derived state that should be computed)`);
    for (const m of st.matchAll(/(?:ref|reactive)\s*\(\s*\[/g)) {
      // A large literal array wrapped in ref/reactive gets deep proxies it doesn't need.
      const rest = st.slice(m.index);
      const close = rest.indexOf('])');
      if (close !== -1 && rest.slice(0, close).split('\n').length > 25) issue('large-reactive-literal', SL(m.index), 'large literal array made deeply reactive (static data can be a plain const, shallowRef or markRaw)');
    }
    if (info.scriptLines > 300) issue('large-script', s.line, `script is ${info.scriptLines} lines (candidates for composables)`);
    st.split('\n').forEach((ln, i) => dupLines.push({ file: info.file, section: 'script', line: s.line + i, raw: ln }));
  }
  for (const s of b.styles) s.text.split('\n').forEach((ln, i) => dupLines.push({ file: info.file, section: 'style', line: s.line + i, raw: ln }));

  info._fns = scriptFunctions(scriptText);
  info._fnLine = scriptLine;
  info._imports = scriptText;
  files.push(info);
}

// ---------- cross-file: duplicated blocks ----------
// Normalize lines and drop trivial ones so formatting/closing braces don't create noise.
const TRIVIAL = /^(?:[{}()\[\];,]+|<\/[\w-]+>|<\/?template>|<div>|\}\)?;?|\]\)?;?|\/\/.*|\*.*|\/\*.*|)$/;
const byFile = new Map();
for (const l of dupLines) {
  const norm = l.raw.trim().replace(/\s+/g, ' ');
  if (norm.length < 4 || TRIVIAL.test(norm)) continue;
  if (!byFile.has(l.file)) byFile.set(l.file, []);
  byFile.get(l.file).push({ ...l, norm });
}
const windows = new Map(); // hash -> [{file, i}]
for (const [file, arr] of byFile) {
  for (let i = 0; i + WINDOW <= arr.length; i++) {
    if (new Set(arr.slice(i, i + WINDOW).map((x) => x.section)).size > 1) continue;
    const key = arr.slice(i, i + WINDOW).map((x) => x.norm).join('\n');
    if (!windows.has(key)) windows.set(key, []);
    windows.get(key).push({ file, i });
  }
}
// Pair up matching windows, then merge diagonal runs into contiguous duplicate ranges.
const pairs = new Map(); // "fa|fb" -> [[ia, ib]]
for (const occ of windows.values()) {
  if (occ.length < 2 || occ.length > 25) continue; // >25 = framework boilerplate
  for (let a = 0; a < occ.length; a++) for (let b = a + 1; b < occ.length; b++) {
    let [x, y] = [occ[a], occ[b]];
    if (x.file === y.file && Math.abs(x.i - y.i) < WINDOW) continue;
    if (x.file > y.file || (x.file === y.file && x.i > y.i)) [x, y] = [y, x];
    const k = `${x.file}|${y.file}`;
    if (!pairs.has(k)) pairs.set(k, []);
    pairs.get(k).push([x.i, y.i]);
  }
}
const dupBlocks = [];
for (const [k, list] of pairs) {
  const [fa, fb] = k.split('|');
  list.sort((p, q) => (p[0] - p[1]) - (q[0] - q[1]) || p[0] - q[0]);
  let run = null;
  const flush = () => {
    if (!run) return;
    const A = byFile.get(fa), B = byFile.get(fb);
    const len = run.len + WINDOW - 1;
    dupBlocks.push({
      section: A[run.a].section,
      size: len,
      a: { file: fa, start: A[run.a].line, end: A[run.a + len - 1].line },
      b: { file: fb, start: B[run.b].line, end: B[run.b + len - 1].line },
      sample: A[run.a].norm.slice(0, 90),
    });
    run = null;
  };
  for (const [ia, ib] of list) {
    if (run && ia - ib === run.a - run.b && ia === run.a + run.len) run.len++;
    else { flush(); run = { a: ia, b: ib, len: 1 }; }
  }
  flush();
}
dupBlocks.sort((p, q) => q.size - p.size);

// Cluster pairs into groups of files sharing similar code (e.g. all *Modal.vue sharing overlay CSS).
const dupBySection = {};
for (const d of dupBlocks) {
  const s = (dupBySection[d.section] ||= new Map());
  for (const f of [d.a.file, d.b.file]) s.set(f, (s.get(f) || 0) + d.size);
}

// ---------- cross-file: duplicate SVGs ----------
const svgGroups = new Map();
for (const s of svgs) { if (!svgGroups.has(s.norm)) svgGroups.set(s.norm, []); svgGroups.get(s.norm).push(s); }
const dupSvgs = [...svgGroups.values()].filter((g) => g.length > 1).sort((a, b) => b.length - a.length)
  .map((g) => ({ count: g.length, files: [...new Set(g.map((x) => x.file))].length, locations: g.slice(0, 8).map((x) => `${x.file}:${x.line}`), sample: g[0].norm.slice(0, 100) }));

// ---------- cross-file: same function name defined in several components ----------
const fnIndex = new Map();
for (const fi of files) for (const [n] of fi._fns) { if (!fnIndex.has(n)) fnIndex.set(n, []); fnIndex.get(n).push(fi.file); }
const sharedFns = [...fnIndex].filter(([, fs_]) => fs_.length > 1).sort((a, b) => b[1].length - a[1].length).map(([name, fs_]) => ({ name, count: fs_.length, files: fs_ }));

// Helpers already exported from utils/composables that components re-implement locally.
const exported = new Map();
for (const f of jsFiles) {
  if (!/(utils|composables|helpers|lib)[\\/]/.test(f)) continue;
  const src = fs.readFileSync(f, 'utf8');
  for (const m of src.matchAll(/export\s+(?:async\s+)?(?:function|const|let)\s+([A-Za-z_$][\w$]*)/g)) exported.set(m[1], rel(f));
}
const reimplemented = [];
for (const fi of files) for (const [n] of fi._fns) if (exported.has(n) && !new RegExp(`import[^;]*\\b${n}\\b`).test(fi._imports)) reimplemented.push({ name: n, file: fi.file, exportedFrom: exported.get(n) });

// ---------- router: eager route components ----------
const eagerRoutes = [];
for (const f of jsFiles) {
  const src = fs.readFileSync(f, 'utf8');
  if (!/createRouter|routes\s*[:=]/.test(src)) continue;
  for (const m of src.matchAll(/import\s+(\w+)\s+from\s+['"]([^'"]+\.vue)['"]/g)) {
    if (new RegExp(`component\\s*:\\s*${m[1]}\\b`).test(src)) eagerRoutes.push({ file: rel(f), line: lineAt(src, m.index), component: m[1], path: m[2] });
  }
}

// Statically imported modal/dialog/drawer components: candidates for defineAsyncComponent.
const heavyStatic = [];
for (const fi of files) for (const m of fi._imports.matchAll(/import\s+(\w*(?:Modal|Dialog|Drawer|Chart|Editor)\w*)\s+from\s+['"]([^'"]+\.vue)['"]/g)) heavyStatic.push({ file: fi.file, component: m[1] });

// ---------- output ----------
for (const fi of files) { delete fi._fns; delete fi._fnLine; delete fi._imports; }
const result = { scanned: { vue: vueFiles.length, js: jsFiles.length }, window: WINDOW, files, dupBlocks, dupSvgs, sharedFns, reimplemented, eagerRoutes, heavyStatic };
if (jsonOut) fs.writeFileSync(jsonOut, JSON.stringify(result, null, 2));

const out = [];
const p = (s = '') => out.push(s);
p(`# Vue scan: ${vueFiles.length} components, ${jsFiles.length} JS/TS files`);
p(`_Heuristic scan. Verify each item in the source before reporting it._`);
p();
p('## Components by size');
p('| file | total | template | script | style | api | computed | watchers |');
p('|---|---|---|---|---|---|---|---|');
for (const f of [...files].sort((a, b) => b.lines - a.lines)) p(`| ${f.file} | ${f.lines} | ${f.templateLines} | ${f.scriptLines} | ${f.styleLines} | ${f.api} | ${f.computed} | ${f.watchers} |`);
p();
const kinds = {};
for (const f of files) for (const i of f.issues) (kinds[i.kind] ||= []).push(`${f.file}:${i.line} — ${i.detail}`);
p('## Per-file signals');
if (!Object.keys(kinds).length) p('_none_');
for (const [k, list] of Object.entries(kinds).sort((a, b) => b[1].length - a[1].length)) {
  p(`### ${k} (${list.length})`);
  for (const l of list.slice(0, 30)) p(`- ${l}`);
  if (list.length > 30) p(`- ... ${list.length - 30} more (see --json)`);
}
p();
p('## Router');
if (eagerRoutes.length) { p(`${eagerRoutes.length} route components imported eagerly (all land in the initial bundle):`); for (const r of eagerRoutes) p(`- ${r.file}:${r.line} ${r.component} <- ${r.path}`); }
else p('_No eager route imports found (or no router file scanned)._');
if (heavyStatic.length) { p(); p('Statically imported modal/chart-like components (lazy-load candidates if shown conditionally):'); for (const h of heavyStatic) p(`- ${h.file}: ${h.component}`); }
p();
p(`## Duplicated blocks (>= ${WINDOW} meaningful lines)`);
for (const [sec, m] of Object.entries(dupBySection)) p(`- **${sec}** duplication by file: ${[...m].sort((a, b) => b[1] - a[1]).slice(0, 10).map(([f, n]) => `${path.basename(f)} (${n})`).join(', ')}`);
p();
for (const d of dupBlocks.slice(0, 25)) p(`- [${d.section}, ${d.size} lines] ${d.a.file}:${d.a.start}-${d.a.end}  ==  ${d.b.file}:${d.b.start}-${d.b.end}  \`${d.sample.replace(/`/g, "'")}\``);
if (dupBlocks.length > 25) p(`- ... ${dupBlocks.length - 25} more (see --json)`);
if (!dupBlocks.length) p('_none_');
p();
p('## Identical inline SVGs');
for (const s of dupSvgs.slice(0, 15)) p(`- ${s.count}x across ${s.files} file(s): ${s.locations.join(', ')}`);
if (!dupSvgs.length) p('_none_');
p();
p('## Same function name in multiple components');
for (const s of sharedFns.slice(0, 30)) p(`- ${s.name} (${s.count}): ${s.files.map((f) => path.basename(f)).join(', ')}`);
if (!sharedFns.length) p('_none_');
if (reimplemented.length) { p(); p('## Local functions shadowing existing shared helpers'); for (const r of reimplemented) p(`- ${r.file}: ${r.name}() — already exported from ${r.exportedFrom}`); }
console.log(out.join('\n'));
