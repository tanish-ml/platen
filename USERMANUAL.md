# OpenStudio v3.0 User Manual

Welcome to **OpenStudio v3.0 (`openstudio-design`)** — **The Headless, Deterministic Design Compiler for AI Agents**! Follow the **3-Tier Progressive Workflow** to create publication-grade visuals, reports, and choreographed videos in seconds:

- **Tier 1 — `plan_design()` + `Scene.from_spec()` + `auto_fix()`:** Get a multi-parent `Style`, Design Directive, and top 3 Cookbook idioms in one call; compose via declarative `Scene.from_spec()` semantic blocks or `<os-*>` tags inside `HtmlBlock`, and auto-heal contrast/bounds/overlap locally with `canvas.auto_fix(max_passes=3)`.
- **Tier 2 — Native `typst-py` PDF, Vector SVG Charts & Choreographed Motion:** Export sharp PDFs with offline `mitex` math and vector SVG charts (`LineChart` confidence bands, `secondary_y`, `FacetGrid`), animate with `openstudio.motion` springs/staggers/wipes, and reflow across aspect ratios via `reformat()`.
- **Tier 3 — Raw Procedural, Vector, Timeline & Visual QA:** Author custom `VectorPath` booleans, pure-math curves, `render_contact_sheet()`, `diff_visual()`, and `openstudio watch script.py` live hot-reload.

---

## Table of Contents

1. [Getting Started & Core Concepts](#1-getting-started--core-concepts)
2. [Vector Graphics & Precision Illustration](#2-vector-graphics--precision-illustration)
3. [Full Picture Drawing with Pure Math](#3-full-picture-drawing-with-pure-math)
4. [Photoshop-Style Photo Editing & Layer Compositing](#4-photoshop-style-photo-editing--layer-compositing)
5. [Canva-Style Smart Design & Layouts](#5-canva-style-smart-design--layouts)
6. [Using the Desktop UI, CLI & AI Assistants (MCP)](#6-using-the-desktop-ui-cli--ai-assistants-mcp)
7. [Troubleshooting & Best Practices](#7-troubleshooting--best-practices)

---

## 1. Getting Started & Core Concepts

### Installation Check

Once `openstudio-ai` is installed, verify your environment from the terminal:

```bash
openstudio doctor
```

### Coordinates, Units & Layers

- **Units:** `Canvas` uses pixels (`px`) with origin `(0, 0)` at the **top-left** corner (`+X` goes right, `+Y` goes down).
- **`Rect(x, y, width, height)`:** Represents any axis-aligned bounding box.
- **Stacking Order (`z_index`):** Higher `z_index` layers draw on top of lower ones. By default, each new layer is placed on top of the previous one.
- **Opacity:** Every layer accepts `opacity` in `[0.0, 1.0]`.
- **Transactions (`with canvas.transaction():`):** Always wrap edits in a transaction block. If any layout or bounds rule fails, OpenStudio rolls back cleanly to the exact previous state — and every committed transaction can be undone with `canvas.undo()` / `canvas.redo()`.

### Your First Graphic (PNG + SVG + PDF)

```python
from openstudio import Anchor, Canvas, Document, FontStyle

# 1. Create a 1200x630 Canvas
canvas = Canvas(width=1200, height=630, background="#0F172A", id="hello_card")

with canvas.transaction(label="build_card", validate_bounds=True, forbid_text_overlap=True):
    card = canvas.add_shape(
        "rect",
        width=960,
        height=440,
        fill="#1E293B",
        stroke="#38BDF8",
        stroke_width=2.0,
        corner_radius=24.0,
        id="panel",
    )
    canvas.align_to(card.id, target="canvas", anchor=Anchor.CENTER)

    title = canvas.add_text(
        "Hello, OpenStudio!",
        font_family="sans",
        font_style=FontStyle.BOLD,
        font_size=56,
        color="#F8FAFC",
        id="title",
    )
    canvas.align_to(title.id, target=card.id, anchor=Anchor.CENTER, offset_y=-30.0)

    subtitle = canvas.add_text(
        "Deterministic PNG, SVG, and PDF from one Python script.",
        font_size=24,
        color="#CBD5E1",
        id="subtitle",
    )
    canvas.place_below(subtitle.id, title.id, gap=18.0, align="center")

# 2. Verify quality gates and export
canvas.assert_within_bounds(padding=32.0)
canvas.assert_contrast("title", min_ratio=4.5)
canvas.export_png("workspace/hello.png", scale=2.0)  # 2x Retina PNG
canvas.export_svg("workspace/hello.svg")             # Scalable vector SVG

# 3. Embed the live Canvas directly into an A4 PDF (zero temp files!)
doc = Document(size="A4", margins=48.0, title="Quickstart Report")
with doc.transaction(label="embed"):
    doc.add_heading("OpenStudio Quickstart", level=1)
    doc.add_canvas_embed(canvas, width=480.0, caption="Figure 1: Live Canvas Embed")
doc.export_pdf("workspace/hello.pdf")
```

---

## 2. Vector Graphics & Precision Illustration

### Drawing Custom Paths with `VectorPath`

`VectorPath` provides a fluent SVG-grade pen API supporting straight lines, quadratic/cubic Beziers, elliptical arcs, and smooth Catmull-Rom splines:

```python
from openstudio import Canvas, VectorPath

canvas = Canvas(width=800, height=500, background="#0B1120")

# Custom organic badge using lines, quadratic, and cubic Beziers
badge = (
    VectorPath()
    .move_to(120, 120)
    .line_to(320, 120)
    .quad_to(380, 200, 320, 280)
    .cubic_to(260, 330, 180, 330, 120, 280)
    .close()
)

# Smooth spline passing cleanly through control waypoints
ribbon = VectorPath().smooth_spline(
    [(420, 360), (500, 140), (600, 340), (720, 180)],
    closed=False,
)

# Elliptical arc (SVG semantics: rx, ry, end_x, end_y)
arc = VectorPath().move_to(460, 420).arc_to(120, 60, 700, 420)

with canvas.transaction(label="vector_paths"):
    canvas.add_vector_path(badge, fill="#1E293B", stroke="#38BDF8", stroke_width=3.0, id="badge")
    canvas.add_vector_path(ribbon, stroke="#A855F7", stroke_width=4.0, id="ribbon")
    canvas.add_vector_path(arc, stroke="#22C55E", stroke_width=3.0, dash_pattern=[10, 6], id="arc")

canvas.export_png("workspace/vector_paths.png")
canvas.export_svg("workspace/vector_paths.svg")
```

### 2D Boolean Operations & Offset (`union`, `subtract`, `intersect`, `xor`, `offset`)

Combine closed shapes into logos, rings, cutouts, and expanded sticker borders:

```python
from openstudio import Canvas, ConicGradient, PatternFill, VectorPath

canvas = Canvas(
    width=800,
    height=460,
    background=PatternFill(kind="dots", fg_color="#1E293B", bg_color="#090E1A", scale=20.0),
)

outer = VectorPath.circle(260, 230, 130)
inner = VectorPath.circle(260, 230, 68)
ring = outer.subtract(inner)                     # Donut / ring cutout

sq1 = VectorPath.rect(460, 130, 150, 150)
sq2 = VectorPath.rect(535, 190, 150, 150)
merged = sq1.union(sq2)                          # Union of two overlapping squares
halo = merged.offset(14.0)                       # Expand outward by 14px

with canvas.transaction(label="booleans"):
    canvas.add_vector_path(
        ring,
        closed=True,
        fill=ConicGradient(colors=("#38BDF8", "#A855F7", "#22C55E", "#38BDF8")),
        stroke="#F8FAFC",
        stroke_width=2.0,
        id="conic_ring",
    )
    canvas.add_vector_path(halo, closed=True, fill=None, stroke="#38BDF8", stroke_width=2.0)
    canvas.add_vector_path(
        merged,
        closed=True,
        fill=PatternFill(kind="hatch", fg_color="#6366F1", bg_color="#1E293B", scale=12.0),
        stroke="#F8FAFC",
        stroke_width=2.0,
    )

canvas.export_png("workspace/booleans.png")
```

### Curving Typography Along Any Path (`add_text_on_path`)

```python
from openstudio import Canvas, FontStyle, VectorPath

canvas = Canvas(width=700, height=340, background="#0F172A")
wave = VectorPath().move_to(60, 220).cubic_to(220, 60, 480, 320, 640, 160)

with canvas.transaction(label="curved_text"):
    canvas.add_vector_path(wave, stroke="#334155", stroke_width=1.5, id="guide")
    canvas.add_text_on_path(
        "OPENSTUDIO CURVED TYPOGRAPHY",
        wave,
        font_style=FontStyle.BOLD,
        font_size=26,
        color="#38BDF8",
        start_offset=24.0,
        letter_spacing=1.5,
        id="wave_text",
    )

canvas.export_png("workspace/text_on_path.png")
canvas.export_svg("workspace/text_on_path.svg")  # Emits native SVG <textPath>
```

---

## 3. Full Picture Drawing with Pure Math

OpenStudio includes an AST-sandboxed mathematical evaluator (`SafeMathExpr` — zero `eval()`) supporting `sin`, `cos`, `tan`, `exp`, `log`, `sqrt`, `abs`, `atan2`, `pi`, `e`, `tau`, and custom named `params`.

### 3.1 Parametric Curves (Lissajous Knots & Spirographs)

```python
from openstudio import Canvas

canvas = Canvas(width=800, height=600, background="#090E1A")
with canvas.transaction(label="parametric", validate_bounds=False):
    # Lissajous knot: tune frequency ratios (3, 4) and phase (pi/4)
    canvas.add_parametric_curve(
        "sin(3*t + pi/4)",
        "sin(4*t)",
        t_min=0.0,
        t_max=6.283185,
        samples=600,
        scale=170.0,
        center=(230.0, 300.0),
        stroke="#38BDF8",
        stroke_width=2.5,
    )
    # Hypotrochoid spirograph with custom params
    canvas.add_parametric_curve(
        "(R - r)*cos(t) + d*cos((R - r)/r * t)",
        "(R - r)*sin(t) - d*sin((R - r)/r * t)",
        t_min=0.0,
        t_max=18.84955,
        samples=900,
        scale=26.0,
        center=(580.0, 300.0),
        params={"R": 5.0, "r": 3.0, "d": 4.5},
        stroke="#C084FC",
        stroke_width=2.0,
    )
canvas.export_png("workspace/parametric.png")
```

### 3.2 Polar Curves (Rose Petals, Cardioids & Spirals)

```python
from openstudio import Canvas

canvas = Canvas(width=800, height=450, background="#090E1A")
with canvas.transaction(label="polar", validate_bounds=False):
    # 7-petal rose: odd k -> k petals; even k -> 2k petals
    canvas.add_polar_curve("cos(7*theta)", scale=150.0, center=(220, 225), stroke="#EC4899")
    # Golden logarithmic spiral
    canvas.add_polar_curve(
        "0.08 * exp(0.18 * theta)",
        theta_min=0.0,
        theta_max=18.85,
        samples=700,
        scale=55.0,
        center=(580, 225),
        stroke="#22C55E",
    )
canvas.export_png("workspace/polar.png")
```

### 3.3 Implicit Equations (`f(x, y) = c` via Marching Squares)

Plot arbitrary level-set contours — circles, Cassini ovals, metaballs, or topographic fields:

```python
from openstudio import Canvas, Rect

canvas = Canvas(width=700, height=700, background="#090E1A")
with canvas.transaction(label="contours", validate_bounds=False):
    # Two-pole metaball field with multiple iso-levels
    canvas.add_implicit_contour(
        "1.0 / ((x - 0.8)**2 + y**2 + 0.15) + 1.0 / ((x + 0.8)**2 + y**2 + 0.15)",
        x_bounds=(-2.5, 2.5),
        y_bounds=(-2.5, 2.5),
        resolution=120,
        levels=[0.8, 1.4, 2.2, 3.2],
        bounds=Rect(50, 50, 600, 600),
        stroke="#38BDF8",
        stroke_width=2.0,
    )
canvas.export_png("workspace/implicit_contours.png")
```

*Tuning tip:* Increase `resolution` (`120`–`200`) for smoother curves; keep `levels` spaced across the function's output range.

### 3.4 L-Systems (Fractal Trees & Koch Curves)

```python
from openstudio import Canvas

canvas = Canvas(width=800, height=600, background="#090E1A")
with canvas.transaction(label="lsystem", validate_bounds=False):
    # Botanical branching tree
    canvas.add_lsystem(
        axiom="F",
        rules={"F": "F[+F]F[-F]F"},
        iterations=3,
        angle_deg=24.0,
        step=12.0,
        start=(400.0, 560.0),
        initial_angle_deg=-90.0,
        stroke="#22C55E",
        stroke_width=2.0,
    )
canvas.export_png("workspace/lsystem_tree.png")
```

*Tuning tip:* Each extra iteration multiplies segment count exponentially — start with `iterations=3` or `4` and adjust `step` to fit the canvas.

### 3.5 Voronoi Tessellations (Stained Glass & Low-Poly Art)

```python
from openstudio import Canvas, Rect

canvas = Canvas(width=900, height=600, background="#090E1A")
with canvas.transaction(label="voronoi", validate_bounds=False):
    canvas.add_voronoi(
        points=28,  # Deterministic seed count (or pass explicit [(x, y), ...] list)
        palette=["#0EA5E9", "#6366F1", "#8B5CF6", "#EC4899", "#14B8A6"],
        bounds=Rect(40, 40, 820, 520),
        seed=42,
        stroke="#0F172A",
        stroke_width=3.0,
    )
canvas.export_png("workspace/voronoi.png")
```

---

## 4. Photoshop-Style Photo Editing & Layer Compositing

### All 16 Blend Modes

Every layer supports `blend_mode=BlendMode.<MODE>`:
`NORMAL`, `DARKEN`, `MULTIPLY`, `COLOR_BURN`, `LIGHTEN`, `SCREEN`, `COLOR_DODGE`, `OVERLAY`, `SOFT_LIGHT`, `HARD_LIGHT`, `VIVID_LIGHT`, `DIFFERENCE`, `EXCLUSION`, `HUE`, `SATURATION`, `COLOR`, and `LUMINOSITY`.

### Non-Destructive Adjustment Layers (Global vs. Clipped)

Adjustment layers never destroy underlying pixels. Pass `clip_to_layer_id="target_id"` to grade a single layer, or omit it to grade everything below it in the stack:

```python
from openstudio import (
    Canvas,
    CurvesAdjustment,
    GradientMapAdjustment,
    HSLAdjustment,
    LevelsAdjustment,
)

canvas = Canvas(width=900, height=500, background="#0F172A")
with canvas.transaction(label="photo_grade"):
    canvas.add_shape("rect", x=40, y=40, width=380, height=420, fill="#6366F1", id="left_panel")
    canvas.add_shape("rect", x=480, y=40, width=380, height=420, fill="#F43F5E", id="right_panel")

    # Clipped duotone gradient map affects ONLY left_panel
    canvas.add_adjustment_layer(
        GradientMapAdjustment(shadow_color="#0F172A", highlight_color="#38BDF8"),
        clip_to_layer_id="left_panel",
        opacity=0.85,
        id="duotone_left",
    )

    # Global S-curve + Levels + HSL applied across the whole canvas
    canvas.add_adjustment_layer(
        CurvesAdjustment(rgb_points=((0, 0), (64, 50), (192, 215), (255, 255))),
        opacity=0.7,
        id="s_curve",
    )
    canvas.add_adjustment_layer(LevelsAdjustment(black_point=8, gamma=1.1, white_point=248))
    canvas.add_adjustment_layer(HSLAdjustment(hue_shift_deg=12.0, saturation=1.15, lightness=0.02))

canvas.export_png("workspace/graded.png")
```

### Clipping Masks (`clip_to`) & Layer Styles (`LayerStyle`)

Put photos inside arbitrary circles, custom `VectorPath` shapes, or text glyphs using `clip_to="mask_layer_id"`, and decorate any layer with `DropShadow`, `InnerShadow`, `OuterGlow`, and `StrokeOutline`:

```python
from PIL import Image
from openstudio import (
    Canvas,
    DropShadow,
    InnerShadow,
    LayerStyle,
    OuterGlow,
    StrokeOutline,
)

canvas = Canvas(width=600, height=400, background="#0B1120")
photo = Image.new("RGBA", (300, 300), (56, 189, 248, 255))

with canvas.transaction(label="mask_and_styles"):
    canvas.add_shape(
        "circle",
        x=180,
        y=80,
        width=240,
        height=240,
        fill="#1E293B",
        layer_style=LayerStyle(
            drop_shadow=DropShadow(offset_y=12.0, blur_radius=20.0, opacity=0.45),
            inner_shadow=InnerShadow(offset_y=4.0, blur_radius=8.0, opacity=0.35),
            outer_glow=OuterGlow(radius=18.0, color="#38BDF8", opacity=0.8),
            stroke_outline=StrokeOutline(width=5.0, color="#FFFFFF", opacity=1.0),
        ),
        id="avatar_mask",
    )
    canvas.add_image(
        photo,
        x=160,
        y=60,
        width=280,
        height=280,
        fit="cover",
        clip_to="avatar_mask",
        id="avatar_photo",
    )

canvas.export_png("workspace/masked_avatar.png")
```

---

## 5. Canva-Style Smart Design & Layouts

### Generate Accessible Brand Themes from One Hex Code (`SmartPalette`)

```python
from PIL import Image
from openstudio import Anchor, Canvas, FontStyle, Rect, SmartPalette

# Harmonies: "complementary" | "triadic" | "analogous" | "split_complementary"
theme = SmartPalette.from_seed("#38BDF8", harmony="triadic", dark_mode=True)
canvas = Canvas(width=1000, height=640, theme=theme)

photos = [
    Image.new("RGBA", (300, 220), (30 + i * 50, 120 + i * 25, 220, 255))
    for i in range(4)
]

with canvas.transaction(label="canva_collage"):
    # Collage presets: "hero_left" | "triptych" | "bento_4" | "magazine"
    canvas.add_collage_grid(
        photos,
        layout="hero_left",
        bounds=Rect(48, 48, 904, 460),
        gap=14.0,
        corner_radius=16.0,
    )
    # auto_contrast_pill=True guarantees WCAG readability over busy photos
    caption = canvas.add_text(
        "SUMMER COLLECTION 2026",
        font_style=FontStyle.BOLD,
        font_size=34,
        color="#FFFFFF",
        auto_contrast_pill=True,
        id="hero_caption",
    )
    canvas.align_to(caption.id, target="canvas", anchor=Anchor.BOTTOM_LEFT, margin=56.0)

canvas.export_png("workspace/collage.png")
```

---

## 6. Using the Desktop UI, CLI & AI Assistants (MCP)

### Command-Line Interface (`openstudio`)

```bash
openstudio doctor                        # Verify fonts, headless isolation, and environment
openstudio run my_poster.py              # Execute any OpenStudio script
openstudio viewport                      # Launch the live PySide6 Studio Workstation
openstudio schemas --verify              # Verify JSON API schemas match live docstrings
openstudio mcp                           # Start the sandboxed stdio MCP server
openstudio init-mcp --client claude      # Print ready-to-use MCP config (claude|gemini|cursor|generic)
```

### Live PySide6 Desktop Workstation

Launch `openstudio viewport` to watch any Python script update live over `ws://127.0.0.1:8765`, scrub `Timeline` frames, inspect `Document` pages, switch `BrandTheme` presets, drag layers visually with snap guides, edit spinboxes, and click **Copy Python Code** to export synchronized SDK code back into your script.

### Driving OpenStudio with AI Assistants (MCP)

1. Run `openstudio init-mcp --client claude --write` (or `--client cursor` / `--client gemini`) to register the MCP server.
2. **Effective Prompt Patterns:**
   - Specify target dimensions & format: *"Create a 1200x630 dark-mode banner with a SmartPalette from `#6366F1`, a Lissajous curve accent, and export PNG + SVG to `workspace/hero.png`."*
   - Ask the agent to enforce quality gates: *"Wrap edits in `canvas.transaction(validate_bounds=True, forbid_text_overlap=True)` and verify `assert_contrast(..., min_ratio=4.5)`."*
   - Leverage multi-turn sessions: pass the same `session_id` to iterate on an existing workspace without rebuilding from scratch.

---

## 7. Troubleshooting & Best Practices

### Checking Whether Rust Acceleration Is Active

```python
import openstudio
print("Active pixel backend:", openstudio.accel_backend())
```

- `"rust"` means the compiled `openstudio._native` PyO3 + Rayon extension is active.
- `"numpy"` means the automatic pure-NumPy fallback is active (visually identical within ±1 uint8). To enable Rust on a machine with `rustc`/`cargo`, run:
  ```bash
  maturin develop --release --manifest-path rust_core/Cargo.toml
  ```

### Fonts & Missing Glyph Protection

Register custom `.ttf` or `.otf` fonts anytime:

```python
from openstudio import FontRegistry, FontStyle

FontRegistry.register_font("brand", "path/to/MyFont-Bold.ttf", FontStyle.BOLD)
# Or load an entire directory:
FontRegistry.register_font_dir("path/to/fonts/")
```

Call `canvas.assert_glyphs_supported()` before exporting to catch unsupported Unicode characters (`UnsupportedGlyphError` `OS-E005`) before they render as tofu boxes.

### Resolution, Retina & Print DPI Tips

- **Web / Social / Retina displays:** Design at 1x logical pixels (`1200x630`), then export at 2x sharpness with `canvas.export_png("out.png", scale=2.0)`.
- **Vector sharpness:** Prefer `canvas.export_svg("out.svg")` for logos, math plots, and diagrams.
- **Document PDF QA:** Run `report = doc.preflight_audit()` before exporting to catch unfilled `{{slots}}`, low-DPI embeds (<150 DPI), tight margins (<24pt), or empty pages.

### Avoiding Common Layout Mistakes

1. **Never guess raw `(x, y)` coordinates for text:** Create layers at `(0, 0)` and position them with `canvas.align_to()`, `canvas.place_below()`, `canvas.place_right_of()`, or `canvas.add_flex_container()`.
2. **Long headlines in tight cards:** Call `canvas.fit_text_to_box("headline", max_width=400, max_height=90)` to auto-size typography cleanly via binary search.
3. **Busy photo backgrounds:** Set `auto_contrast_pill=True` on `TextLayer` so text stays WCAG-legible regardless of the underlying image pixels.
4. **Never nest transactions:** Keep one `with proj.transaction():` per logical commit; nesting raises `InvalidTransactionError` (`OS-E201`).
