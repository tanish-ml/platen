# OpenStudio LLM Benchmark Report

- **Provider:** `OfflineOracleProvider (Simulated 1-Shot + Self-Repair)`
- **Tasks Executed:** 56
- **1-Shot Pass Rate:** 45/56 (80.4%)
- **Self-Repaired Pass Rate:** 56/56 (100.0%)
- **Total Wall Time:** 17392.6 ms
- **Estimated Tokens:** 9905

| ID | Category | Task | 1-Shot | Repaired | Turns | Exceptions Caught | Time (ms) | Tokens |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- | ---: | ---: |
| C1 | Canvas | Gradient Hero Card & WCAG Contrast | FAIL | PASS | 2 | `OS-E003:ContrastError` | 136.7 | 367 |
| C2 | Canvas | Rotated Accent Badge & Bounds Repair | FAIL | PASS | 2 | `OS-E001:SpatialBoundsError` | 10.1 | 358 |
| C3 | Canvas | Distributed 3-Card Row Without Overlap | FAIL | PASS | 2 | `OS-E002:LayerOverlapError` | 13.6 | 410 |
| C4 | Canvas | BrandTheme, GroupLayer Alignment & SVG Export | PASS | PASS | 1 | `None` | 19.4 | 152 |
| C5 | Canvas | Auto-Fit Typography (fit_text_to_box) & Locked Layer Repair | FAIL | PASS | 2 | `OS-E201:InvalidTransactionError` | 27.3 | 350 |
| C6 | Canvas | Focal-Point Cover Cropping & Extended Blend Modes | PASS | PASS | 1 | `None` | 28.6 | 186 |
| D1 | Document | A4 Report with Native Bar Chart & Callout | PASS | PASS | 1 | `None` | 23.6 | 121 |
| D2 | Document | Markdown-to-Document Compiler with GFM Table | PASS | PASS | 1 | `None` | 20.4 | 120 |
| D3 | Document | 16:9 Slide Deck Overflow Recovery | FAIL | PASS | 2 | `OS-E101:LayoutOverflowError` | 63.2 | 329 |
| D4 | Document | Editable Microsoft Word (.docx) Publishing Pipeline | PASS | PASS | 1 | `None` | 83.7 | 165 |
| D5 | Document | Smart Pagination: Auto-ToC, Orphan Prevention & Split Table | PASS | PASS | 1 | `None` | 98.5 | 169 |
| D6 | Document | Template Slot Hydration (fill_slots) with Live Canvas | PASS | PASS | 1 | `None` | 14.9 | 140 |
| T1 | Timeline | Keyframed Opacity & Easing Intro | PASS | PASS | 1 | `None` | 15.2 | 132 |
| T2 | Timeline | Track Overlap Detection & Self-Repair | FAIL | PASS | 2 | `OS-E301:TimelineOverlapError` | 14.4 | 252 |
| T3 | Timeline | Camera2D Rig, Kinetic Captions & Audio Sync Self-Repair | FAIL | PASS | 2 | `OS-E302:TimelineSyncError` | 64.0 | 346 |
| X1 | Cross-App | Zero-Copy Canvas Embedded in 16:9 Document Grid | PASS | PASS | 1 | `None` | 18.9 | 139 |
| X2 | Cross-App | 3-Way Pipeline: Canvas -> Timeline -> Document | PASS | PASS | 1 | `None` | 13.6 | 176 |
| X3 | Cross-App | Cross-App Embed Width Overflow Self-Repair | FAIL | PASS | 2 | `OS-E101:LayoutOverflowError` | 10.9 | 276 |
| V1 | Vector & Math | Boolean VectorPath Ring with ConicGradient | PASS | PASS | 1 | `None` | 15.3 | 128 |
| V2 | Vector & Math | Pure-Math Parametric, Polar & Voronoi Composition | PASS | PASS | 1 | `None` | 20.7 | 120 |
| V3 | Vector & Math | Unsafe Math Expression Self-Repair + Text-on-Path | FAIL | PASS | 2 | `ValueError` | 9.0 | 295 |
| P1 | Photoshop & Canva | SmartPalette Collage Grid with Auto-Contrast Pill | PASS | PASS | 1 | `None` | 14.9 | 177 |
| P2 | Photoshop & Canva | Non-Destructive Clipped GradientMap & LayerStyle | PASS | PASS | 1 | `None` | 14.7 | 199 |
| P3 | Photoshop & Canva | Invalid Harmony Self-Repair + ClippingMask Spotlight | FAIL | PASS | 2 | `ValueError` | 7.2 | 344 |
| S1 | v2.0 Styles & Primitives | Per-Line Centered Text Alignment + Self-Centering Pill | PASS | PASS | 1 | `None` | 14.7 | 142 |
| S2 | v2.0 Styles & Primitives | Style.remix() Clash-Guarded Composition + MeshGradient | PASS | PASS | 1 | `None` | 18.7 | 178 |
| S3 | v2.0 Styles & Primitives | LaunchPoster Dual-API Archetype Build | PASS | PASS | 1 | `None` | 61.2 | 120 |
| S4 | v2.0 Styles & Primitives | Local MeshGradient Contrast Self-Repair (OS-E003) | FAIL | PASS | 2 | `OS-E003:ContrastError` | 19.6 | 304 |
| H1 | v2.0 Hybrid & Packs | HtmlBlock with <os-icon> Expansion | PASS | PASS | 1 | `None` | 787.5 | 124 |
| H2 | v2.0 Hybrid & Packs | LatexBlock Offline-Safe Math Rendering | PASS | PASS | 1 | `None` | 813.0 | 120 |
| H3 | v2.0 Hybrid & Packs | Design Directive Precedence + TelemetryHeroBanner | PASS | PASS | 1 | `None` | 76.2 | 120 |
| H4 | v2.0 Hybrid & Packs | Advisory verify_visual() Offline Skip Check | PASS | PASS | 1 | `None` | 53.4 | 120 |
| M1 | v2.0 Charts & Manim | Style-Locked BarChart from NumPy Matrix | PASS | PASS | 1 | `None` | 19.4 | 120 |
| M2 | v2.0 Charts & Manim | ConfusionMatrix & RocCurve ML Visualizer | PASS | PASS | 1 | `None` | 13.6 | 120 |
| M3 | v2.0 Charts & Manim | ManimClip + Beat-Synced Audio Timeline | PASS | PASS | 1 | `None` | 24.4 | 136 |
| M4 | v2.0 Charts & Manim | ProductTeaserMotion Archetype Build | PASS | PASS | 1 | `None` | 611.2 | 120 |
| Q1 | v2.0 Markdown & QA | Unified Markdown with Code, Callout & Display Math | PASS | PASS | 1 | `None` | 756.6 | 120 |
| Q2 | v2.0 Markdown & QA | ExecutiveBrief Template + Direct ndarray Table | PASS | PASS | 1 | `None` | 52.7 | 120 |
| Q3 | v2.0 Markdown & QA | Single-Source Multi-Aspect reformat() to 16:9 | PASS | PASS | 1 | `None` | 85.9 | 120 |
| Q4 | v2.0 Markdown & QA | Visual QA Contact Sheet & Pixel Diff Regression | PASS | PASS | 1 | `None` | 9.1 | 120 |
| V3_1 | v3.0 Spatial Compiler & Blocks | plan_design() + Inline <os-motif> & <os-chart> Bridge | PASS | PASS | 1 | `None` | 801.1 | 134 |
| V3_2 | v3.0 Spatial Compiler & Blocks | Transactional Canvas.auto_fix() Contrast & Bounds Repair | PASS | PASS | 1 | `None` | 49.5 | 120 |
| V3_3 | v3.0 Spatial Compiler & Blocks | Native typst-py + Offline MiTeX PDF Compilation | PASS | PASS | 1 | `None` | 801.4 | 120 |
| V3_4 | v3.0 Spatial Compiler & Blocks | Declarative Scene.from_spec() Semantic Block Poster | PASS | PASS | 1 | `None` | 797.8 | 120 |
| V3_5 | v3.0 Spatial Compiler & Blocks | Vector SVG LineChart with Confidence Band & FacetGrid | PASS | PASS | 1 | `None` | 19.8 | 143 |
| V3_6 | v3.0 Spatial Compiler & Blocks | Choreographed Motion Timeline with Spring Stagger | PASS | PASS | 1 | `None` | 3919.3 | 182 |
| V35_1 | v3.5 Craft & Determinism | Cross-Canvas id='main_html' Cache Isolation | PASS | PASS | 1 | `None` | 1670.6 | 171 |
| V35_2 | v3.5 Craft & Determinism | Non-Negative Y-Axis Clamping & <os-chart> Inner JSON | PASS | PASS | 1 | `None` | 15.5 | 120 |
| V35_3 | v3.5 Craft & Determinism | tag_schema_summary(), 40+ Offline Icons & OS-W206 | PASS | PASS | 1 | `None` | 804.1 | 169 |
| V35_4 | v3.5 Craft & Determinism | Foreground-Motif OS-E002 Detection & auto_fix() Softening | PASS | PASS | 1 | `None` | 24.3 | 139 |
| V35_5 | v3.5 Craft & Determinism | Warm Multi-Canvas render_batch() Execution | PASS | PASS | 1 | `None` | 7.2 | 120 |
| V35_6 | v3.5 Craft & Determinism | Parametric Hero <os-illustration> Rendering | PASS | PASS | 1 | `None` | 825.2 | 120 |
| V35_7 | v3.5 Craft & Determinism | Bundled SIL OFL Display Fonts & Optical fit-text | PASS | PASS | 1 | `None` | 833.3 | 135 |
| V35_8 | v3.5 Craft & Determinism | Editorial Chart hlines, vlines, vspans & Unit Formatting | PASS | PASS | 1 | `None` | 20.5 | 130 |
| V35_9 | v3.5 Craft & Determinism | SlopeChart & Heatmap Editorial Vector Charts | PASS | PASS | 1 | `None` | 1758.0 | 172 |
| V35_10 | v3.5 Craft & Determinism | Scene.from_spec() 2.0 (17 Blocks) + Spec-to-Typst Bridge | PASS | PASS | 1 | `None` | 868.6 | 155 |
