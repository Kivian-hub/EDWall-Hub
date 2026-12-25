# EW-07 · Accessibility and Atlas residual status — Hub

Date: 2026-12-25. Scope: Hub only; training-structural.

## Axe-core scan — unavailable, NOT RUN

Local search found only a LICENSE file in an axe-core-adjacent dependency cache; no runnable axe-core bundle was found locally. No download was made. The required axe-core scan (both themes, EN/RU, 1440/390, Portable+Server and Hub companion pages) is therefore **not completed** and no accessibility pass is claimed. Remaining action: run with an authorized local axe-core copy and fix serious/critical or record deviations.

## Live screen reader — not claimed

Windows Narrator exists on the host, but no live screen-reader session with verified speech output was performed for Hub in EW-07. This remains available-but-not-exercised/needs separate session; no NVDA/JAWS/WCAG claim. Existing ATLAS evidence (headless viewport/browser, DOM state/contrast/overflow) stays as previously reported with its limits.

## 200% zoom — not claimed in this slice

No true 200% browser zoom measurement was completed for Hub here. Do not claim it. Existing 390px viewport emulation and desktop viewport evidence remain valid only for those widths.

## Roles / other ATLAS residue

EW-07 Hub residual remains pending for true zoom200, live screen-reader session and non-coordinator role views. The accepted EW-06 Hub ATLAS report covered coordinator Server role and local standalone Portable; its skips (headless, clean-Windows Edge only, WSL Chromium only, no physical phone per user) are retained.

## Evidence pointers

Existing accepted EW-06 ATLAS evidence is preserved under Hub/.local/checks/ew06-atlas/ (outside Git); this EW-07 file records only that the residual tasks are not closed.
