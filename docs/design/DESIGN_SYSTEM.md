# NIRWASTE Design System
Version 0.1.0 | Proposed | 2026-12-11

## Direction
Minimal, calm, data-first operational SaaS. Brand communicates prevention and resource efficiency, not recycling alone. Use the approved abstract logo when supplied; until then use a text wordmark. No invented logo asset. Indonesian interface by default; English source code and documentation. Use sentence case, concise action labels, and no decorative gradients, glass effects, or excessive cards.

## Tokens
| Token | Light value | Purpose |
|---|---|---|
| background | #F6F8F6 | App canvas |
| surface | #FFFFFF | Panels |
| foreground | #172821 | Main text |
| muted foreground | #52645B | Secondary text |
| border | #DCE4DF | Dividers |
| primary | #176B47 | Main action |
| primary foreground | #FFFFFF | Main action text |
| success | #166534 | Successful action |
| warning | #92400E | Risk requiring review |
| danger | #B91C1C | Critical / destructive |
| focus | #176B47 | Keyboard focus ring |

Use pale semantic backgrounds with dark semantic text; never use color alone. Verify actual contrast in rendered states against WCAG AA (4.5:1 normal text, 3:1 large text and relevant non-text controls). Dark mode is deferred. Use a single sans-serif family (system fallback), tabular numbers, 14px body, 12px secondary text, 20px section headings and 28px page titles. Spacing scale 4, 8, 12, 16, 24, 32, 48px. Panel radius 12px, controls 8px. Avoid shadows except overlays.

## Layout
Desktop: 232px sidebar, main area fluid with 24px padding, max content width 1440px. Tablet: compact navigation; mobile: drawer, single-column content, locally scrollable wide tables. No whole-page horizontal overflow at 360px. Use semantic landmarks, skip link, keyboard navigation, visible focus, labeled controls, and accessible dialogs with focus restoration. Touch targets aim for 44px.

## Components
Button: primary, secondary, destructive; pending state prevents repeat submission. Table: headers, units, filters, bounded pagination, empty and error states. Metric: label, value, unit, period, provenance; missing value uses em dash plus reason, not zero. Risk indicator: text plus icon; unknown is distinct from low. Chart: observed solid, forecast dashed, interval only when validated; provide textual/table alternative. Proposal panel: item lines, quantity, cost, arrival, constraints, residual risk, snapshot time, evidence link, status and explicit decision. Agent response: concise summary and structured tool results; no fabricated citations or exposed internal prompts.

## Localization and provenance
Format dates in Asia/Jakarta, currency IDR via locale formatting, quantity in canonical item units with precision preserved. Do not aggregate unlike units or convert pieces to kg without verified conversion. Clearly label observed, forecast, projected and simulation values; show source and cutoff. Simulation labeling is a product requirement, not a developer disclaimer. Never imply approval places an order.

## State vocabulary
Loading, empty, unavailable, error, success, stale, infeasible, pending, approved, rejected. Distinguish missing inputs from no risk. A stale result can remain visible with its timestamp but cannot be approved until refreshed. Preserve entered form values after recoverable failures; no optimistic approval or stock updates before server confirmation.

## Verification
Check responsive layouts at 360, 768 and 1440px; keyboard-only navigation, accessible names, contrast, reduced motion, chart alternatives, loading/error/empty states and actual API integration. Visual acceptance is not yet tested. Use existing approved components rather than creating a second component system.
