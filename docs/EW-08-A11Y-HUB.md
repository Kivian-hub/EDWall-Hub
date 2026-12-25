# EW-08 Hub accessibility without axe — ARIA/contrast summary

Date: 2026-12-25. Module: Hub. Scope: training-structural local candidate; no WCAG certification.

Probe: CDP Accessibility.getFullAXTree plus DOM/computed-style audit (no axe-core available locally; see EW-07 A11Y note). Tested Chrome 159.0.8154.113 and Edge 159.0.4402.78 on Windows 11 26300 x64; Portable/Server; EN/RU; light/dark; 1440 and 390 CSS px; all shipped Portable EDWall.html plus companion Standard.html/Audit.html.

## Results

- 48 UI states; 208 automated checks, 0 failed.
- Authority for names: browser accessibility tree (CDP) — 704 interactive AX nodes across states, 0 interactive nodes with empty accessible name. DOM labels include label-for; an initial DOM-only heuristic false positive (input #query) was corrected to honour label[for] before final result.
- Duplicate IDs: 0; visible controls without text/label: 0 in final run; horizontal overflow: 0.
- Computed contrast: 4,288 visible text/background pairs evaluated across the 48 states (repeated states included), 0 below 4.5:1 for normal text or 3:1 for large/bold text using WCAG relative-luminance formula and ancestor-background lookup. Disabled/hidden/aria-hidden and semi-transparent foregrounds excluded; this is not an exhaustive audit of pseudo-content/placeholders or every hover/focus combination.
- No page console errors in final run.

## Honest limits

- Not axe-core; no automated rule-set report claim.
- No live Narrator speech transcript / Windows UIA transcript completed in this slice; see EW-07 P1 narrated process check and EW-08 UIA note.
- Keyboard/focus visibility/order is covered separately by the existing accepted ui_probe (tab sequence, focus outline, Enter/ArrowDown, Escape cancel) on the candidate branch; not re-labelled as WCAG.
- No claim for unmeasured states or other browsers.

Evidence outside repository: Hub/.local/checks/ew08/a11y-run-result.json, a11y-results/*.json, a11y-screens (48 PNG), run-a11y.log/.exit; probe a11y_probe.cjs inside .local/checks/ew08 (not shipped).
