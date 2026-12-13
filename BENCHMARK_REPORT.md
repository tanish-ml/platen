# OpenStudio LLM Benchmark Report

- **Provider:** `OfflineOracleProvider (Simulated 1-Shot + Self-Repair)`
- **Tasks Executed:** 46
- **1-Shot Pass Rate:** 35/46 (76.1%)
- **Self-Repaired Pass Rate:** 46/46 (100.0%)
- **Total Wall Time:** 12750.1 ms
- **Estimated Tokens:** 8474

| ID | Category | Task | 1-Shot | Repaired | Turns | Exceptions Caught | Time (ms) | Tokens |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- | ---: | ---: |
| C1 | Canvas | Gradient Hero Card & WCAG Contrast | FAIL | PASS | 2 | `OS-E003:ContrastError` | 144.3 | 367 |
| C2 | Canvas | Rotated Accent Badge & Bounds Repair | FAIL | PASS | 2 | `OS-E001:SpatialBoundsError` | 8.4 | 358 |
| C3 | Canvas | Distributed 3-Card Row Without Overlap | FAIL | PASS | 2 | `OS-E002:LayerOverlapError` | 13.8 | 410 |
| C4 | Canvas | BrandTheme, GroupLayer Alignment & SVG Export | PASS | PASS | 1 | `None` | 11.5 | 152 |
| C5 | Canvas | Auto-Fit Typography (fit_text_to_box) & Locked Layer Repair | FAIL | PASS | 2 | `OS-E201:InvalidTransactionError` | 26.3 | 350 |
| C6 | Canvas | Focal-Point Cover Cropping & Extended Blend Modes | PASS | PASS | 1 | `None` | 27.0 | 186 |
| D1 | Document | A4 Report with Native Bar Chart & Callout | PASS | PASS | 1 | `None` | 22.4 | 121 |
| D2 | Document | Markdown-to-Document Compiler with GFM Table | PASS | PASS | 1 | `None` | 21.4 | 120 |
| D3 | Document | 16:9 Slide Deck Overflow Recovery | FAIL | PASS | 2 | `OS-E101:LayoutOverflowError` | 65.8 | 329 |
| D4 | Document | Editable Microsoft Word (.docx) Publishing Pipeline | PASS | PASS | 1 | `None` | 78.9 | 165 |
| D5 | Document | Smart Pagination: Auto-ToC, Orphan Prevention & Split Table | PASS | PASS | 1 | `None` | 98.2 | 169 |
| D6 | Document | Template Slot Hydration (fill_slots) with Live Canvas | PASS | PASS | 1 | `None` | 15.2 | 140 |
| T1 | Timeline | Keyframed Opacity & Easing Intro | PASS | PASS | 1 | `None` | 16.6 | 132 |
| T2 | Timeline | Track Overlap Detection & Self-Repair | FAIL | PASS | 2 | `OS-E301:TimelineOverlapError` | 15.5 | 252 |
| T3 | Timeline | Camera2D Rig, Kinetic Captions & Audio Sync Self-Repair | FAIL | PASS | 2 | `OS-E302:TimelineSyncError` | 65.0 | 346 |
| X1 | Cross-App | Zero-Copy Canvas Embedded in 16:9 Document Grid | PASS | PASS | 1 | `None` | 19.6 | 139 |
| X2 | Cross-App | 3-Way Pipeline: Canvas -> Timeline -> Document | PASS | PASS | 1 | `None` | 15.1 | 176 |
| X3 | Cross-App | Cross-App Embed Width Overflow Self-Repair | FAIL | PASS | 2 | `OS-E101:LayoutOverflowError` | 10.3 | 276 |
| V1 | Vector & Math | Boolean VectorPath Ring with ConicGradient | PASS | PASS | 1 | `None` | 16.5 | 128 |
| V2 | Vector & Math | Pure-Math Parametric, Polar & Voronoi Composition | PASS | PASS | 1 | `None` | 21.0 | 120 |
| V3 | Vector & Math | Unsafe Math Expression Self-Repair + Text-on-Path | FAIL | PASS | 2 | `ValueError` | 8.6 | 295 |
| P1 | Photoshop & Canva | SmartPalette Collage Grid with Auto-Contrast Pill | PASS | PASS | 1 | `None` | 14.7 | 177 |
| P2 | Photoshop & Canva | Non-Destructive Clipped GradientMap & LayerStyle | PASS | PASS | 1 | `None` | 15.8 | 199 |
| P3 | Photoshop & Canva | Invalid Harmony Self-Repair + ClippingMask Spotlight | FAIL | PASS | 2 | `ValueError` | 6.8 | 344 |
| S1 | v2.0 Styles & Primitives | Per-Line Centered Text Alignment + Self-Centering Pill | PASS | PASS | 1 | `None` | 15.7 | 142 |
| S2 | v2.0 Styles & Primitives | Style.remix() Clash-Guarded Composition + MeshGradient | PASS | PASS | 1 | `None` | 17.4 | 178 |
| S3 | v2.0 Styles & Primitives | LaunchPoster Dual-API Archetype Build | PASS | PASS | 1 | `None` | 68.7 | 120 |
| S4 | v2.0 Styles & Primitives | Local MeshGradient Contrast Self-Repair (OS-E003) | FAIL | PASS | 2 | `OS-E003:ContrastError` | 19.5 | 304 |
| H1 | v2.0 Hybrid & Packs | HtmlBlock with <os-icon> Expansion | PASS | PASS | 1 | `None` | 790.2 | 124 |
| H2 | v2.0 Hybrid & Packs | LatexBlock Offline-Safe Math Rendering | PASS | PASS | 1 | `None` | 771.5 | 120 |
| H3 | v2.0 Hybrid & Packs | Design Directive Precedence + TelemetryHeroBanner | PASS | PASS | 1 | `None` | 84.1 | 120 |
| H4 | v2.0 Hybrid & Packs | Advisory verify_visual() Offline Skip Check | PASS | PASS | 1 | `None` | 57.8 | 120 |
| M1 | v2.0 Charts & Manim | Style-Locked BarChart from NumPy Matrix | PASS | PASS | 1 | `None` | 19.7 | 120 |
| M2 | v2.0 Charts & Manim | ConfusionMatrix & RocCurve ML Visualizer | PASS | PASS | 1 | `None` | 14.5 | 120 |
| M3 | v2.0 Charts & Manim | ManimClip + Beat-Synced Audio Timeline | PASS | PASS | 1 | `None` | 27.5 | 136 |
| M4 | v2.0 Charts & Manim | ProductTeaserMotion Archetype Build | PASS | PASS | 1 | `None` | 661.7 | 120 |
| Q1 | v2.0 Markdown & QA | Unified Markdown with Code, Callout & Display Math | PASS | PASS | 1 | `None` | 927.6 | 120 |
| Q2 | v2.0 Markdown & QA | ExecutiveBrief Template + Direct ndarray Table | PASS | PASS | 1 | `None` | 57.1 | 120 |
| Q3 | v2.0 Markdown & QA | Single-Source Multi-Aspect reformat() to 16:9 | PASS | PASS | 1 | `None` | 93.3 | 120 |
| Q4 | v2.0 Markdown & QA | Visual QA Contact Sheet & Pixel Diff Regression | PASS | PASS | 1 | `None` | 9.1 | 120 |
| V3_1 | v3.0 Spatial Compiler & Blocks | plan_design() + Inline <os-motif> & <os-chart> Bridge | PASS | PASS | 1 | `None` | 837.4 | 134 |
| V3_2 | v3.0 Spatial Compiler & Blocks | Transactional Canvas.auto_fix() Contrast & Bounds Repair | PASS | PASS | 1 | `None` | 46.6 | 120 |
| V3_3 | v3.0 Spatial Compiler & Blocks | Native typst-py + Offline MiTeX PDF Compilation | PASS | PASS | 1 | `None` | 878.4 | 120 |
| V3_4 | v3.0 Spatial Compiler & Blocks | Declarative Scene.from_spec() Semantic Block Poster | PASS | PASS | 1 | `None` | 849.5 | 120 |
| V3_5 | v3.0 Spatial Compiler & Blocks | Vector SVG LineChart with Confidence Band & FacetGrid | PASS | PASS | 1 | `None` | 26.1 | 143 |
| V3_6 | v3.0 Spatial Compiler & Blocks | Choreographed Motion Timeline with Spring Stagger | PASS | PASS | 1 | `None` | 5717.9 | 182 |
