## OpenStudio v2.0 — The Headless, Deterministic Design Runtime for AI Agents

* **Core Thesis:** A lean, headless, deterministic design runtime for AI agents—unifying **native Canva/Paint vector & raster primitives**, **pluggable HTML/CSS & offline-safe LaTeX**, **Pandas/NumPy/Scikit-learn charts**, and **Manim + Rust motion graphics** onto a **single NumPy/Rust RGBA compositing backplane** governed by compile-time spatial assertions (`OS-E001`–`OS-E008`).
* **Zero-Bloat Host-First Architecture ($\le$ 2 GB Desktop Budget):** Never bundle Chromium, Tectonic/TeX, Scikit-learn, Manim, or giant asset blobs into the core install. Probe the host laptop first for existing installations (`Chrome`/`Edge`, `TeX`/`Tectonic`, `FFmpeg`, `Manim`, `sklearn`) with deterministic headless flags, isolate optional Python bindings behind `pyproject.toml` extras (`openstudio[web]`, `openstudio[latex]`, `openstudio[ml]`, `openstudio[manim]`, `openstudio[desktop]`), and download vetted public open-source asset packs on demand via a SHA-256 pinned manifest (`~/.openstudio/packs/`).
* **Two-Mode Plug-and-Play Setup:** Eliminate multi-step configuration mazes with a **single-window 3-pane Studio** ($\le$ **2 GB** total footprint) supporting exactly two modes:
1. **Desktop App + MCP:** One-click auto-registration for Claude, Cursor, and Antigravity.
2. **Desktop App + Local AI:** Built-in prompt box wired directly to local Ollama, LM Studio, or OpenAI-compatible endpoints.



---

## Part 1 — Lean Core Runtime, Assertions, Core Design Primitives & 15 Signature Styles (Phases 1–5)
### Phase 1: Zero-Bloat Packaging, Host Tool Probing & Bundled Font Triad

* **Host-First Binary & Library Probing (`openstudio/core/probe.py` & `openstudio doctor`):**
* Automatically detect existing host installations of `Chrome`/`Edge`, `TeX`/`Tectonic`, `FFmpeg`, `Manim`, and `scikit-learn` before falling back to optional `pyproject.toml` extras or lightweight pure-Python fallbacks—avoiding duplicate multi-hundred-megabyte installs on disk.
* Keep the core package lean (pure Python + Pillow + ReportLab + Rust kernel) and enforce a strict **$\le$ 2 GB** total footprint budget for the packaged Desktop App.


* **Compact SIL OFL Three-Family Font Triad (`openstudio/assets/fonts/`):**
* Replace Bitstream Vera with **Inter** (Sans: Regular, Medium, SemiBold, Bold), **Source Serif 4** (Serif: Regular, Italic, SemiBold, Bold), and **JetBrains Mono** (Mono: Regular, Medium, Bold), plus **DejaVu Sans** strictly at the end of the fallback chain for Unicode arrows and math symbols (`→`, `Δ`, `✓`, `•`).
* Auto-register all bundled `.ttf` fonts on startup with semantic role aliases (`"sans"`, `"serif"`, `"mono"`) shared across Qt/Pillow rasterizers, `@font-face` CSS injection, and Manim themes.



### Phase 2: Backward-Compatible Assertions (`OS-E001`–`OS-E008`), Per-Line Alignment & Proportion Heuristics

* **Preserve V1 Error Codes + Add Readable Slugs:** Keep every V1 numeric code intact so existing prompts, tests, and MCP handlers remain 100% compatible, while pairing every code with a plain-English slug:
* `OS-E001 [BoundsOverflow]` — layer exceeds canvas/page safe bounds
* `OS-E002 [ElementOverlap]` — sibling elements collide
* `OS-E003 [LowContrast]` — WCAG contrast failure (extended to vector strokes & pill borders)
* `OS-E004 [LayerNotFound]` — referenced layer/target ID missing
* `OS-E005 [UnsupportedGlyph]` — missing font glyph (`glyph_index == 0`)
* `OS-E006 [CanvasOcclusion]` *(New)* — opaque layer covers `>= 85%` of canvas on top of earlier content
* `OS-E007 [SparseLayout]` *(New)* — foreground content occupies `< 15%` of canvas when `strict_layout=True`
* `OS-E008 [InvalidAsset]` *(New)* — corrupt, unreadable, or unsupported image/media asset
* `OS-E301 [TimelineOverlap]` / `OS-E302 [TimelineSync]` / `OS-E601 [SandboxSecurity]`


* **Per-Line Text Alignment Fix (`text_align` within `max_width`):**
* When `text_align` is `"center"` or `"right"` and `max_width` is set, compute each rendered line's horizontal offset inside `[x, x + max_width]` (`line_x = x + (max_width - line_w) / 2` for center; `x + max_width - line_w` for right) rather than aligning against the tight bounding box of the text block so centered poster headlines snap dead-center automatically.


* **Close All Live-Testing Blind Spots:**
* **True Multi-Line Wrapped Text Bounds (`OS-E002`):** Compute exact wrapped pixel height before running overlap checks so wrapped headlines never collide silently with subtitles.
* **Z-Order Compositing & Full-Canvas Occlusion (`OS-E006`):** Audit `Canvas.export_png()` and `export_artifact` compositing order and block accidental full-canvas background overwrites.
* **Pre-Render Glyph Coverage (`OS-E005`):** Verify every character against bundled fonts + symbol fallback before rasterization and suggest ASCII/Unicode replacements.
* **Vector & UI Stroke Contrast (`OS-E003`):** Audit primary `VectorPath` strokes, chart series, and pill borders against background luminance (`>= 3.0:1` WCAG 2.1 non-text contrast).
* **Dead-Space Density Guard (`OS-E007`):** Flag empty wireframe layouts (`< 15%` foreground coverage) when `strict_layout=True`.


* **Deterministic Visual Taste & Proportion Heuristics:**
* Add zero-latency layout quality checks alongside `OS-E001`–`OS-E008`—validating center-of-mass visual balance, consistent outer margins, and typographic scale hierarchy—so layouts avoid sterile wireframe proportions without needing slow VLM loops.


### Phase 3: Lean Native Design Primitives & Auto-Layout (`openstudio/canvas/creative.py`)

Build high-ROI, deterministic Python/Rust primitives tailored for AI graphic design—leaving complex curved text (`<textPath>`) and raster brush filters to `HtmlBlock` SVG/CSS in Phase 5:

* **Core Visual Primitives:**
  * **Smart Photo & Asset Frames (`ImageFrame`):** Aspect-ratio-safe `fit="cover" | "contain"` with rounded, pill, or polygon clip masks and built-in gradient scrims (`scrim="bottom" | "full"`) guaranteeing `OS-E003 [LowContrast]` compliance for overlaid text.
  * **Stickers & Stamps (`StickerLayer`):** Recolorable SVG stickers/badges with optional white die-cut outlines and drop shadows.
  * **Gradient Meshes (`MeshGradient`):** Multi-point smooth color-field backgrounds and ambient radial glows.
* **Lightweight Style Shaders & Expressive Strokes:**
  * Procedural NumPy/Rust surface shaders (film grain, scanlines, halftone dots, ASCII character grid) and hand-drawn jitter/wobble vector strokes (`jitter=0.4` for Rubberhose/Doodle styles).
* **Declarative Auto-Layout & Self-Centering Widgets:**
  * `VStack`, `HStack`, and `Grid` containers plus `add_pill()`, `add_header_block()`, `add_kpi_card()`, and `add_cta_button()` with automatic text centering and container auto-sizing.


### Phase 4: Contrast-Locked `SmartPalette`, 15 Signature Styles & Style Synthesizer (`openstudio/styles/`)

* **Semantic `SmartPalette` Roles:** Guarantee contrast-verified properties (`bg_primary`, `bg_elevated`, `surface`, `border_subtle`, `accent`, `accent_bright >= 4.5:1`, `text_primary >= 7.0:1`, `text_secondary >= 4.5:1`, `on_accent >= 4.5:1`).
* **Cross-Engine `Style` DNA Compiler (`openstudio/styles/`):** Frozen `Style` dataclass bundling palette tokens, modular type scales (`1.25x` / `1.414x`), corner radii, shadows, background shaders (grain, scanlines, halftone, ASCII grid), border stroke rules (clean hairline, thick ink outline, hand-drawn jitter), and motion defaults—compiling to `.to_css_vars()`, `.to_latex_preamble()`, `.to_shader_uniforms()`, and `.to_manim_theme()`.
* **15 Curated Orthogonal Base Styles:** Ship **15 museum-grade, data-driven parametric Styles** built from reusable shader/stroke primitives—*MidnightPro, SwissEditorial, CyberNeon, WarmStudio, MonoBlueprint, Synthwave, Risograph, Bauhaus, Brutalist, ArtDeco, Y2K, Rubberhose* (plus 2–3 editorial/minimalist variants) and `Style.from_seed(...)`. Rely on `Style.remix()` and `Style.resolve()` to synthesize hundreds of validated hybrids on demand instead of maintaining 50+ hardcoded presets.
* **Smart Style Synthesizer & On-the-Fly Asset Harmonization (`openstudio/styles/synthesizer.py`):**
  * **5 Orthogonal DNA Slots:** Decompose every `StyleSpec` into composable slots (`skeleton`, `palette`, `typography`, `surface_fx`, `stroke_finish`) tagged with compact semantic traits (`mood`, `era`, `domain`, `density`, `temp`, `mode`) so agents can synthesize valid hybrids when prompts are vague or a requested style is not in downloaded packs.
  * **Deterministic Remix & Resolution API (`Style.remix()` / `Style.resolve()`):**
    * `Style.remix(skeleton=..., palette=..., typography=..., surface_fx=..., stroke_finish=...)` and `Style.resolve(traits=[...], seed_hex=None)` assemble hybrids while enforcing hard compatibility guardrails:
      * **Single-Authority Lock:** One source controls the structural grid skeleton and one contrast-locked `SmartPalette` controls color authority (automatically re-verifying WCAG `OS-E003 [LowContrast]` thresholds).
      * **Visual Energy Budget (`max_fx_budget <= 1.0`):** Assign every background shader a noise weight (`paper_grain=0.2`, `scanlines=0.5`, `halftone=0.6`, `ascii_grid=0.8`); drop lower-priority effects if total weight exceeds `1.0` to prevent cluttered overlays.
      * **Finish-Class Matrix & Font Cap:** Map styles to finish classes (`crisp`, `soft`, `organic`, `brutal`) so incompatible pairings auto-normalize (e.g., `organic` jitter strokes normalize soft drop shadows into flat offset ink shadows), and cap synthesized styles at 2 font families with enforced modular scale ratios.
  * **Mount-Time Asset Harmonization:** Automatically re-skin borrowed SVGs (Lucide icons, cached stickers) by rewriting `stroke`, `fill`, `stroke-width`, and optional die-cut outlines/jitter to match active `Style` tokens, and apply optional lightweight duotone/tint/grain grading to `ImageFrame` photos so mixed assets look cohesive.
  * **Transparent Lineage Recipe:** Every synthesized style records a deterministic recipe string (e.g., `WarmStudio[palette] + MonoBlueprint[skeleton, typography] + Risograph[grain]`) for logging, caching, and reuse.


### Phase 5: Unified RGBA Backplane — Pluggable `HtmlBlock`, Offline `LatexBlock` & `RenderCache`

Eliminate 4-pipeline maintainer sprawl by keeping **NumPy/Rust RGBA compositing as the single universal backplane**, while mounting HTML/CSS and LaTeX strictly as pluggable transparent RGBA/PDF layer producers:

* **`HtmlBlock` + Offline Tailwind-Lite CSS + DOM-to-Auditor Bridge:**
* Render HTML5/Flexbox/CSS Grid using host `Chrome`/`Edge` (or `openstudio[web]` Playwright) injected with bundled `@font-face` rules, `Style.to_css_vars()`, and a compact zero-internet **Tailwind-Lite utility stylesheet** (`grid-cols-2`, `gap-6`, `p-8`, `bg-surface`, `text-primary`, `rounded-card`, `shadow-card`).
* Extract `getBoundingClientRect()` and `getComputedStyle()` before rasterization to feed `OS-E001`, `OS-E002`, and `OS-E003`.


* **Deterministic Cross-OS `BrowserPool` & Content-Addressed `RenderCache`:**
* Pin deterministic Chromium flags (`--font-render-hinting=none`, `--disable-skia-runtime-opts`, `--force-device-scale-factor=1`, `--hide-scrollbars`) inside a warm `BrowserPool` that mutates CSS custom properties (`--frame`, `--progress`, `--scale`, `--opacity`) via `page.evaluate()` for fast frame-locked animation.
* Wire a content-addressed LRU `RenderCache` (`hash(markup, style_hash, width, height)`) directly into `HtmlBlock` and `LatexBlock` so Turn-2 self-repair loops and static video frames never re-compile unchanged blocks.


* **Sandbox Hardening for Chromium & TeX (`OS-E601`):**
* Intercept all browser requests via `page.route("**/*", ...)` to allow only bundled fonts, cached `~/.openstudio/packs/` assets, and jailed `workspace/` files (blocking `file:///`, HTTP(S) SSRF, `<iframe src="file:///...">`, remote `@import`, and arbitrary `<script>` execution).
* Run host TeX / Tectonic with `--only-cached` pointed at a pre-cached local bundle jailed to `workspace/` (blocking `\write18` and path-traversal `\input` macros), falling back automatically to pure-Python `matplotlib.mathtext` when offline.


* **Phase 5 → Phase 6 Wiring & `v2.0-alpha` Checkpoint Gate:**
  * Pre-register `~/.openstudio/packs/` in `page.route("**/*", ...)` upfront (tolerating a missing/empty directory cleanly) so Phase 6's Pack Manager plugs in with zero sandbox refactoring.
  * **Checkpoint (`v2.0-alpha`):** Freeze and run `ruff`, `mypy --strict`, `pytest`, and live one-line prompt smoke tests with Hydrogen Low and Hydrogen Medium (verifying centered pills, `HtmlBlock` DOM audits, `BrowserPool`, `RenderCache`, and `Style.resolve()`) before starting Part 2.

---

## Part 2 — Pinned Asset Packs, Scientific Charts, Manim Video & Unified Studio GUI (Phases 6–10)

### Phase 6: Pinned Public Asset Pack Manager (`openstudio/packs/`)

* **Zero-Bloat On-Demand Public Packs:** Ship a signed, SHA-256 verified `packs_manifest.json` indexing vetted public open-source assets—Google Fonts OFL subsets, ~1,500 MIT Lucide/Tabler icons (`icon()` in Python and `<os-icon name="zap" />` in `HtmlBlock`), OpenMoji, and public domain SVG sticker sets—cached locally under `~/.openstudio/packs/`.
* **Offline-Resilient CLI & GUI Downloads:** Support `openstudio packs list` / `openstudio packs install <name>` and 1-click GUI downloads with local cache fallback so external URL rot or offline sessions never break renders.

### Phase 7: Native Style-Locked Charting, `Pandas`/`NumPy` & `Scikit-learn` Visualizers (`openstudio/charts/`)

* **Style-Locked Core Charts:** `BarChart`, `LineChart`, `AreaChart`, `DonutChart`, `Sparkline`, and `FlowDiagram` inheriting `Style` tokens (`JetBrains Mono` ticks, `SmartPalette` colors) with `OS-E002` / `OS-E003` label and series checks.
* **Direct `Pandas` & `NumPy` Ingestion:** `.from_df(df, ...)` on all chart classes and direct `doc.add_table(df)` support for `DataFrame` and `ndarray` objects.
* **Host-Probed `Scikit-learn` Visualizers & Sandbox Whitelist:** Optional `ConfusionMatrix`, `FeatureImportance`, `RocCurve`, and `ResidualPlot` visualizers plus whitelisting `numpy`, `pandas`, `scipy`, and `sklearn` (jailed to `workspace/` data files) in `SafeScriptExecutor`.

### Phase 8: Manim Video Engine Integration, H.264 MP4 Export & Beat-Synced Audio (`openstudio/timeline/`)

* **First-Class `ManimClip` Support (`openstudio/timeline/manim_bridge.py`):**
* Probe host `manim` (or `openstudio[manim]`) and allow agents to embed `manim.Scene` classes directly as `ManimClip` layers inside `Timeline`.
* Automatically inject active `Style` colors and bundled font families via `style.to_manim_theme()`, render transparent alpha (`-t` RGBA PNG sequences) at the `Timeline`'s exact `fps` and resolution, and composite Manim mathematical animations over `Synthwave`/procedural shaders, `HtmlBlock` overlays, `Camera2D` moves, and captions.


* **H.264 MP4 Export & Multi-Track Audio Mixing:**
* Encode `libx264` / `yuv420p` `.mp4` videos via host/bundled FFmpeg with `AudioTrack` and `AudioClip` (`.wav`/`.mp3` loading + procedural NumPy audio synthesis `tone`, `whoosh`, `pulse`), plus lightweight onset beat detection (`detect_beats()`, `pulse_on_beats()`) snapping `Camera2D` pulses and CSS variables to beats.


### Phase 9: Style-Paired Archetype Templates, Design Directives & Advisory VLM Critic (`openstudio/templates/`)

* **Dual-API Archetype Templates:** Build 8 core templates (`LaunchPoster`, `TelemetryHeroBanner`, `MetricInfographic`, `EventFlyer`, `ExecutiveBrief`, `TechnicalSpecSheet`, `ProductTeaserMotion`, `ManimExplainerVideo`) pre-verified across the **15 Signature Base Styles** and compatible with any `Style.remix()` / `Style.resolve()` output—each supporting both 1-call `.build(..., style=...)` and `.source_code() -> str` inspection.
* **Advisory VLM Visual Critic (`verify_visual()`):** Keep `OS-E001`–`OS-E008` and Phase 2's deterministic proportion heuristics as hard, zero-latency compile gates with atomic rollback, while treating `verify_visual()` as an optional post-compile critique capped at **1 refinement pass** (`max_refinements=1`) with structured rubric fields (`hierarchy`, `alignment`, `whitespace`, `contrast`), skipping cleanly offline when unconfigured.
* **Customizable Design Directives & Creative Brief Engine (`openstudio/directives/`):**
  * **Task-Aware Default Briefs:** Ship concise, inspectable Markdown/YAML art-direction directives (`poster.md`, `report_pdf.md`, `infographic.md`, `motion_video.md`, `slide_deck.md`) encoding concrete composition rules (focal hierarchy, whitespace ratio, typography scale, copy brevity, and CTA placement) so underspecified prompts (e.g., *"make a poster"*) still produce agency-grade output.
  * **Strict Precedence Hierarchy:** Resolve directives deterministically in order of **`User Prompt > User Custom Directive (~/.openstudio/directives/) > Built-in Default`**, explicitly instructing the agent to apply directive rules only for details the user left unspecified.
  * **Automatic Runtime Injection:** Inject the active directive as structured `design_brief` metadata in Local AI system prompts and MCP discovery calls (`get_design_brief(task_type)` / `get_api_schema`), keeping directives compact (~150–250 tokens) to preserve context budgets on weak models and avoid MCP prompt-injection flags.

### Phase 10: Single-Window Human + AI Studio GUI & Two-Mode Zero-Friction Setup ($\le$ 2 GB)

Eliminate two-window WebSocket juggling and configuration friction by consolidating the Desktop App into a **single-window 3-pane Studio** strictly within a **$\le$ 2 GB** footprint:

* **Left Rail — Visual Catalog & Pack Manager:** Browse the **15 Signature Styles** (plus saved custom remixes), **Templates**, installed host tools (`Chrome`, `TeX`, `Manim`, `FFmpeg`), and 1-click downloadable public asset packs. Clicking any Style or Template inserts a ready-to-run prompt or starter code so humans immediately see what the runtime can do without guessing prompts.
* **Center Canvas — Live Viewport & Layer Inspector:** Real-time render preview with timeline scrubbing, layer bounding-box overlay, and 1-click PNG/PDF/MP4 export.
* **Right Rail — Live AI Execution Trail & Two-Mode Switcher:** Streams every agent tool call, caught `OS-E*` assertion, and self-repair diff live as the work builds in front of the user, with a single top-bar toggle switching between:
1. **Desktop App + MCP:** One-click auto-config sync for Claude, Cursor, and Antigravity.
2. **Desktop App + Local AI:** Built-in prompt bar connected directly to local Ollama, LM Studio, or OpenAI-compatible endpoints.
* **Synthesized Style Saving:** Display active `Style.resolve()` / `Style.remix()` lineage recipes in the Live AI Execution Trail with a 1-click **"Save Custom Style"** button persisting the preset locally to `~/.openstudio/styles/`.
* **Directive Editor & Trail Visibility:** Include a **"Design Rules / Directives"** tab in the Studio GUI where users can view, toggle, edit, or create custom per-task and brand directives (saved to `~/.openstudio/directives/`), while showing which directive was active in the Live AI Execution Trail.
* **Checkpoint (`v2.0-beta`):** Verify Pack Manager offline fallback, `DataFrame`/`sklearn` charts, cached `ManimClip` H.264 MP4 renders, Design Directives precedence, and both Studio GUI modes (**Desktop App + MCP** and **Desktop App + Local AI**) within the $\le$ 2 GB budget before starting Part 3.


---

## Part 3 — Unified Markdown, Multi-Aspect Export, QA Grids & Benchmark Gate (Phases 11–14)

### Phase 11: Unified Markdown-to-Document Compiler (`doc.add_markdown()` & `Document.from_markdown()`)

* Upgrade the Markdown compiler to parse headings, GFM tables, fenced code blocks, `> callouts`, and inline `$math$` into styled `Document` blocks with two-pass pagination and `OS-E001`–`OS-E008` assertions, refactoring V1's `Document.from_markdown()` into a thin wrapper around `doc.add_markdown()` so both share one codepath.

### Phase 12: Single-Source Multi-Aspect Export (`reformat()`)

* Compile a single `HtmlBlock` / `Canvas` + `Style` scene definition deterministically into `1:1` social posts, `16:9` slides/banners, `9:16` vertical reels, and `A4` PDFs without recalculating pixel coordinates manually.

### Phase 13: Visual QA Grids, Pixel Diffs & Live Hot-Reload Dev Loop

* **Contact-Sheet Grids & Visual Diffs (`render_contact_sheet()`, `diff_visual()`):** Tile multi-page PDFs or video keyframes into a single composite PNG for 1-call human/VLM review, plus pixel-diff highlighting for regression testing.
* **Live Hot-Reload Dev Loop (`openstudio watch script.py`):** File-watcher CLI command that re-renders on save (`Ctrl+S`) for fast authoring of new `Styles` and `Templates`.

### Phase 14: Positioning Docs, MCP Expansion & 40-Task Benchmark Gate

* **3-Tier Progressive Workflow in Docs:** Update `README.md`, `ARCHITECTURE.md`, `AGENTS.md`, and `USERMANUAL.md` around **"The Headless, Deterministic Design Runtime for AI Agents"** and the 3-tier progressive workflow (**Tier 1: Style + Template**, **Tier 2: Hybrid `HtmlBlock` / Native Canva-Paint / `DataFrame` Charts / `ManimClip**`, **Tier 3: Raw Procedural / Timeline**).
* **MCP, 40-Task Benchmark & `v2.0-rc` Final Gate:** Sync MCP tools (`list_styles`, `compose_style`, `list_templates`, `get_template_code`, `get_design_brief`, `install_pack`, `verify_visual`) and JSON schemas (`canvas_api.json`, `document_api.json`, `timeline_api.json`), expand `benchmark_runner.py` to **40 tasks** (covering per-line alignment, lean design primitives, signature + synthesized styles, Manim clips, Design Directives, and offline fallbacks), and verify the packaged Desktop App footprint stays **$\le$ 2 GB**.
* **Host-Probed Headless Blender Raytracing:** Deferred to V3+.

---

### Explicitly Deferred to V2.5 / V3 (Out of Scope for V2.0)
* **`Stage3D` (Three.js WebGL + CC0 HDRI/GLB Product Staging & Rigged Characters):** Deferred until V2.0's 2D, PDF, and Manim pipelines are battle-tested; reuses Phase 5's `BrowserPool` and Phase 6's SHA-256 Pack Manager directly.
