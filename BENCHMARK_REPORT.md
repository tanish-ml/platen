# OpenStudio LLM Benchmark Report

- **Provider:** `OfflineOracleProvider (Simulated 1-Shot + Self-Repair)`
- **Tasks Executed:** 40
- **1-Shot Pass Rate:** 29/40 (72.5%)
- **Self-Repaired Pass Rate:** 40/40 (100.0%)
- **Total Wall Time:** 7582.1 ms
- **Estimated Tokens:** 7639

| ID | Category | Task | 1-Shot | Repaired | Turns | Exceptions Caught | Time (ms) | Tokens |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- | ---: | ---: |
| C1 | Canvas | Gradient Hero Card & WCAG Contrast | FAIL | PASS | 2 | `OS-E003:ContrastError` | 223.8 | 367 |
| C2 | Canvas | Rotated Accent Badge & Bounds Repair | FAIL | PASS | 2 | `OS-E001:SpatialBoundsError` | 15.0 | 358 |
| C3 | Canvas | Distributed 3-Card Row Without Overlap | FAIL | PASS | 2 | `OS-E002:LayerOverlapError` | 31.2 | 410 |
| C4 | Canvas | BrandTheme, GroupLayer Alignment & SVG Export | PASS | PASS | 1 | `None` | 22.2 | 152 |
| C5 | Canvas | Auto-Fit Typography (fit_text_to_box) & Locked Layer Repair | FAIL | PASS | 2 | `OS-E201:InvalidTransactionError` | 62.2 | 350 |
| C6 | Canvas | Focal-Point Cover Cropping & Extended Blend Modes | PASS | PASS | 1 | `None` | 51.9 | 186 |
| D1 | Document | A4 Report with Native Bar Chart & Callout | PASS | PASS | 1 | `None` | 52.5 | 121 |
| D2 | Document | Markdown-to-Document Compiler with GFM Table | PASS | PASS | 1 | `None` | 41.8 | 120 |
| D3 | Document | 16:9 Slide Deck Overflow Recovery | FAIL | PASS | 2 | `OS-E101:LayoutOverflowError` | 112.1 | 329 |
| D4 | Document | Editable Microsoft Word (.docx) Publishing Pipeline | PASS | PASS | 1 | `None` | 142.0 | 165 |
| D5 | Document | Smart Pagination: Auto-ToC, Orphan Prevention & Split Table | PASS | PASS | 1 | `None` | 262.5 | 169 |
| D6 | Document | Template Slot Hydration (fill_slots) with Live Canvas | PASS | PASS | 1 | `None` | 33.9 | 140 |
| T1 | Timeline | Keyframed Opacity & Easing Intro | PASS | PASS | 1 | `None` | 32.5 | 132 |
| T2 | Timeline | Track Overlap Detection & Self-Repair | FAIL | PASS | 2 | `OS-E301:TimelineOverlapError` | 32.1 | 252 |
| T3 | Timeline | Camera2D Rig, Kinetic Captions & Audio Sync Self-Repair | FAIL | PASS | 2 | `OS-E302:TimelineSyncError` | 117.4 | 346 |
| X1 | Cross-App | Zero-Copy Canvas Embedded in 16:9 Document Grid | PASS | PASS | 1 | `None` | 40.2 | 139 |
| X2 | Cross-App | 3-Way Pipeline: Canvas -> Timeline -> Document | PASS | PASS | 1 | `None` | 28.4 | 176 |
| X3 | Cross-App | Cross-App Embed Width Overflow Self-Repair | FAIL | PASS | 2 | `OS-E101:LayoutOverflowError` | 17.8 | 276 |
| V1 | Vector & Math | Boolean VectorPath Ring with ConicGradient | PASS | PASS | 1 | `None` | 32.5 | 128 |
| V2 | Vector & Math | Pure-Math Parametric, Polar & Voronoi Composition | PASS | PASS | 1 | `None` | 38.1 | 120 |
| V3 | Vector & Math | Unsafe Math Expression Self-Repair + Text-on-Path | FAIL | PASS | 2 | `ValueError` | 18.2 | 295 |
| P1 | Photoshop & Canva | SmartPalette Collage Grid with Auto-Contrast Pill | PASS | PASS | 1 | `None` | 29.0 | 177 |
| P2 | Photoshop & Canva | Non-Destructive Clipped GradientMap & LayerStyle | PASS | PASS | 1 | `None` | 28.5 | 199 |
| P3 | Photoshop & Canva | Invalid Harmony Self-Repair + ClippingMask Spotlight | FAIL | PASS | 2 | `ValueError` | 7.5 | 344 |
| S1 | v2.0 Styles & Primitives | Per-Line Centered Text Alignment + Self-Centering Pill | PASS | PASS | 1 | `None` | 19.7 | 142 |
| S2 | v2.0 Styles & Primitives | Style.remix() Clash-Guarded Composition + MeshGradient | PASS | PASS | 1 | `None` | 32.6 | 174 |
| S3 | v2.0 Styles & Primitives | LaunchPoster Dual-API Archetype Build | PASS | PASS | 1 | `None` | 104.3 | 120 |
| S4 | v2.0 Styles & Primitives | Local MeshGradient Contrast Self-Repair (OS-E003) | FAIL | PASS | 2 | `OS-E003:ContrastError` | 43.6 | 300 |
| H1 | v2.0 Hybrid & Packs | HtmlBlock with <os-icon> Expansion | PASS | PASS | 1 | `None` | 1043.8 | 120 |
| H2 | v2.0 Hybrid & Packs | LatexBlock Offline-Safe Math Rendering | PASS | PASS | 1 | `None` | 1390.0 | 120 |
| H3 | v2.0 Hybrid & Packs | Design Directive Precedence + TelemetryHeroBanner | PASS | PASS | 1 | `None` | 166.5 | 120 |
| H4 | v2.0 Hybrid & Packs | Advisory verify_visual() Offline Skip Check | PASS | PASS | 1 | `None` | 105.3 | 120 |
| M1 | v2.0 Charts & Manim | Style-Locked BarChart from NumPy Matrix | PASS | PASS | 1 | `None` | 40.5 | 120 |
| M2 | v2.0 Charts & Manim | ConfusionMatrix & RocCurve ML Visualizer | PASS | PASS | 1 | `None` | 35.2 | 120 |
| M3 | v2.0 Charts & Manim | ManimClip + Beat-Synced Audio Timeline | PASS | PASS | 1 | `None` | 47.9 | 132 |
| M4 | v2.0 Charts & Manim | ProductTeaserMotion Archetype Build | PASS | PASS | 1 | `None` | 1118.9 | 120 |
| Q1 | v2.0 Markdown & QA | Unified Markdown with Code, Callout & Display Math | PASS | PASS | 1 | `None` | 1608.5 | 120 |
| Q2 | v2.0 Markdown & QA | ExecutiveBrief Template + Direct ndarray Table | PASS | PASS | 1 | `None` | 142.2 | 120 |
| Q3 | v2.0 Markdown & QA | Single-Source Multi-Aspect reformat() to 16:9 | PASS | PASS | 1 | `None` | 190.8 | 120 |
| Q4 | v2.0 Markdown & QA | Visual QA Contact Sheet & Pixel Diff Regression | PASS | PASS | 1 | `None` | 19.1 | 120 |
