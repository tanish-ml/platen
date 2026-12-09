# Changelog

All notable milestones of **OpenStudio (`openstudio-ai`)** are documented here.

## [1.0.0] — 2026-12-09

### Phases 0–5: Core Architecture & Foundations
- **Core (`openstudio.core`):** Deterministic 9-point `Rect`/`Anchor` geometry, shared Bitstream Vera TTF `FontRegistry`, atomic copy-on-write `VersionedStateGraph`, compiler-style exceptions (`OS-E000`–`OS-E201`), non-blocking WebSocket IPC, and `Session`.
- **Canvas (`openstudio.canvas`):** Headless Pillow/NumPy 2D compositor (`ShapeLayer`, `TextLayer`, `ImageLayer`), drop shadows, tonal adjustments, blend modes, declarative anchoring, and WCAG 2.1 contrast verification.
- **Document (`openstudio.document`):** Two-pass deterministic box-model layout solver (`A4`, `LETTER`, `16:9`), `Grid`, `Table`, zero-copy in-memory `CanvasEmbed`, ReportLab vector PDF, and `pypdfium2` PNG rasterization.
- **Desktop & Agent Kit:** Decoupled read-only `PySide6` viewport, NumPy-docstring JSON schema generator, golden recipes `01`–`03`, and self-repair evals.

### Phases 6–10: Expansion, MCP Server, Timeline & Benchmarks
- Added `undo()`/`redo()`/`diff_versions()`, `.osproj` save/load, gradients, rotation/scale transforms, `LayerFilter`, group distribution, native vector `Chart`, `Callout`, running headers/footers, and `Document.from_markdown()`.
- Added native stdio MCP server (`openstudio.mcp_server`) and unified `openstudio` CLI (`run`, `schemas`, `mcp`, `viewport`, `doctor`).
- Added Tool #3: `openstudio.Timeline` keyframed motion sequencer (`Track`, `Clip`, `Keyframe`, `Easing`, `Transition`, `TimelineOverlapError` `OS-E301`, GIF/PNG export, 3-way composability).
- Added multi-provider LLM benchmark harness (`agent_kit/benchmark_runner.py`) and upgraded `PySide6` Studio Inspector.

### Phases 11–14: Deep Production Engineering
- **Canvas:** `BrandTheme` presets (`midnight_pro`, `editorial_light`, `swiss_grid`, `warm_studio`), `GroupLayer`, `fit_text_to_box()`, focal-point `"cover"` cropping, extended blend modes (`soft_light`, `hard_light`, `difference`), `locked` layer protection, Retina 2x PNG, and vector SVG export.
- **Document:** Native editable `.docx` export (`python-docx`), `Heading.keep_with_next` orphan prevention, multi-page split `Table` (`repeat_header=True`), `PageBreak`, auto-numbered `TableOfContents`, and `fill_slots()` template hydration.
- **Timeline:** Headless H.264 `.mp4` export (`imageio-ffmpeg`), `Camera2D` virtual pan/zoom/rotation rig, kinetic `Caption` overlays + `.srt`, and `AudioCue` sync validation (`OS-E302`).
- **Studio & Evals:** Interactive Studio Workstation, MCP `export_artifact` + `list_brand_themes`, and expanded 18-task (`18/18`) benchmark suite.

### Phases 15–18: Competitive Feature Parity & Bidirectional Co-Editing
- **Canvas:** `FlexContainer` auto-layout (`row`/`column`/wrap/reflow), mixed-style `RichTextLayer` (`TextSpan`), vector `PathLayer` + `ArrowHead` (PNG & SVG), and NumPy `extract_image_palette()`.
- **Document:** Bidirectional `Document.from_docx()` ingestion, KPI `MetricStrip`, page `Footnote`, and clickable PDF/DOCX hyperlinks (`link_url`).
- **Timeline:** Sequential `Track.append_clip()` / `add_pause()` / ripple `set_clip_duration()`, PCM `AudioTrack` / `AudioClip` synthesis & `.wav` mixing into H.264+AAC `.mp4`, `render_waveform_canvas()`, `AnimatedCounterClip` & `AnimatedChartClip`, and `render_frames_parallel()`.
- **Studio Workstation:** Bidirectional click-and-drag layer snapping, live property spinboxes, runnable Python code emitter (`desktop_app/code_emitter.py`), and Golden Recipe `05_studio_showcase.py`.

### Phases 19–22: Security Hardening, Performance, Preflight & Release
- **Security:** AST-validated, path-jailed, timeout-enforced `SafeScriptExecutor` (`OS-E601`), LRU `SessionManager`, and `openstudio init-mcp` CLI config generator.
- **Performance & Typography:** Content-addressed `RenderCache` wired into `CanvasRenderer` and `Timeline`, plus `FontRegistry.register_font()` / `register_font_dir()`, OS font discovery, and `canvas.assert_glyphs_supported()` (`OS-E005`).
- **Publishing QA:** Automatic cross-page `Paragraph` / `BulletList` flow splitting, `keep_together` visual blocks, and `doc.preflight_audit()` (`OS-W101`–`OS-W105`).
- **Release:** Packaged as `openstudio-ai` v1.0.0 under Apache-2.0 with GitHub Actions CI, `CONTRIBUTING.md`, and `SECURITY.md`.

### Phases 23–26: Rust Native Accelerator, Pro Vector/Math Drawing, Photoshop/Canva Suite & Documentation
- **Rust Native Accelerator (`rust_core/`, `openstudio/core/accel.py`):** PyO3 + Rayon native extension crate with automatic pure-NumPy fallback (`accel_backend()`) for all 16 Photoshop blend modes, 256-entry RGB tone LUTs, linear-time separable box blur, cubic Bezier evaluation, and polygon bounds/area — verified to `atol=1` uint8 numerical parity.
- **Pro Vector & Pure-Math Drawing (`openstudio/canvas/vector.py`, `math_art.py`):** `VectorPath` with splines, arcs, 2D boolean ops (`union`, `subtract`, `intersect`, `xor`), `offset()`, `ConicGradient`, `PatternFill`, `TextOnPathLayer` (PNG + SVG `<textPath>`), and AST-whitelisted `SafeMathExpr` procedural builders (`add_parametric_curve`, `add_polar_curve`, `add_implicit_contour`, `add_lsystem`, `add_voronoi`).
- **Photoshop & Canva Compositing (`openstudio/canvas/adjustments.py`, `smart_design.py`):** Non-destructive `AdjustmentLayer` (`CurvesAdjustment`, `LevelsAdjustment`, `HSLAdjustment`, `GradientMapAdjustment`, global or clipped), all 16 `BlendMode` enum members, `LayerStyle` (`DropShadow`, `InnerShadow`, `OuterGlow`, `StrokeOutline`), `ClippingMask` (`clip_to`), `SmartPalette.from_seed()`, `canvas.add_collage_grid()`, and `TextLayer(auto_contrast_pill=True)`.
- **Showcase, Benchmark & Manuals:** Added Golden Recipes `06_math_vector_illustration.py` and `07_photoshop_compositing_poster.py`, expanded benchmark suite to **24 tasks (`24/24` 100%)**, rewrote comprehensive `README.md`, and created full step-by-step `USERMANUAL.md`.
