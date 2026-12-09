# OpenStudio LLM Benchmark Report

- **Provider:** `OfflineOracleProvider (Simulated 1-Shot + Self-Repair)`
- **Tasks Executed:** 24
- **1-Shot Pass Rate:** 14/24 (58.3%)
- **Self-Repaired Pass Rate:** 24/24 (100.0%)
- **Total Wall Time:** 1471.7 ms
- **Estimated Tokens:** 5330

| ID | Category | Task | 1-Shot | Repaired | Turns | Exceptions Caught | Time (ms) | Tokens |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- | ---: | ---: |
| C1 | Canvas | Gradient Hero Card & WCAG Contrast | FAIL | PASS | 2 | `OS-E003:ContrastError` | 250.8 | 358 |
| C2 | Canvas | Rotated Accent Badge & Bounds Repair | FAIL | PASS | 2 | `OS-E001:SpatialBoundsError` | 15.1 | 354 |
| C3 | Canvas | Distributed 3-Card Row Without Overlap | FAIL | PASS | 2 | `OS-E002:LayerOverlapError` | 25.1 | 406 |
| C4 | Canvas | BrandTheme, GroupLayer Alignment & SVG Export | PASS | PASS | 1 | `None` | 22.1 | 152 |
| C5 | Canvas | Auto-Fit Typography (fit_text_to_box) & Locked Layer Repair | FAIL | PASS | 2 | `OS-E201:InvalidTransactionError` | 23.9 | 344 |
| C6 | Canvas | Focal-Point Cover Cropping & Extended Blend Modes | PASS | PASS | 1 | `None` | 56.0 | 186 |
| D1 | Document | A4 Report with Native Bar Chart & Callout | PASS | PASS | 1 | `None` | 50.6 | 121 |
| D2 | Document | Markdown-to-Document Compiler with GFM Table | PASS | PASS | 1 | `None` | 41.0 | 120 |
| D3 | Document | 16:9 Slide Deck Overflow Recovery | FAIL | PASS | 2 | `OS-E101:LayoutOverflowError` | 91.1 | 325 |
| D4 | Document | Editable Microsoft Word (.docx) Publishing Pipeline | PASS | PASS | 1 | `None` | 190.4 | 165 |
| D5 | Document | Smart Pagination: Auto-ToC, Orphan Prevention & Split Table | PASS | PASS | 1 | `None` | 188.3 | 169 |
| D6 | Document | Template Slot Hydration (fill_slots) with Live Canvas | PASS | PASS | 1 | `None` | 32.3 | 140 |
| T1 | Timeline | Keyframed Opacity & Easing Intro | PASS | PASS | 1 | `None` | 43.6 | 132 |
| T2 | Timeline | Track Overlap Detection & Self-Repair | FAIL | PASS | 2 | `OS-E301:TimelineOverlapError` | 35.3 | 247 |
| T3 | Timeline | Camera2D Rig, Kinetic Captions & Audio Sync Self-Repair | FAIL | PASS | 2 | `OS-E302:TimelineSyncError` | 128.2 | 342 |
| X1 | Cross-App | Zero-Copy Canvas Embedded in 16:9 Document Grid | PASS | PASS | 1 | `None` | 43.1 | 139 |
| X2 | Cross-App | 3-Way Pipeline: Canvas -> Timeline -> Document | PASS | PASS | 1 | `None` | 30.5 | 176 |
| X3 | Cross-App | Cross-App Embed Width Overflow Self-Repair | FAIL | PASS | 2 | `OS-E101:LayoutOverflowError` | 19.9 | 272 |
| V1 | Vector & Math | Boolean VectorPath Ring with ConicGradient | PASS | PASS | 1 | `None` | 36.7 | 123 |
| V2 | Vector & Math | Pure-Math Parametric, Polar & Voronoi Composition | PASS | PASS | 1 | `None` | 52.0 | 120 |
| V3 | Vector & Math | Unsafe Math Expression Self-Repair + Text-on-Path | FAIL | PASS | 2 | `ValueError` | 17.0 | 252 |
| P1 | Photoshop & Canva | SmartPalette Collage Grid with Auto-Contrast Pill | PASS | PASS | 1 | `None` | 29.0 | 171 |
| P2 | Photoshop & Canva | Non-Destructive Clipped GradientMap & LayerStyle | PASS | PASS | 1 | `None` | 36.3 | 199 |
| P3 | Photoshop & Canva | Invalid Harmony Self-Repair + ClippingMask Spotlight | FAIL | PASS | 2 | `ValueError` | 13.4 | 317 |
