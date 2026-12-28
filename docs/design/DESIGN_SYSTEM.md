# NIRWASTE Design System
Version 0.1.0 | Proposed | 2026-12-11

## Direction
Agricultural intelligence: editorial agricultural art direction carried by a precise operational ledger. The reader is a kitchen procurement operator who must see what will expire, what is needed, and which proposal needs a decision. Indonesian interface, sentence case, specific action labels. No decorative gradients, glass, glow, stock icons for "AI", equal metric cards, or badges that mark no state.

Dials: ENERGY 2, RHYTHM 2, MOTION 1. Sign-in alone uses ENERGY 3. The only motion is the mobile drawer and control feedback, and it stops under `prefers-reduced-motion`.

Two marks come from the supplied logo and carry fixed meaning:
- **Cut corner** (`--cut`): two opposite rounded corners, as in the logo mark. Reserved for the focal surface of a screen: sign-in photograph, decision panel, proposal, dialog, assistant request.
- **Diagonal hatch** (`--hatch-angle`): solid fill means recorded or usable; hatched fill means projected or unusable. Never decorative.

## Tokens
Source of truth: `apps/web/app/styles/tokens.css`. Stylesheets load in this order: tokens, base, shell, controls, data, screens.

| Token | Value | Purpose |
|---|---|---|
| canvas | #F3EFE3 | Page background |
| paper | #FCFAF4 | Tables, forms, dialogs |
| wash | #E9E6D4 | Tracks, hover, disabled |
| leaf-wash | #DFE8D3 | Success, submitted request |
| rule / rule-control | #D9D3C0 / #858169 | Dividers / control borders |
| ink / ink-muted | #1D231E / #50584F | Main / supporting text |
| forest / forest-hover / forest-deep | #14532D / #0E4122 / #10301F | Action / hover / navigation and decision panel |
| on-deep / on-deep-muted | #F3EFE3 / #B9C7B4 | Text on forest-deep |
| harvest | #C3CF7A | Accent on forest-deep only |
| series-history / series-forecast | #14532D / #7A7A1C | Chart lines, solid / dashed |
| terracotta / terracotta-wash | #A23E1C / #F5E0D3 | Expiry, error, destructive |
| amber / amber-wash | #7D5200 / #F6E8C3 | Pending, attention |

Calculated contrast (WCAG AA): ink on canvas 13.93, ink-muted on canvas 6.41, forest on canvas 7.93, control border on paper 3.77, forecast line on paper 4.35, terracotta on paper 6.21, amber on amber-wash 5.60, on-deep text 12.47, on-deep muted 8.12. Status always pairs an icon with words. Dark mode is deferred.

Manrope is the only operational face: headings, navigation, forms, tables and every metric, with tabular numerals. Fraunces is limited to the sign-in statement and heading, the overview sentence, and the assistant introduction. Page titles are 26px, section headings 18px, body 15px, tables 14px, captions 12.5px; key figures 34px. Controls use a 3px radius, surfaces 4px. Shadows are not used; dialogs separate with a backdrop.

## Typography and photography

The application serves both Latin variable fonts locally from `public/type`. The SIL Open Font License for each family is distributed beside its WOFF2 file. [Fraunces license](https://github.com/google/fonts/blob/main/ofl/fraunces/OFL.txt) and [Manrope license](https://github.com/google/fonts/blob/main/ofl/manrope/OFL.txt).

The sign-in photograph shows fresh vegetables, photographed by Scott Bauer for USDA Agricultural Research Service (K7246-9). The public-domain image is bundled in `public/photography/vegetables.jpg`. It illustrates the product domain and carries no claims about inventory or research outcomes. [Image credit and public-domain designation](https://commons.wikimedia.org/wiki/File:Vegetables.jpg).

## Layout
A 236px forest-deep rail holds the white lockup, active location, two navigation groups (Catatan operasional, Perencanaan) and the account. There is no desktop top bar. At 960px and below the rail becomes a drawer that takes focus, closes on Escape and returns focus to its trigger. Wide tables scroll inside their own region, with the row name fixed on phones. Interactive targets outside dense tables are at least 44px.

## Components
- Button: primary, secondary, destructive; pending state prevents repeat submission.
- Table: headers, units, right-aligned numerals, empty and error states.
- Stock bar: compares ingredients only within one unit; both quantities are printed beside it.
- Shelf life: first unusable date plus remaining days in words.
- Demand chart: solid history, dashed forecast in a hatched zone after a marked boundary, broken line on missing dates, table alternative. No interval unless validated.
- Metric: value, unit, period, provenance. A missing value reads "Tidak tersedia", never zero or a dash.
- Proposal: budget use, order lines, cost, supplier, arrival, unmet demand, projected expiry, limits, validity, then an explicit decision with a confirmation dialog.
- Assistant result: outcome, pending proposal, ordered tool steps with their evidence, limits, references. No fabricated citations, progress or internal prompts.
- Reference data that is still loading is labelled as loading, never as missing.

## Localization and provenance
Format dates in Asia/Jakarta, currency IDR via locale formatting, quantity in canonical item units with precision preserved. Do not aggregate unlike units or convert pieces to kg without verified conversion. Clearly label observed, forecast, projected and simulation values; show source and cutoff. Simulation labeling is a product requirement, not a developer disclaimer. Never imply approval places an order.

## State vocabulary
Loading, empty, unavailable, error, success, stale, infeasible, pending, approved, rejected. Distinguish missing inputs from no risk. A stale result can remain visible with its timestamp but cannot be approved until refreshed. Preserve entered form values after recoverable failures; no optimistic approval or stock updates before server confirmation.

## Verification
Check responsive layouts at 1440×900, 1280×720, 768×1024 and 390×844; keyboard-only navigation, accessible names, contrast, reduced motion, chart alternatives, loading/error/empty states and actual API integration. Use existing approved components rather than creating a second component system.

### NW-018 verification record (2026-12-13)
The rendered authenticated shell and operational pages were inspected at the default desktop viewport and at 390×844. The mobile drawer opened, exposed its navigation, and closed on Escape; operational tables stayed inside local horizontal scroll containers. The actual API-backed views preserved the server's unavailable values, item units and synthetic provenance. This verifies representative desktop/mobile rendering, not every specified 360/768/1440 breakpoint or a formal WCAG contrast audit; those checks remain for the broader accessibility review.

### Redesign verification record (2026-12-26)
See the record in `UI_SPECIFICATION.md` under "Agricultural intelligence redesign". Earlier records describe earlier interfaces.
