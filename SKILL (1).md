---
name: bento-grid
description: Turn the user's real data (CSV/XLSX/JSON files, pasted numbers, an API or database in their project, connected analytics tools) into bold "widget tile" bento grids — big rounded single-color tiles, one oversized metric per tile, playful mini-charts (pill track bars, barcode bars, tick gauges, dot matrices, concentric rings, spline lines, sankey ribbons, hatched bars, AI blob tile) — with 5 switchable color palettes, light/dark mode and anime.js v4 micro-animations. Use this skill whenever the user asks for a bento grid, bento layout, bento box UI, widget grid, tile dashboard, stats tiles, KPI cards grid, "Apple-style widgets", an analytics/metrics overview section, or a feature grid made of colorful cards, even if they don't say "bento". Also use it when they share widget-style dashboard screenshots and want something like that built.
---

# Bento Grid (widget tiles)

A bento grid here is a set of large rounded tiles on a 4-column grid. **Each tile is filled with one solid color, shows one big number, and draws its data in the tile's own ink.** Color blocking does the work, so there are no gradients inside tiles, no shadows and no borders. Motion makes the grid feel alive: tiles stagger in, numbers count up, charts grow, and hovers answer back with springs.

Default output is **one self-contained `index.html`** (anime.js and the Satoshi font from CDNs, no build step). If the user is in a React/Next.js project, build components instead (see "React" at the end).

## Workflow

1. **Find the user's data.** The grid shows the user's *real* numbers, so locate them before designing anything (see "Working with real data"). Use what they gave you: attached or mentioned files, pasted numbers, a data source in their project, or a connected tool. If the request describes the grid but gives no data, ask where it lives before building.
2. **Map data to tiles.** Read the data and list 8–14 tiles: one hero metric each, plus the chart motif that fits that data's shape (see the tile catalog). A series becomes a line or bars, a part-of-whole becomes rings or a list, progress toward a target becomes a gauge, a flow becomes a sankey. Let the data decide how many tiles there are; never pad the grid with metrics the user doesn't have.
3. **Ask which palette they want** (always, unless they already named one). Use AskUserQuestion if available, otherwise ask in plain text. Offer the palettes below with one-line descriptions, recommend the one that suits their content, and also ask whether the grid should start in **dark or light** mode. If AskUserQuestion is limited to 4 options, offer the 4 that fit best and mention the 5th in the question text. Also confirm in the same question round whether to keep the in-page **palette swatches + dark mode toggle** (default: yes). If you still need to know where the data lives, ask that in the same round.
4. **Plan the layout** on the 4-column grid (rules below), then assign color slots so that touching tiles never share a fill.
5. **Build** using the scaffold in this file: palette engine → base CSS → tiles → static chart build → anime.js motion layer.
6. **Verify** in a browser if you can: no console errors, every swatch × both modes, hovers and controls, widths 1360 / 900 / 375, and reduced motion. Spot-check that the displayed numbers match the source. Fix anything that overlaps or clips.

## Working with real data

The point of the grid is to show the user's actual numbers well. A beautiful tile with an invented number is worse than no tile, because people will read it as true.

**Where data comes from**
- **Files:** CSV, XLSX, JSON, exports from Stripe, GA4, Shopify, Notion and so on. Read them fully and compute the figures from them.
- **Pasted numbers** in the conversation.
- **The user's project:** an API route, a database table, a JSON fixture, a store. Then the grid should fetch at runtime (see below), not freeze a copy.
- **Connected tools** (analytics, payments, CRM MCPs) when the user points you at them. Pull the figures, then build.

**Rules**
- **Never make up a value**, a trend, a delta or a comparison period. Every number on screen must trace back to the source. Derived values (totals, averages, % change, conversion rate) are fine when they're plain arithmetic on source values; note the formula in a code comment beside the data.
- **Missing data:** if a tile the user asked for needs data that isn't there, don't fill the gap. Ask for it, or leave the tile out and say so in your summary. Only use placeholder numbers if the user explicitly asks for a demo or mockup; then put a visible "Sample data" chip on every tile and say so clearly.
- **Keep the source shape.** Put the raw values in `BENTO.data`, with a comment naming the source file or endpoint and its "as of" date, and render every tile from there. Don't hard-code numbers in the markup separately, or they drift apart.
- **Dropdowns and toggles** (This Week / This Month…) only offer periods or segments that exist in the data. With one period, drop the dropdown.
- **Honest charts:** scale axes from the data (round the max up to a clean step), start bar charts at zero, and label units. Format with a single helper (`1.2K`, `$48.3K`, `12.1%`), never zero-padded. Show an "as of" date or the period in each tile's sub-label when the data is a snapshot.
- **Edge cases:** render zero, negative and empty values without breaking the layout (a "No data yet" state in the tile's muted ink). Clamp gauge and ring values to 0–100 and show the true number in the text.
- **Privacy:** the output is often shared, so leave out personal data (customer names, emails) unless the user wants it shown.

**Snapshot vs live**
- File or pasted data: embed it as JSON in `BENTO.data` (a snapshot) and say which date it reflects.
- Project data source: `fetch()` it on load. Keep the tiles in a muted skeleton state (track color, "–" in place of numbers) until the data arrives, then run the entrance and count-ups with the real values. Show an inline error state in the tile if the fetch fails. In React, load it the way the project already loads data (server component, SWR, React Query…).

## Palettes

Each palette fills 6 color slots `a–f` plus `pop` (the chart color on neutral tiles) and `glow` (the accent on dark tiles). Two neutral slots come from the mode: `n` (white / near-black surface) and `k` (charcoal tile).

| id | Name | a | b | c | d | e | f | pop | glow | Feel |
|---|---|---|---|---|---|---|---|---|---|---|
| citrus | Citrus Night | #D4FF5A lime | #F2793A orange | #FBE78A butter | #93B4FB periwinkle | #9C8CF7 lavender | #1C2E1F forest | #1F9D55 | #CBFF4D | Loud, playful, poster-like |
| cobalt | Cobalt | #0A64F5 | #6FA2FF | #C9DAFA | #A9C4FF | #3D3DF5 | #0B1B3F navy | #0A64F5 | #6FA2FF | Fintech, trustworthy, crisp |
| forest | Forest | #CBFF4D acid lime | #1F9D55 green | #F3EEDC cream | #BDEBCB mint | #3A5A3F moss | #14241A | #1F9D55 | #CBFF4D | Calm, natural, wellness |
| sorbet | Sorbet | #FF7A6B coral | #FFC2D1 blush | #FFF07A lemon | #A8F0D1 mint | #C9B6FF lilac | #2B1E3A plum | #FF7A6B | #FFC2D1 | Soft, friendly, consumer |
| ember | Mono Ember | #FF5A1F | #E9DFCF sand | #D9CBB4 | #A3A39E ash | #3A3A3A graphite | #141414 | #FF5A1F | #FF5A1F | Editorial, one accent, restrained |

**Modes**
- light: ground gradient `#D5D8DF → #BCC0CA`, `n #FFFFFF`, `k #161616`, page text `#121212`, muted `#5D6168`, chrome `#FFFFFF`
- dark: ground `#0B0B0C → #000000`, `n #1A1A1A`, `k #242424`, page text `#F4F4F2`, muted `#8C8C88`, chrome `#1A1A1A`

Colored tiles keep their hue in both modes; only the ground, `n`, `k` and the page text change.

**Ink rule:** text and data on a tile use that tile's ink: `#141414` when the fill's relative luminance is above 0.32, otherwise `#F7F7F5`. Supporting tones are mixes of ink and fill (muted 55%, track 11–17%, hairline 15%), so every chart recolors itself when the palette changes. Dark tiles (`f`, `k`) use `glow` for their title and chart; neutral tiles (`n`) use `pop`.

If the user brings their own brand colors, map them onto slots `a–f` the same way, then pick `pop`/`glow` from them.

## Layout rules

- Grid: `repeat(4, minmax(0,1fr))`, rows `232px`, gap `20px`, max-width `1240px`, `grid-auto-flow: dense`. Spans: 1×1, 2×1 (`.w2`), 2×2 (`.w2.h2`). Use at most two 2×2 tiles.
- 2 columns at ≤1100px; 1 column at ≤640px (rows `auto`, tiles min-height 224px, 2×2 min-height 460px).
- Put tiles in DOM order so auto-placement fills cleanly. A proven 14-tile order: 1×1, 1×1, 2×1 / 2×1, **2×2** / 2×1 / 2×1, **2×2** / 1×1, 1×1 / 2×1, 2×1 / 2×1, 2×1.
- Slot assignment: no two touching tiles (sides) share a slot. Use 2–3 neutral tiles (`n`) and 2–3 charcoal (`k`) to let the colored tiles breathe. Close the grid with an "Add item" or CTA tile.
- Type: Satoshi (`https://api.fontshare.com/v2/css?f[]=satoshi@400,500,700,900&display=swap`). Hero numbers are weight 500, letter-spacing −0.045em, line-height .9: about 68–76px in 1×1 and 2×2 tiles, 40–48px in 2×1 headers. Titles are UPPERCASE 15px/500; sub-labels 11px muted ("In the past 7 days").
- Radius: tiles 30px, chips/buttons/bar tracks 999px. Hatched or cobalt-style progress segments may be square.
- Design rules from the user, always: **no left-accent borders or bars** to mark state (use tint, weight or color), and **never zero-pad numbers** (`1, 5, 10`, `2 / 57`, not `01`).

## Scaffold

### 1. Palette engine (in `<head>`, before paint, so there's no color flash)

```html
<script>
window.BENTO = (function () {
  var PALETTES = [ /* the 5 rows from the table: {id,name,a,b,c,d,e,f,pop,glow} */ ];
  var MODES = {
    light: { g1:'#D5D8DF', g2:'#BCC0CA', n:'#FFFFFF', k:'#161616', fg:'#121212', fgm:'#5D6168', chrome:'#FFFFFF' },
    dark:  { g1:'#0B0B0C', g2:'#000000', n:'#1A1A1A', k:'#242424', fg:'#F4F4F2', fgm:'#8C8C88', chrome:'#1A1A1A' }
  };
  function rgb(h){h=h.replace('#','');return[0,2,4].map(function(i){return parseInt(h.slice(i,i+2),16)})}
  function hex(c){return'#'+c.map(function(v){v=Math.round(Math.max(0,Math.min(255,v)));return(v<16?'0':'')+v.toString(16)}).join('')}
  function mix(a,b,t){var A=rgb(a),B=rgb(b);return hex(A.map(function(v,i){return v+(B[i]-v)*t}))}
  function lum(h){var c=rgb(h).map(function(v){v/=255;return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4)});return .2126*c[0]+.7152*c[1]+.0722*c[2]}
  function ink(h){return lum(h)>.32?'#141414':'#F7F7F5'}
  function computeVars(pi, mode){
    var p=PALETTES[pi], m=MODES[mode], v={};
    'abcdef'.split('').forEach(function(s){v[s]=p[s]; v[s+'-ink']=ink(p[s])});
    v.n=m.n; v['n-ink']=ink(m.n); v.k=m.k; v['k-ink']=ink(m.k);
    v.pop=p.pop; v.glow=p.glow; v.g1=m.g1; v.g2=m.g2; v.fg=m.fg; v.fgm=m.fgm; v.chrome=m.chrome;
    return v;
  }
  function applyVars(v){var s=document.documentElement.style;for(var k in v)s.setProperty('--'+k,v[k])}
  var state={p:/* chosen palette index */0, mode:/* chosen mode */'dark'};
  try{var sp=localStorage.getItem('bento:palette'),sm=localStorage.getItem('bento:mode');
    if(sp!==null&&PALETTES[+sp])state.p=+sp; if(sm==='light'||sm==='dark')state.mode=sm;}catch(e){}
  document.documentElement.dataset.mode=state.mode;
  applyVars(computeVars(state.p,state.mode));
  if(!matchMedia('(prefers-reduced-motion: reduce)').matches){
    document.documentElement.classList.add('pre-anim');           // hide tiles until the entrance runs…
    setTimeout(function(){document.documentElement.classList.remove('pre-anim')},2500); // …but never for long
  }
  return {palettes:PALETTES,state:state,computeVars:computeVars,applyVars:applyVars,mix:mix,
    save:function(){try{localStorage.setItem('bento:palette',state.p);localStorage.setItem('bento:mode',state.mode)}catch(e){}},
    data:{ /* the user's real data (source + 'as of' date in a comment); static build and motion layer both read from here */ }};
})();
</script>
```

If the user doesn't want the switcher, keep the engine anyway (it's what makes the ink rule work) and simply omit the swatches and toggle.

### 2. Base CSS

```css
*,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
html{background:var(--g2)}
body{font-family:'Satoshi',ui-sans-serif,system-ui,sans-serif;color:var(--fg);background:linear-gradient(180deg,var(--g1),var(--g2)) fixed;min-height:100vh;-webkit-font-smoothing:antialiased}
button{font:inherit;color:inherit}
:focus-visible{outline:2px solid var(--fg);outline-offset:3px}
.grid{max-width:1240px;margin:0 auto;padding:16px 24px 72px;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));grid-auto-rows:232px;gap:20px;grid-auto-flow:dense;perspective:2200px}
.w2{grid-column:span 2}.h2{grid-row:span 2}
@media (max-width:1100px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media (max-width:640px){.grid{grid-template-columns:minmax(0,1fr);grid-auto-rows:auto;gap:14px;padding:12px 14px 56px}
  .w2{grid-column:auto}.h2{grid-row:auto}.tile{min-height:224px}.tile.h2{min-height:460px}}
.tile{position:relative;overflow:hidden;border-radius:30px;padding:22px 24px;background:var(--fill);color:var(--ink);display:flex;flex-direction:column;transform-style:preserve-3d;
  --muted:color-mix(in oklab,var(--ink) 55%,var(--fill));
  --track:color-mix(in oklab,var(--ink) 11%,var(--fill));
  --hair:color-mix(in oklab,var(--ink) 15%,var(--fill));
  --chart:var(--ink)}
.pre-anim .tile{opacity:0}
.tile[data-slot=a]{--fill:var(--a);--ink:var(--a-ink)}  /* repeat for b, c, d, e */
.tile[data-slot=f]{--fill:var(--f);--ink:var(--f-ink);--chart:var(--glow)}
.tile[data-slot=n]{--fill:var(--n);--ink:var(--n-ink);--chart:var(--pop)}
.tile[data-slot=k]{--fill:var(--k);--ink:var(--k-ink);--chart:var(--glow)}
.t-head{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;position:relative;z-index:2}
.t-title{font-size:15px;font-weight:500;letter-spacing:.01em;text-transform:uppercase;line-height:1.1}
.t-title.accent{color:var(--chart)}
.t-sub{font-size:11px;color:var(--muted);margin-top:4px}
.big{font-weight:500;letter-spacing:-.045em;line-height:.9;white-space:nowrap;font-variant-numeric:tabular-nums}
.num{display:inline-block}
.chip{background:var(--ink);color:var(--fill);border:0;border-radius:999px;font-size:11px;font-weight:500;padding:6px 11px;display:inline-flex;align-items:center;gap:6px;white-space:nowrap}
.chip.glow{background:var(--chart);color:var(--fill)}
.menu{position:absolute;right:0;top:calc(100% + 6px);background:var(--ink);color:var(--fill);border-radius:16px;padding:6px;list-style:none;z-index:20;min-width:136px;transform-origin:top right}
.y-axis{display:flex;flex-direction:column;justify-content:space-between;font-size:11px;color:var(--muted)}
.y-axis span{height:0;display:flex;align-items:center}  /* labels sit exactly on their gridline */
```

**Top bar** (when the switcher is kept): title + one-line subtitle on the left; on the right a `--chrome` pill holding the 5 swatch buttons (32px circles, `conic-gradient(from 210deg, a 0 33.3%, b 0 66.6%, d 0)`, `aria-pressed`, the active one gets a 2px `--fg` ring via `::after`) and the palette name; then a round sun/moon toggle and a "Replay" pill. Build the swatches from `BENTO.palettes` in the static build script.

### 3. Tile anatomy

```html
<article class="tile w2" data-slot="b" data-tile="weekly">
  <div class="t-head">
    <div><h3 class="t-title">Analytics</h3><div class="big" style="font-size:68px"><span class="num" data-count="5.6" data-dec="1">5.6</span>K</div></div>
    <button class="chip" data-menu aria-haspopup="true" aria-expanded="false">This Week ⌄</button>
  </div>
  <!-- chart -->
</article>
```

Every animated number is a `<span class="num" data-count="…" data-dec="…">` that already contains its **final** value. Units (`%`, `K`, `+`) sit outside the span.

## Tile catalog

Pick the motif that matches the data, not the one that looks coolest. Each recipe gives the slot that works best, its structure, and its motion. Build repeated parts (bars, ticks, dots) with a small **classic** `<script>` that renders the final state, so the page is complete even if anime.js never loads.

1. **Hero %** (1×1, slot a). A chip delta top-right ("+0.12 (+0.23%)"); at the bottom an arrow icon + 76px number + muted caption. Motion: count-up; the arrow rises in with `outBack`; on hover the arrow bounces with `outElastic`.
2. **Key/value list** (1×1, slot k, title `accent`). 6–7 rows `display:flex;justify-content:space-between`, muted, fading out with `mask-image:linear-gradient(#000 30%,transparent 96%)`; row hover turns `--chart`. A round `--chart` "•••" button rotates the list (animate the `ul` up by one row, append the first `li`, reset y). Motion: rows stagger in from x −12.
3. **Barcode** (2×1, slot n). Big "+58k" top-right. A flex row 118px high, gap 6px, of rounded bars with growing `flex` values `[1,1,1.15,1.35,1.6,1.9,2.4,3.2,8.6]` in `color-mix(var(--chart) 48%, var(--fill))`; the last bar gets a 3px `--fill` handle line (`::after`), then a ghost bar (`--chart` 13%). Motion: `scaleY [0,1]` origin bottom, stagger 45; on hover a `scaleY` wave.
4. **Spline line** (2×1, slot k). Y-axis labels column (34px) + plot. Size the SVG's `viewBox` to the plot's **pixel** size at runtime (don't use `preserveAspectRatio="none"`, it distorts strokes and dots) and rebuild on resize with a ResizeObserver. Build a Catmull-Rom path (`cp1 = p1 + (p2−p0)/6`, `cp2 = p2 − (p3−p1)/6`), with gridlines in `--hair`, 3.5px `--chart` stroke and 3–4 dots (r5 plus an r9 halo at 22%). Hover: sample the path with `getPointAtLength` into a lookup table, then move a guide line, a hollow dot and a pill tooltip to the nearest x. Motion: animate `strokeDashoffset` from the total length to 0 (clear the dash afterwards), then dots `scale [0,1]` with `outBack`.
5. **Track bars** (2×2, slot b). 68px hero, a "This Week ⌄" dropdown, a y-axis 6K…0, 7 bars: pill track `color-mix(var(--ink) 17%, var(--fill))` (clamp 18–34px wide) with an ink fill `position:absolute;bottom:0` whose `height` is a percentage. Hovering the bars dims the others to .4 and pops a tooltip above the fill. Choosing a dropdown option tweens every `height` to new data (`outBack(1.4)`, stagger 45) and counts the hero from its current value.
6. **Tick gauge** (2×1, slot c). Legend dots top-left, dropdown top-right, gauge at the bottom center (`width:min(320px,62%)`, 88% on mobile). SVG `viewBox="0 0 320 168"`, 44 radial `<line>`s from r 94 to r 150 around (160,160), 5.5px round caps; filled ticks get `.on` (ink), the rest are ink at 24%. Add a callout circle plus a two-line "Achievement path" label at the boundary tick, and an HTML 52px % centered at the bottom. Motion: ticks `opacity/scale` stagger 16 (set `transform-box:view-box; transform-origin:160px 160px`); hover makes a scale wave; a data change pops only the ticks that flipped.
7. **Dot matrix** (2×1, slot n). 4 rows × 16 columns, `grid-template-columns:repeat(16,minmax(0,22px));justify-content:space-between`, octagon dots (`clip-path: polygon(30% 0,70% 0,100% 30%,100% 70%,70% 100%,30% 100%,0 70%,0 30%)`), filled from the bottom per column in `--chart`, empty in `--track`. Axis `1 5 10 15 20 25 30`. Motion: `scale [0,1]` with `stagger(16,{grid:[16,4]})`; on hover a ripple `stagger(24,{grid:[16,4],from:index})` (throttle about 260ms). Map each column to a real day or bucket; if the data has earlier periods, a click can step back through them.
8. **Concentric rings** (2×2, slot f). Title `accent`, a "See all" `chip glow`, SVG `viewBox 0 0 240 240` with 4 tracks (`--chart` 10%) and 4 arcs at r 108/89/70/51, stroke 11, `pathLength="100"`, `stroke-dasharray="100 100"`, `stroke-dashoffset = 100 − value`, `rotate(-90 120 120)`, colored `color-mix(var(--chart) 100|76|56|40%, var(--fill))`. Centered % in `--chart`, then a legend of 4 rows (pill swatch, name, value, hairline dividers). Hovering a legend row focuses that ring (others go to opacity .22, stroke 15) and counts the center to its value. Motion: dashoffset from 100, stagger 130.
9. **Activity ring** (1×1, slot d). Dashed track (`stroke-dasharray:2.4 1.6`, white at 45%) plus a solid near-white arc using the dashoffset technique; the % has a superscript unit; at the bottom "Updates" and a "See all" chip. Hover: the SVG rotates `+=360`.
10. **Growth bars** (1×1, slot e). 30px % top-right; 4 rounded bars, track `color-mix(var(--fill) 74%, #fff)`, fill `color-mix(var(--fill) 38%, #0d0b1e)`. Motion: `scaleY` from the bottom; hover makes an elastic bounce.
11. **Hatched progress** (2×1, slot a: the cobalt reference motif). Sentence-case 13px caption, 48px %, "+2.2%/month", a 56px round ink arrow button (↗ in `--fill`). Two rows of square-ish 34px bars: hatched segment `repeating-linear-gradient(135deg,var(--ink) 0 3.5px,transparent 3.5px 8.5px)` + tint segment (ink 38%) + solid ink segment, each row with its % on the right. Motion: segments `scaleX` from the left; the hatch marches on tile hover (CSS `background-position` keyframes); the arrow springs to 45°.
12. **Sankey flow** (2×1, slot c). 3 columns: source nodes (86px, `flex` proportional to value), an SVG middle, target nodes. Nodes are rounded 14px boxes in ink 9%; the dominant one is solid ink, the main target is lighter. Ribbons are stroked cubic paths (`M-8 y1 C W/2 y1, W/2 y2, W+8 y2`, stroke width 24–30): one pale (ink 20%), one solid ink, one `url(#hatch)` (a pattern with `fill:currentColor`, the SVG's `color:var(--ink)`). Compute the y values from node rects and recompute on resize. Hovering a node fades the unrelated ribbons to .18. Motion: ribbons draw in with dashoffset.
13. **AI assistant** (2×1, slot n). 30px sentence-case title; a canvas dotted blob filling the right ~64%: 1,200 Fibonacci-sphere points displaced by `sin(3x+t)+sin(4y+t)+sin(5z−t)` times `amp`, rotated, perspective-projected, drawn as 1–2px squares with depth alpha, in `--ink` with peaks in `--chart` (read both via `getComputedStyle(tile)` so it follows the palette). Pause it with an IntersectionObserver; draw one frame when motion is reduced. Bottom: a prompt pill (ink 6%) whose text types out questions about the user's actual data ("Why did Wednesday spike?") with a blinking caret, and a round `--a` wand button that skips to the next prompt and pulses `amp` (`.14 → .55 → .14`, `outElastic`).
14. **Add item / CTA** (2×1, slot k). "FOR MORE" + a small round `--c` plus button; a huge `clamp(52px,6.4vw,88px)` "+Add Item" in `--c`. Motion: `splitText` characters rise from `y:'110%'`; a wave on hover; the plus rotates `+=90` on a spring.

These recipes are shapes, not content: fill them with the user's own labels and numbers. A fitness export might become rings for move/exercise/stand, track bars for weekly steps and a hero % for a sleep score. Not every grid needs every motif; 3–4 different motifs repeated across 8–14 tiles reads as more designed than 14 different ones.

## Motion layer (anime.js v4)

Load it as an ES module after the static build. All animations go **from** a start value **to** the rendered final state, so content is never stuck hidden. Write v4 syntax only (`animate`, `ease:`, `x/y`, `stagger`, `onUpdate`); v3's `anime({targets})`, `easing:` and `direction:` don't exist in v4.

```html
<script type="module">
import { animate, stagger, utils, spring, createAnimatable, splitText } from 'https://cdn.jsdelivr.net/npm/animejs@4.5.0/+esm';
const B = window.BENTO, $ = (s,r=document)=>r.querySelector(s), $$ = (s,r=document)=>[...r.querySelectorAll(s)];
const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
const tiles = $$('.tile'), fmt = (v,d)=> d ? (+v).toFixed(d) : String(Math.round(v));   // never zero-pad

function countUp(el, to, { from = 0, duration = 1400, delay = 0 } = {}) {
  const dec = +(el.dataset.dec || 0); el.dataset.count = to;
  if (reduce) { el.textContent = fmt(to, dec); return; }
  const o = { v: from }; el.textContent = fmt(from, dec);
  return animate(o, { v: to, duration, delay, ease: 'out(4)', onUpdate: () => (el.textContent = fmt(o.v, dec)) });
}
const intros = { /* tileName(t, delay) { countUp each .num, then the chart's own intro from the catalog } */ };

function intro() {
  B.layoutAll?.();                               // re-measure SVG charts first (pixel viewBoxes)
  if (reduce) { document.documentElement.classList.remove('pre-anim'); return; }
  utils.set(tiles, { opacity: 0 }); document.documentElement.classList.remove('pre-anim');
  const mid = (tiles.length - 1) / 2;
  animate(tiles, { opacity:[0,1], y:[30,0], scale:[.94,1], duration:950, ease:'out(4)', delay: stagger(65, { from:'center' }) });
  tiles.forEach((t, i) => intros[t.dataset.tile]?.(t, 220 + Math.abs(i - mid) * 65));
}

// Mouse-only tilt (max ~3.5°, ~2.2° on 2×2)
if (!reduce) tiles.forEach((t) => {
  const tilt = createAnimatable(t, { rotateX: 600, rotateY: 600, ease: 'out(3)' });
  t.addEventListener('pointermove', (e) => { if (e.pointerType !== 'mouse') return;
    const r = t.getBoundingClientRect(), k = t.classList.contains('h2') ? 2.2 : 3.5;
    tilt.rotateY(((e.clientX - r.left) / r.width - .5) * k); tilt.rotateX(-((e.clientY - r.top) / r.height - .5) * k); });
  t.addEventListener('pointerleave', () => { tilt.rotateX(0); tilt.rotateY(0); });
});

// Palette + theme morph: tween every CSS var in JS (robust), plus a ripple from the clicked control
let cur = B.computeVars(B.state.p, B.state.mode), morph = null;
function morphTo(p, mode, originEl) {
  const target = B.computeVars(p, mode), from = { ...cur };
  B.state.p = p; B.state.mode = mode; B.save(); document.documentElement.dataset.mode = mode;
  if (reduce) { B.applyVars(target); cur = target; return; }
  morph?.pause(); const o = { t: 0 };
  morph = animate(o, { t: 1, duration: 720, ease: 'inOut(3)', onUpdate: () => {
    const v = {}; for (const k in target) v[k] = B.mix(from[k], target[k], o.t); B.applyVars(v); cur = v; } });
  const r = originEl.getBoundingClientRect(), ox = r.left + r.width / 2, oy = r.top + r.height / 2;
  animate(tiles, { scale: [{ to: .965, duration: 220 }, { to: 1, duration: 650, ease: 'outElastic(1, .6)' }],
    delay: (el) => { const b = el.getBoundingClientRect(); return Math.hypot(b.left + b.width/2 - ox, b.top + b.height/2 - oy) * .35; } });
}
// wire: swatch click → morphTo(i, B.state.mode, swatch) + update aria-pressed + palette name (fade/slide in)
//       theme button → morphTo(B.state.p, other mode, button) + icon spin (rotate [-120,0], scale [.4,1])
//       replay button → intro()
document.fonts?.ready ? document.fonts.ready.then(intro) : intro();
</script>
```

**Dropdown chips:** a button with `data-menu` inside a `.menu-wrap`; on click, close the other menus and open this one (`opacity [0,1]`, `scale [.88,1]`, items stagger in, chevron rotates 180°). Picking an item sets `aria-checked`, updates the chip label and calls a handler that tweens the tile's data. Close menus on an outside click or Escape.

**Motion vocabulary:** entrances use `out(4)`/`outExpo`; things that grow (bars, segments) use `outBack(1.2–1.6)`; hover replies are keyframes like `[{to: 1.1, duration: 180}, {to: 1, duration: 600, ease: 'outElastic(1,.5)'}]`; toggles use `spring({ bounce: .5 })`. Keep hover reactions under about 1s and never loop anything forever except the blob and the caret.

**Reduced motion:** every function checks `reduce` and jumps to the final state; the CSS also turns off the hatch march and the caret blink under `@media (prefers-reduced-motion: reduce)`.

## Gotchas

- `color-mix(in oklab, …)` drives all derived tones. Keep it; it's what lets one palette swap recolor every chart.
- Define each tile's `--fill`/`--ink` on the tile itself (via `data-slot`), and the derived vars on `.tile`, so `var()` resolves per tile.
- SVG `<pattern>` contents inherit from the pattern's ancestors, so set `color` on the `<svg>` that contains it.
- Measure SVG charts after fonts load and again on resize. A chart measured at width 0 ends up with an empty path; guard with `if (!rect.width) return`.
- Use `strokeDashoffset` with an explicit dasharray (or `pathLength="100"`) for line, ring and ribbon drawing, then clear the dasharray when done so resizes don't break.
- `scaleY`/`scaleX` grow animations need `transform-origin: bottom` / `left`.
- Contrast: titles on colored tiles use ink, never the fill's own hue. Check light tiles (butter, cream, lemon) in both modes.

## React / Next.js

Keep the same CSS (a global stylesheet or CSS module) and palette engine (run `computeVars`/`applyVars` in a tiny inline script in `layout.tsx` to avoid a flash). Make each tile a component and put the motion in one `'use client'` wrapper: create everything inside `createScope({ root, mediaQueries: { reduce: '(prefers-reduced-motion: reduce)' } })` in `useEffect`, and call `scope.revert()` on cleanup. Render final values on the server; animate from start values on the client.

## Finish

Tell the user which palette and mode it starts in; list the tiles with the data source (and date) behind each one; name any tile you left out because the data wasn't there; and point out what to try (swatches, dark toggle, dropdowns, hovers, the wand). Offer to adjust the tiles or palette, or to wire in more data.
