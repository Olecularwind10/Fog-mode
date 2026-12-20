# Bento Grid: Design Guidelines

Widget-tile bento grids: big rounded tiles, each one solid color, one huge number per tile, a small chart drawn in matching ink. Five palettes, light and dark mode, springy anime.js motion. Every number comes from your real data.

## Visual Style
- **Aesthetic**: Widget tiles, like iOS widgets blown up to dashboard size. Color blocking does the work.
- **Mood**: Confident, playful, poster-like. Bold but easy to read in a second.
- **Default**: Citrus Night palette, light mode.
- **Never**: gradients inside a tile, drop shadows, borders around tiles, glass effects.

## Color Palettes
Each palette fills six color slots (a to f), plus `pop` (chart color on white/neutral tiles) and `glow` (accent on dark tiles).

| Palette | a | b | c | d | e | f | pop | glow |
|---|---|---|---|---|---|---|---|---|
| **Citrus Night** (default) | #D4FF5A lime | #F2793A orange | #FBE78A butter | #93B4FB periwinkle | #9C8CF7 lavender | #1C2E1F forest | #1F9D55 | #CBFF4D |
| **Cobalt** | #0A64F5 | #6FA2FF | #C9DAFA | #A9C4FF | #3D3DF5 | #0B1B3F navy | #0A64F5 | #6FA2FF |
| **Forest** | #CBFF4D acid lime | #1F9D55 green | #F3EEDC cream | #BDEBCB mint | #3A5A3F moss | #14241A | #1F9D55 | #CBFF4D |
| **Sorbet** | #FF7A6B coral | #FFC2D1 blush | #FFF07A lemon | #A8F0D1 mint | #C9B6FF lilac | #2B1E3A plum | #FF7A6B | #FFC2D1 |
| **Mono Ember** | #FF5A1F | #E9DFCF sand | #D9CBB4 | #A3A39E ash | #3A3A3A graphite | #141414 | #FF5A1F | #FF5A1F |

### Light and dark mode
| Token | Light (default) | Dark |
|---|---|---|
| Page ground | gradient #D5D8DF → #BCC0CA | gradient #0B0B0C → #000000 |
| Neutral tile (`n`) | #FFFFFF | #1A1A1A |
| Charcoal tile (`k`) | #161616 | #242424 |
| Page text | #121212 | #F4F4F2 |
| Muted page text | #5D6168 | #8C8C88 |
| Control pill background | #FFFFFF | #1A1A1A |

Colored tiles keep their hue in both modes. Only the ground, the neutral and charcoal tiles, and page text change.

### Color rules
- **One fill per tile.** Tiles that touch never share a color.
- **Ink**: text and charts on a tile use dark ink #141414 when the fill is light (relative luminance above 0.32), otherwise light ink #F7F7F5.
- **Supporting tones are ink mixed into the fill**: muted text 55%, chart tracks 11–17%, hairlines 15%. Use `color-mix(in oklab, …)` so every chart recolors with the palette.
- **Dark tiles** (forest/navy/plum `f`, charcoal `k`) use `glow` for titles and charts. **Neutral tiles** use `pop`.
- Mix in 2–3 neutral and 2–3 charcoal tiles so the colored tiles have room to breathe.

## Typography
- **Font**: Satoshi (Fontshare), weights 400 / 500 / 700. General Sans or Inter Display work as fallbacks.
- **Hero numbers**: weight 500, letter-spacing -0.045em, line-height 0.9, tabular numerals. About 68–76px in 1×1 and 2×2 tiles, 40–48px in 2×1 headers.
- **Tile titles**: UPPERCASE, 15px, weight 500, letter-spacing 0.01em.
- **Sub-labels**: 11px, muted ink ("In the past 7 days", or an "as of" date).
- **Axis labels**: 11–12px, regular, muted.
- **Numbers**: never zero-pad (1, 5, 10 and 2 / 57, not 01, 05).

## Layout
- **Grid**: 4 columns, 232px rows, 20px gap, max width 1240px, centered, `grid-auto-flow: dense`.
- **Tile sizes**: 1×1, 2×1 and 2×2. Use at most two 2×2 tiles per grid.
- **Tile count**: 8–14. Past that it turns into noise.
- **Tile padding**: 22px top/bottom, 24px sides.
- **Responsive**: 2 columns at 1100px and below; 1 column at 640px and below (1×1 tiles 224px min height, 2×2 tiles 460px).
- **Top bar** (optional): title + subtitle on the left; palette swatches, light/dark toggle and a Replay button on the right.

## Shape and Depth
- **Tile radius**: 30px.
- **Chips, buttons, bar tracks**: full pill (999px).
- **Hatched progress segments**: square-ish (0–4px).
- **Depth**: flat. Contrast between tile and ground is the only depth. No shadows, no borders.
- **Dividers**: 1px hairlines inside legends only. Never a colored left border or bar to mark a state; use tint, weight or color.

## Controls
- **Delta chip**: small ink pill with fill-colored text ("+0.12 (+0.23%)").
- **Dropdown chip**: ink pill, "This Week ⌄". It opens a rounded ink menu, and the active item gets a dot.
- **Arrow button**: 56px ink circle with a thin ↗ in the tile color.
- **Dot button**: 28px circle in the accent color with "•••".
- **Palette swatch**: 32px circle split three ways (a / b / d). The active one gets a 2px ring.
- **Icons**: thin line icons, 1.5–2px stroke, round caps.

## Chart Types
Pick the chart that fits the data's shape:
- **Hero %**: arrow + giant number, delta chip, caption. Good for a single headline stat.
- **Key/value list**: rows fading out toward the bottom. Good for breakdowns like devices or sources.
- **Barcode**: rounded bars widening left to right, a light handle line on the last bar, a ghost track. Good for momentum.
- **Spline line**: smooth curve with glowing dot markers, hairline gridlines, hover readout. Good for trends.
- **Track bars**: pill tracks (ink at 17%) with ink fills rising from the bottom, plus a dropdown to switch periods. Good for daily or weekly values.
- **Tick gauge**: semicircle of radial ticks, filled ticks in ink and the rest at 24%, with a callout. Good for progress toward a target.
- **Dot matrix**: 4×16 octagon dots filled from the bottom. Good for daily counts across a month.
- **Concentric rings**: 4 arcs in fading shades of one accent, plus a legend with pill swatches. Good for part-of-whole.
- **Activity ring**: a dashed track with a solid arc. Good for one completion %.
- **Growth bars**: 4 chunky bars, light track and deep fill.
- **Hatched progress**: striped + tint + solid segments. Good for actual vs projected.
- **Sankey flow**: sources → targets, with one pale, one solid and one hatched ribbon. Good for traffic or money flow.
- **AI tile**: dotted 3D blob plus a prompt pill that types questions about your data.
- **Add item / CTA**: huge "+Add Item" type in an accent color. It closes out the grid.

## Motion
Built with anime.js v4.
- **Entrance**: tiles stagger in from the grid center (opacity, y 30 → 0, scale .94 → 1).
- **Charts**: numbers count up; bars and segments grow; lines, rings and ribbons draw in.
- **Hover**: a mouse-only tilt up to about 3.5°, bar waves, dot ripples from the cursor, the arrow springs to 45°, ticks wave.
- **Controls**: dropdowns tween to the new period's data; palette and mode changes blend every color over 0.7s with a ripple across the tiles.
- **Easing**: `out(4)` for entrances, `outBack` for growing things, `outElastic` for hover replies, springs for toggles.
- **Reduced motion**: everything shows in its final state, with nothing moving.
- Content is always rendered in its final state first; JavaScript animates *from* a start value, so nothing gets stuck hidden.

## Data
- Every number on a tile comes from your real data: a file, pasted numbers, an API or a connected tool. No made-up values, trends or comparisons.
- Derived numbers (totals, averages, % change) are fine when they're simple math on real values.
- Missing a metric? Drop the tile instead of faking it. Only show sample numbers for a demo, and label them "Sample data".
- Dropdowns only offer periods that exist in the data. Bar charts start at zero. Show an "as of" date for snapshots.
- Zero, negative and empty values get a muted "No data yet" state instead of breaking the layout.

## Replication Notes
- One tile, one number. Everything else stays small and quiet.
- Let color carry the design. Keep tiles flat and keep touching tiles different colors.
- Use 3–4 chart types across the grid instead of 14 different ones.
- Check light tiles (butter, cream, lemon) in dark mode so they don't upstage the hero stat.
