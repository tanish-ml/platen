# OpenStudio LLM Benchmark Report

- **Provider:** `OfflineOracleProvider (Simulated 1-Shot + Self-Repair)`
- **Tasks Executed:** 18
- **1-Shot Pass Rate:** 10/18 (55.6%)
- **Self-Repaired Pass Rate:** 18/18 (100.0%)
- **Total Wall Time:** 1292.3 ms
- **Estimated Tokens:** 4148

| ID | Category | Task | 1-Shot | Repaired | Turns | Exceptions Caught | Time (ms) | Tokens |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- | ---: | ---: |
| C1 | Canvas | Gradient Hero Card & WCAG Contrast | FAIL | PASS | 2 | `OS-E003:ContrastError` | 219.0 | 358 |
| C2 | Canvas | Rotated Accent Badge & Bounds Repair | FAIL | PASS | 2 | `OS-E001:SpatialBoundsError` | 13.6 | 354 |
| C3 | Canvas | Distributed 3-Card Row Without Overlap | FAIL | PASS | 2 | `OS-E002:LayerOverlapError` | 18.5 | 406 |
| C4 | Canvas | BrandTheme, GroupLayer Alignment & SVG Export | PASS | PASS | 1 | `None` | 26.9 | 152 |
| C5 | Canvas | Auto-Fit Typography (fit_text_to_box) & Locked Layer Repair | FAIL | PASS | 2 | `OS-E201:InvalidTransactionError` | 19.4 | 344 |
| C6 | Canvas | Focal-Point Cover Cropping & Extended Blend Modes | PASS | PASS | 1 | `None` | 53.7 | 186 |
| D1 | Document | A4 Report with Native Bar Chart & Callout | PASS | PASS | 1 | `None` | 45.2 | 121 |
| D2 | Document | Markdown-to-Document Compiler with GFM Table | PASS | PASS | 1 | `None` | 39.4 | 120 |
| D3 | Document | 16:9 Slide Deck Overflow Recovery | FAIL | PASS | 2 | `OS-E101:LayoutOverflowError` | 112.0 | 325 |
| D4 | Document | Editable Microsoft Word (.docx) Publishing Pipeline | PASS | PASS | 1 | `None` | 176.5 | 165 |
| D5 | Document | Smart Pagination: Auto-ToC, Orphan Prevention & Split Table | PASS | PASS | 1 | `None` | 170.1 | 169 |
| D6 | Document | Template Slot Hydration (fill_slots) with Live Canvas | PASS | PASS | 1 | `None` | 26.8 | 140 |
| T1 | Timeline | Keyframed Opacity & Easing Intro | PASS | PASS | 1 | `None` | 36.2 | 132 |
| T2 | Timeline | Track Overlap Detection & Self-Repair | FAIL | PASS | 2 | `OS-E301:TimelineOverlapError` | 33.5 | 247 |
| T3 | Timeline | Camera2D Rig, Kinetic Captions & Audio Sync Self-Repair | FAIL | PASS | 2 | `OS-E302:TimelineSyncError` | 191.0 | 342 |
| X1 | Cross-App | Zero-Copy Canvas Embedded in 16:9 Document Grid | PASS | PASS | 1 | `None` | 47.8 | 139 |
| X2 | Cross-App | 3-Way Pipeline: Canvas -> Timeline -> Document | PASS | PASS | 1 | `None` | 38.0 | 176 |
| X3 | Cross-App | Cross-App Embed Width Overflow Self-Repair | FAIL | PASS | 2 | `OS-E101:LayoutOverflowError` | 24.6 | 272 |
