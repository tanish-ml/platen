# OpenStudio — Technical Architecture Blueprint

| Metadata | Value |
| :--- | :--- |
| **Document ID** | `OS-ARCH-001` |
| **Version** | `3.0.0-rc1` |
| **Distribution / Import** | `openstudio-design` (PyPI / `uvx openstudio-design-mcp`) / `import openstudio` |
| **Positioning** | The Headless, Deterministic Design Compiler for AI Agents (3-Tier Progressive Workflow) |
| **Runtime & Typing** | Python `>= 3.11`, `from __future__ import annotations`, `mypy --strict` |
| **Core Engines** | `openstudio.core`, `openstudio.compiler`, `openstudio.blocks`, `openstudio.motifs`, `openstudio.cookbook`, `openstudio.styles`, `openstudio.canvas`, `openstudio.charts`, `openstudio.document` (`typst-py` + vendored `mitex`), `openstudio.motion`, `openstudio.timeline`, `openstudio.packs`, `openstudio.templates`, `openstudio.directives`, `openstudio.qa` |
| **Outer Consumers** | `desktop_app` (Single-Window 3-Pane Studio GUI with 4-bucket Catalog & Goal-Gradient Pipeline), `agent_kit` (Schemas, Recipes, 46-Task Evals) |

---

## 1. System Topology & Acyclic Dependency Rules

### 1.1 Architectural Design Principles

OpenStudio separates **deterministic headless spatial computation** from **optional human observation** through five foundational invariants:

1. **Headless-First Core Isolation:** `openstudio` (`core`, `canvas`, `document`) has zero static or runtime imports of `PySide6` or OS display-server bindings. Every rendering operation executes purely in memory over `NumPy`, `Pillow`, `ReportLab`, and `pypdfium2`.
2. **Protocol-Decoupled Peer Engines:** `openstudio.canvas` and `openstudio.document` are orthogonal peer packages. Neither imports the other; cross-engine `Canvas -> Document` zero-copy embedding operates strictly through the `@runtime_checkable` `RenderableCanvas` structural `Protocol` defined in `openstudio.core.protocols`.
3. **Shared TrueType Metric Authority:** Both `Pillow` (raster pixel space) and `ReportLab` (vector point space) resolve identical bundled Bitstream Vera `.ttf` font binaries via `openstudio.core.fonts.FontRegistry`, guaranteeing deterministic glyph advances and line breaks across Windows, macOS, and Linux.
4. **Copy-on-Write Transactional Atomicity:** Every scene/document mutation runs inside `VersionedStateGraph` (`with proj.transaction():`), snapshotting prior state before mutation and automatically rolling back if any domain invariant or runtime exception occurs.
5. **Compiler-Grade Spatial Diagnostics:** Spatial bounds, layer collision, WCAG 2.1 contrast, and page pagination failures emit structured `OpenStudioError` exceptions (`OS-E001`..`OS-E201`) carrying exact numerical overflow deltas and executable Python remediation hints.

### 1.2 Layered Package Dependency DAG

```mermaid
flowchart TD
    subgraph OuterRing["Outer Consumer Tier (Optional UI & Agent Tooling)"]
        Desktop["desktop_app (PySide6 Read-Only Viewport)"]
        AgentKit["agent_kit (Schema Generator, Golden Recipes, Evals)"]
    end

    subgraph PublicFacade["Top-Level SDK Facade"]
        Init["openstudio.__init__ (Unified Public Exports)"]
    end

    subgraph PeerEngines["Headless Authoring Engines (Orthogonal Peers)"]
        CanvasPkg["openstudio.canvas (2D Layer Compositor: Pillow + NumPy)"]
        DocPkg["openstudio.document (Two-Pass Layout + PDF/PNG: ReportLab + pypdfium2)"]
    end

    subgraph SharedKernel["openstudio.core (Zero-GUI Shared Kernel)"]
        Errors["errors.py (OS-E001..OS-E201)"]
        Geometry["geometry.py (Rect, Anchor, Padding)"]
        Fonts["fonts.py (FontRegistry, FontStyle)"]
        Protocols["protocols.py (RenderableCanvas Protocol)"]
        Graph["graph.py (VersionedStateGraph, StateDiff)"]
        IPC["ipc.py (ViewportEvent, IPCBroadcaster)"]
        SessionMod["session.py (Session Coordinator)"]
    end

    Desktop -->|"WebSocket JSON (ws://127.0.0.1:8765)"| IPC
    AgentKit -->|"Introspects & Executes"| Init
    Init --> CanvasPkg
    Init --> DocPkg
    Init --> SharedKernel
    CanvasPkg -->|"Implements RenderableCanvas"| Protocols
    CanvasPkg --> Errors
    CanvasPkg --> Geometry
    CanvasPkg --> Fonts
    CanvasPkg --> Graph
    CanvasPkg --> SessionMod
    DocPkg -->|"Consumes RenderableCanvas"| Protocols
    DocPkg --> Errors
    DocPkg --> Geometry
    DocPkg --> Fonts
    DocPkg --> Graph
    DocPkg --> SessionMod
    SessionMod --> Graph
    SessionMod --> IPC
    Graph --> Errors
```

### 1.3 Complete Module Map & Acyclic Import Rules

| Package / Module | Primary Types & Responsibilities | Permitted Internal Imports | Forbidden Imports |
| :--- | :--- | :--- | :--- |
| `openstudio/core/errors.py` | `OpenStudioError` (`OS-E000`) and concrete subclasses `OS-E001`..`OS-E201` | Python stdlib only | `canvas`, `document`, `desktop_app`, `PySide6` |
| `openstudio/core/geometry.py` | `Anchor`, `Padding`, `Rect`, 9-point alignment & directional placement math | `core.errors` | `canvas`, `document`, `desktop_app`, `PySide6` |
| `openstudio/core/fonts.py` | `FontStyle`, `TextMetrics`, `FontRegistry` (shared Bitstream Vera `.ttf` resolver) | `core.errors`, `PIL`, `reportlab` | `canvas`, `document`, `desktop_app`, `PySide6` |
| `openstudio/core/protocols.py` | `RenderableCanvas`, `StatefulProject` `@runtime_checkable` protocols | `PIL`, `numpy` | `canvas`, `document`, `desktop_app`, `PySide6` |
| `openstudio/core/graph.py` | `StateDiff`, `TransactionRecord`, `VersionedStateGraph` copy-on-write engine | `core.errors` | `canvas`, `document`, `desktop_app`, `PySide6` |
| `openstudio/core/ipc.py` | `ViewportEvent` (Pydantic v2), non-blocking `IPCBroadcaster` (`:8765`) | `pydantic`, `websockets` | `canvas`, `document`, `desktop_app`, `PySide6` |
| `openstudio/core/session.py` | `Session` multi-project workspace registry & IPC event dispatcher | `core.ipc`, `core.protocols`, `core.graph` | `canvas`, `document`, `desktop_app`, `PySide6` |
| `openstudio/canvas/layers.py` | `Layer`, `ShapeLayer`, `TextLayer`, `ImageLayer` scene nodes | `core.geometry`, `core.fonts`, `canvas.effects` | `document`, `desktop_app`, `PySide6` |
| `openstudio/canvas/effects.py` | `BlendMode`, `DropShadow`, `ColorAdjustment` & vectorized blend kernels | `numpy`, `PIL` | `document`, `desktop_app`, `PySide6` |
| `openstudio/canvas/renderer.py` | Deterministic z-ordered RGBA layer rasterizer & underlay sampler | `canvas.layers`, `canvas.effects`, `core.fonts` | `document`, `desktop_app`, `PySide6` |
| `openstudio/canvas/project.py` | `Canvas` public authoring, anchoring, spatial assertions, PNG/array export | `core.*`, `canvas.*` | `document`, `desktop_app`, `PySide6` |
| `openstudio/document/blocks.py` | `PageSize`, `Block`, `Heading`, `Paragraph`, `BulletList`, `Grid`, `Table`, `CanvasEmbed`, `Spacer`, `Divider` | `core.geometry`, `core.protocols`, `core.fonts` | `canvas`, `desktop_app`, `PySide6` |
| `openstudio/document/layout.py` | `DocumentLayoutSolver`, `PositionedBlock`, `SolvedPage`, `SolvedDocument` | `core.*`, `document.blocks` | `canvas`, `desktop_app`, `PySide6` |
| `openstudio/document/exporter.py` | Vector PDF emitter (`ReportLab`) & raster page renderer (`pypdfium2`) | `core.fonts`, `document.layout`, `document.blocks` | `canvas`, `desktop_app`, `PySide6` |
| `openstudio/document/doc.py` | `Document` & `Page` public authoring, transactions, `verify_layout`, exports | `core.*`, `document.*` | `canvas`, `desktop_app`, `PySide6` |
| `desktop_app/{main,ws_client}.py` | Optional `PySide6` 3-pane read-only viewport & `QThread` WebSocket listener | `PySide6`, `openstudio.core.ipc` | Mutating `Canvas`/`Document` state from UI |
| `agent_kit/generate_schemas.py` | AST + `inspect` + NumPy docstring -> `canvas_api.json` & `document_api.json` | `openstudio` | `desktop_app`, `PySide6` |

### 1.4 Cross-Engine Structural Decoupling Protocols (`openstudio/core/protocols.py`)

```python
from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

import numpy as np
from numpy.typing import NDArray
from PIL import Image


@runtime_checkable
class StatefulArtifact(Protocol):
    """Structural interface for inspectable OpenStudio workspace artifacts."""

    @property
    def id(self) -> str: ...

    def inspect_state(self) -> dict[str, Any]: ...


@runtime_checkable
class RenderableCanvas(StatefulArtifact, Protocol):
    """Structural protocol decoupling `openstudio.document` from `openstudio.canvas`."""

    @property
    def width(self) -> int: ...

    @property
    def height(self) -> int: ...

    def render_image(self) -> Image.Image: ...

    def render_array(self) -> NDArray[np.uint8]: ...
```

---

## 2. Unified Geometry, Typography & Two-Pass Box-Model Layout Solver

### 2.1 Coordinate Spaces & Immutable Geometry Primitives (`openstudio/core/geometry.py`)

Both OpenStudio engines expose a **unified top-left Cartesian origin** $(0, 0)$ where $+x$ increases rightward and $+y$ increases downward:
- **`Canvas` Space:** Floating-point sub-pixel layout coordinates rasterized onto an integer $(W \times H)$ pixel (`px`) grid.
- **`Document` Layout Space:** Typographic points (`1 pt = 1/72 inch`) with $(0, 0)$ at the top-left corner of each page. During vector PDF generation in `openstudio/document/exporter.py`, top-down solved rectangles $(x, y, w, h)$ are mapped into ReportLab's bottom-left PDF user space $(x_{\text{pdf}}, y_{\text{pdf}})$ via the affine reflection:

$$x_{\text{pdf}} = x, \qquad y_{\text{pdf}} = H_{\text{page}} - (y + h)$$

For text baselines at line index $i \in \{0, \dots, N-1\}$ with font size $s$, leading $L = s \cdot \lambda$, and typographic ascent ratio $\alpha_{\text{asc}}$:

$$y_{\text{baseline, pdf}}(i) = H_{\text{page}} - \bigl(y + i \cdot L + \alpha_{\text{asc}} \cdot s\bigr)$$

#### Canonical Typed Geometry Signatures

```python
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Anchor(StrEnum):
    """Nine-point cardinal and intercardinal spatial anchor identifiers."""

    TOP_LEFT = "top_left"
    TOP_CENTER = "top_center"
    TOP_RIGHT = "top_right"
    CENTER_LEFT = "center_left"
    CENTER = "center"
    CENTER_RIGHT = "center_right"
    BOTTOM_LEFT = "bottom_left"
    BOTTOM_CENTER = "bottom_center"
    BOTTOM_RIGHT = "bottom_right"


@dataclass(frozen=True, slots=True)
class Padding:
    """Four-edge box padding or page margin specification."""

    top: float
    right: float
    bottom: float
    left: float

    @classmethod
    def uniform(cls, value: float) -> Padding: ...

    @classmethod
    def from_value(cls, value: Padding | float) -> Padding: ...

    @property
    def horizontal(self) -> float: ...

    @property
    def vertical(self) -> float: ...


@dataclass(frozen=True, slots=True)
class Rect:
    """Immutable axis-aligned bounding box in top-left (x, y, width, height) space."""

    x: float
    y: float
    width: float
    height: float

    @property
    def left(self) -> float: ...
    @property
    def top(self) -> float: ...
    @property
    def right(self) -> float: ...
    @property
    def bottom(self) -> float: ...
    @property
    def center_x(self) -> float: ...
    @property
    def center_y(self) -> float: ...
    @property
    def area(self) -> float: ...

    def anchor_point(self, anchor: Anchor | str) -> tuple[float, float]: ...
    def translate(self, dx: float, dy: float) -> Rect: ...
    def inset(self, padding: Padding | float) -> Rect: ...
    def intersects(self, other: Rect) -> bool: ...
    def intersection(self, other: Rect) -> Rect | None: ...
    def contains(self, other: Rect) -> bool: ...
    def overflow_deltas(self, container: Rect) -> dict[str, float]: ...
```

### 2.2 Nine-Point `Anchor` & Directional Placement Mathematics

Every `Anchor` maps to a normalized factor pair $(\alpha_x, \alpha_y) \in \{0.0, 0.5, 1.0\}^2$ and an inward edge-margin sign vector $(\sigma_x, \sigma_y) = (1 - 2\alpha_x,\; 1 - 2\alpha_y) \in \{+1, 0, -1\}^2$:

| `Anchor` Enum | $(\alpha_x, \alpha_y)$ | Margin Sign $(\sigma_x, \sigma_y)$ | Anchor Coordinate on $T = (T_x, T_y, T_w, T_h)$ |
| :--- | :---: | :---: | :--- |
| `Anchor.TOP_LEFT` | $(0.0, 0.0)$ | $(+1, +1)$ | $(T_x,\; T_y)$ |
| `Anchor.TOP_CENTER` | $(0.5, 0.0)$ | $(0, +1)$ | $(T_x + 0.5 T_w,\; T_y)$ |
| `Anchor.TOP_RIGHT` | $(1.0, 0.0)$ | $(-1, +1)$ | $(T_x + T_w,\; T_y)$ |
| `Anchor.CENTER_LEFT` | $(0.0, 0.5)$ | $(+1, 0)$ | $(T_x,\; T_y + 0.5 T_h)$ |
| `Anchor.CENTER` | $(0.5, 0.5)$ | $(0, 0)$ | $(T_x + 0.5 T_w,\; T_y + 0.5 T_h)$ |
| `Anchor.CENTER_RIGHT` | $(1.0, 0.5)$ | $(-1, 0)$ | $(T_x + T_w,\; T_y + 0.5 T_h)$ |
| `Anchor.BOTTOM_LEFT` | $(0.0, 1.0)$ | $(+1, -1)$ | $(T_x,\; T_y + T_h)$ |
| `Anchor.BOTTOM_CENTER` | $(0.5, 1.0)$ | $(0, -1)$ | $(T_x + 0.5 T_w,\; T_y + T_h)$ |
| `Anchor.BOTTOM_RIGHT` | $(1.0, 1.0)$ | $(-1, -1)$ | $(T_x + T_w,\; T_y + T_h)$ |

#### Closed-Form `align_to` Equation
Given subject layer $S$ of dimensions $(S_w, S_h)$, target rectangle $T = (T_x, T_y, T_w, T_h)$ (where `target="canvas"` yields $T = (0, 0, W_{\text{canvas}}, H_{\text{canvas}})$), edge `margin` $m$, and explicit offsets $(\Delta x, \Delta y) = (\text{offset\_x}, \text{offset\_y})$, the aligned top-left position $(x', y')$ is:

$$x' = T_x + \alpha_x (T_w - S_w) + (1 - 2\alpha_x)\, m + \Delta x$$

$$y' = T_y + \alpha_y (T_h - S_h) + (1 - 2\alpha_y)\, m + \Delta y$$

#### Directional Relative Placement Equations
Given subject layer $S = (S_w, S_h)$, reference layer $R = (R_x, R_y, R_w, R_h)$, and separation `gap` $g \ge 0$:

1. **Vertical Adjacency (`place_below` / `place_above`)** with cross-axis `align` $\in \{\text{"left"}, \text{"center"}, \text{"right"}\}$ mapped to $\beta_x \in \{0.0, 0.5, 1.0\}$:
   $$x' = R_x + \beta_x (R_w - S_w)$$
   $$y'_{\text{below}} = R_y + R_h + g, \qquad y'_{\text{above}} = R_y - S_h - g$$
2. **Horizontal Adjacency (`place_right_of` / `place_left_of`)** with cross-axis `align` $\in \{\text{"top"}, \text{"center"}, \text{"bottom"}\}$ mapped to $\beta_y \in \{0.0, 0.5, 1.0\}$:
   $$y' = R_y + \beta_y (R_h - S_h)$$
   $$x'_{\text{right\_of}} = R_x + R_w + g, \qquad x'_{\text{left\_of}} = R_x - S_w - g$$

### 2.3 Spatial Intersection, Container Overflow & WCAG 2.1 Contrast Algorithms

1. **Pairwise Layer Intersection (`assert_no_overlaps`):**
   For any two distinct visible layers $A, B$ with bounding boxes $(A_x, A_y, A_w, A_h)$ and $(B_x, B_y, B_w, B_h)$:
   $$I_{\text{left}} = \max(A_x, B_x), \quad I_{\text{top}} = \max(A_y, B_y), \quad I_{\text{right}} = \min(A_x + A_w, B_x + B_w), \quad I_{\text{bottom}} = \min(A_y + A_h, B_y + B_h)$$
   A collision exists if and only if $I_w = I_{\text{right}} - I_{\text{left}} > 0$ and $I_h = I_{\text{bottom}} - I_{\text{top}} > 0$, producing intersection area $A_{\cap} = I_w \cdot I_h > 0$.

2. **Container Safe-Bounds Overflow (`assert_within_bounds`):**
   Against safe container rectangle $C = (p, p, W - 2p, H - 2p)$ where $p = \text{padding}$:
   $$\delta_{\text{left}} = \max(0,\; C_{\text{left}} - L_{\text{left}}), \qquad \delta_{\text{top}} = \max(0,\; C_{\text{top}} - L_{\text{top}})$$
   $$\delta_{\text{right}} = \max(0,\; L_{\text{right}} - C_{\text{right}}), \qquad \delta_{\text{bottom}} = \max(0,\; L_{\text{bottom}} - C_{\text{bottom}})$$
   Any $\delta_e > 0$ raises `SpatialBoundsError` (`OS-E001`).

3. **WCAG 2.1 Luminance & Underlay Contrast (`assert_contrast`):**
   To avoid polluting background sampling with the target text layer's own anti-aliased glyphs, `CanvasRenderer.render_underlay(target_layer_id)` composites only visible layers strictly *beneath* `target_layer_id` over the canvas background and crops to `clamped_bounds`. Each normalized sRGB channel $c \in [0, 1]$ is linearized via:
   $$c_{\text{lin}} = \begin{cases} \dfrac{c}{12.92} & \text{if } c \le 0.04045 \\[6pt] \left(\dfrac{c + 0.055}{1.055}\right)^{2.4} & \text{if } c > 0.04045 \end{cases}$$
   Relative luminance is computed across the cropped RGB array in vectorized `NumPy`:
   $$Y = 0.2126\, R_{\text{lin}} + 0.7152\, G_{\text{lin}} + 0.0722\, B_{\text{lin}}$$
   Using mean background luminance $Y_{\text{bg}} = \overline{Y}_{\text{crop}}$ and foreground luminance $Y_{\text{fg}}$, the WCAG 2.1 contrast ratio is:
   $$CR = \frac{\max(Y_{\text{fg}}, Y_{\text{bg}}) + 0.05}{\min(Y_{\text{fg}}, Y_{\text{bg}}) + 0.05} \in [1.0,\; 21.0]$$
   If $CR < \text{min\_ratio}$ (default `4.5`), `ContrastError` (`OS-E003`) is raised.

4. **Vectorized NumPy RGBA Blend Modes (`openstudio/canvas/effects.py`):**
   For normalized backdrop RGB $C_b \in [0, 1]^3$ with alpha $\alpha_b$ and source RGB $C_s \in [0, 1]^3$ with effective alpha $\alpha_s$:
   - `normal`: $B(C_b, C_s) = C_s$
   - `multiply`: $B(C_b, C_s) = C_b \odot C_s$
   - `screen`: $B(C_b, C_s) = 1 - (1 - C_b) \odot (1 - C_s)$
   - `overlay`: $B(C_b, C_s) = \begin{cases} 2 C_b C_s & \text{where } C_b < 0.5 \\ 1 - 2(1 - C_b)(1 - C_s) & \text{where } C_b \ge 0.5 \end{cases}$

   Composited via Porter-Duff `source-over` with output alpha $\alpha_o = \alpha_s + \alpha_b (1 - \alpha_s)$:
   $$C_o = \frac{\alpha_s (1 - \alpha_b) C_s + \alpha_s \alpha_b B(C_b, C_s) + (1 - \alpha_s) \alpha_b C_b}{\max(\alpha_o, \epsilon)}$$

### 2.4 Shared Bundled TrueType Font Registry (`openstudio/core/fonts.py`)

To guarantee cross-OS determinism (`NFR-02`), `FontRegistry` resolves the Bitstream Vera TrueType (`.ttf`) font suite bundled inside `reportlab/fonts/` and registers the exact same `.ttf` binary file path into both `PIL.ImageFont.truetype(str(ttf_path), size)` and `reportlab.pdfbase.pdfmetrics.registerFont(TTFont(ps_name, str(ttf_path)))`:

| Logical Family | `REGULAR` | `BOLD` | `ITALIC` | `BOLD_ITALIC` |
| :--- | :--- | :--- | :--- | :--- |
| `"sans"` | `Vera.ttf` | `VeraBd.ttf` | `VeraIt.ttf` | `VeraBI.ttf` |
| `"serif"` | `VeraSe.ttf` | `VeraSeBd.ttf` | `VeraSe.ttf` | `VeraSeBd.ttf` |
| `"mono"` | `VeraMono.ttf` | `VeraMoBd.ttf` | `VeraMoIt.ttf` | `VeraMoBI.ttf` |

```python
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from PIL import ImageFont


class FontStyle(StrEnum):
    """Canonical typographic weight and posture variants."""

    REGULAR = "regular"
    BOLD = "bold"
    ITALIC = "italic"
    BOLD_ITALIC = "bold_italic"


@dataclass(frozen=True, slots=True)
class TextMetrics:
    """Deterministic wrapped text measurement result in pixels or points."""

    lines: list[str]
    width: float
    height: float
    line_height_px: float
    ascent: float
    descent: float


class FontRegistry:
    """Cross-engine TrueType font locator, cache, and deterministic word wrapper."""

    @classmethod
    def resolve_ttf_path(
        cls,
        family: str = "sans",
        style: FontStyle | str = FontStyle.REGULAR,
    ) -> Path: ...

    @classmethod
    def get_pillow_font(
        cls,
        family: str = "sans",
        style: FontStyle | str = FontStyle.REGULAR,
        size: int = 16,
    ) -> ImageFont.FreeTypeFont: ...

    @classmethod
    def resolve_reportlab_name(
        cls,
        family: str = "sans",
        style: FontStyle | str = FontStyle.REGULAR,
    ) -> str: ...

    @classmethod
    def measure_text(
        cls,
        text: str,
        *,
        family: str = "sans",
        style: FontStyle | str = FontStyle.REGULAR,
        font_size: float = 12.0,
    ) -> tuple[float, float]: ...

    @classmethod
    def wrap_and_measure(
        cls,
        text: str,
        *,
        family: str = "sans",
        style: FontStyle | str = FontStyle.REGULAR,
        size: float = 12.0,
        line_height: float = 1.25,
        max_width: float | None = None,
    ) -> TextMetrics: ...
```

### 2.5 Two-Pass Deterministic Box-Model Document Layout Solver

```mermaid
flowchart LR
    AST["Document Pages & Block AST"] --> Pass1["Pass 1: Intrinsic Measure & Greedy TTF Word-Wrap"]
    Fonts["FontRegistry (.ttf Metrics)"] --> Pass1
    Pass1 --> Measured["MeasuredBlock Tree (Intrinsic Widths, Wrapped Lines, Row Heights)"]
    Measured --> Pass2["Pass 2: Top-Down Cursor Arrange & Pagination Policy"]
    Pass2 -->|"Fits or auto_paginate=True"| Solved["SolvedDocument (Exact Page, x, y, w, h per Block)"]
    Pass2 -->|"Overflows & auto_paginate=False (or Block > Page)"| Err["Raise LayoutOverflowError (OS-E101)"]
    Solved --> PDF["ReportLab Vector PDF Emitter (render_pdf_bytes)"]
    PDF --> Raster["pypdfium2 Rasterizer (render_pages_images / PNG)"]
```

#### Pass 1 (`measure`) — Intrinsic Box Sizing Equations
Given page preset dimensions $(W_{\text{page}}, H_{\text{page}})$ and page margins $M = (M_{\text{top}}, M_{\text{right}}, M_{\text{bottom}}, M_{\text{left}})$:

$$W_{\text{avail}} = W_{\text{page}} - (M_{\text{left}} + M_{\text{right}}), \qquad H_{\text{avail}} = H_{\text{page}} - (M_{\text{top}} + M_{\text{bottom}})$$

- **`Heading` & `Paragraph`:** `FontRegistry.wrap_and_measure` splits paragraphs on explicit `\n` and wraps words greedily so each line satisfies $w(\ell) \le W_{\text{avail}}$. With $N$ wrapped lines, font size $s$, and multiplier $\lambda = \text{line\_height}$, block height is $h = N \cdot (s \cdot \lambda)$.
- **`BulletList`:** Each item wraps within $W_{\text{item}} = W_{\text{avail}} - \text{indent}$; total height across $m$ items is:
  $$h_{\text{list}} = \sum_{j=1}^{m} N_j (s \cdot \lambda) + \max(0, m - 1) \cdot g_{\text{item}}$$
- **`Grid`:** Given $k$ columns with weights $w_1, \dots, w_k$ (all $1.0$ when `columns: int = k`) and horizontal/vertical gap $g$:
  $$W_{\text{col}, i} = \bigl(W_{\text{avail}} - (k - 1)g\bigr) \cdot \frac{w_i}{\sum_{j=1}^{k} w_j}$$
  Child blocks are partitioned into $R = \lceil n / k \rceil$ rows; each child in column $i$ is recursively measured at width $W_{\text{col}, i}$, yielding row height $H_{\text{row}, r} = \max_{i} h_{r, i}$ and total grid height:
  $$h_{\text{grid}} = \sum_{r=1}^{R} H_{\text{row}, r} + \max(0, R - 1) \cdot g$$
- **`Table`:** Column widths $W_{\text{col}, 1..k}$ default to $W_{\text{avail}} / k$ (or explicit `col_widths`; if $\sum W_{\text{col}, i} > W_{\text{avail}} + 0.01$, `LayoutOverflowError` `OS-E101` is raised with horizontal overflow $\Delta x = \sum W_{\text{col}, i} - W_{\text{avail}}$). Each cell wraps text within $W_{\text{col}, i} - 2 p_{\text{cell}}$, giving row height $H_{\text{row}} = \max_i(h_{\text{cell}, i}) + 2 p_{\text{cell}}$, summed across header + all body rows.
- **`CanvasEmbed`:** With intrinsic canvas aspect ratio $\rho = W_{\text{canvas}} / H_{\text{canvas}}$:
  - Both `width` and `height` `None`: $w = \min(W_{\text{avail}},\; 0.5\, W_{\text{canvas}})$, $h_{\text{img}} = w / \rho$.
  - Only `width` given: $w = \text{width}$, $h_{\text{img}} = w / \rho$.
  - Only `height` given: $h_{\text{img}} = \text{height}$, $w = h_{\text{img}} \cdot \rho$.
  - Optional caption adds $4.0 + h_{\text{caption}}$ points below the image. If $w > W_{\text{avail}}$, raises `LayoutOverflowError`.

#### Pass 2 (`arrange`) — Vertical Flow & Pagination Rules
For each logical `Page` initialized with vertical cursor $y \leftarrow M_{\text{top}}$ and printable floor $Y_{\max} = H_{\text{page}} - M_{\text{bottom}}$:
1. If $h_b > H_{\text{avail}}$ (a single atomic block is taller than an entire empty printable page), immediately raise `LayoutOverflowError` (`OS-E101`) with $\Delta y = h_b - H_{\text{avail}}$.
2. If $y + h_b > Y_{\max}$:
   - **When `auto_paginate=False`** (default for `16:9` widescreen presentation slides): raise `LayoutOverflowError` (`OS-E101`) reporting exact overflow $\Delta y = (y + h_b) - Y_{\max}$, offending `block_id`, and page index.
   - **When `auto_paginate=True`** (default for `A4` and `LETTER`): allocate a new solved continuation page inheriting page background, reset $y \leftarrow M_{\text{top}}$, and position the block at $(M_{\text{left}}, M_{\text{top}}, w_b, h_b)$.
3. Advance cursor: $y \leftarrow y + h_b + s_{\text{after}}$.

#### Canonical Public `Canvas` & `Document` Signatures

```python
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image


class Canvas:
    """Headless 2D raster/vector layer compositor with declarative spatial anchoring."""

    def __init__(
        self,
        width: int = 1920,
        height: int = 1080,
        background: str = "#FFFFFF",
        *,
        id: str | None = None,
        session: Session | None = None,
        strict_bounds: bool = True,
    ) -> None: ...

    @contextmanager
    def transaction(
        self,
        label: str = "canvas_edit",
        *,
        validate_bounds: bool | None = None,
        forbid_text_overlap: bool = False,
    ) -> Iterator[Canvas]: ...

    def add_shape(
        self,
        shape_kind: str = "rect",
        *,
        x: float = 0.0,
        y: float = 0.0,
        width: float = 100.0,
        height: float = 100.0,
        fill: str | None = "#3B82F6",
        stroke: str | None = None,
        stroke_width: float = 0.0,
        corner_radius: float = 0.0,
        points: list[tuple[float, float]] | None = None,
        opacity: float = 1.0,
        blend_mode: BlendMode | str = BlendMode.NORMAL,
        shadow: DropShadow | None = None,
        adjustment: ColorAdjustment | None = None,
        z_index: int | None = None,
        id: str | None = None,
    ) -> ShapeLayer: ...

    def add_text(
        self,
        text: str,
        *,
        x: float = 0.0,
        y: float = 0.0,
        font_family: str = "sans",
        font_style: FontStyle | str = FontStyle.REGULAR,
        font_size: int = 32,
        color: str = "#0F172A",
        max_width: float | None = None,
        line_height: float = 1.25,
        text_align: str = "left",
        opacity: float = 1.0,
        blend_mode: BlendMode | str = BlendMode.NORMAL,
        shadow: DropShadow | None = None,
        z_index: int | None = None,
        id: str | None = None,
    ) -> TextLayer: ...

    def add_image(
        self,
        source: Image.Image | NDArray[np.uint8] | Path | str,
        *,
        x: float = 0.0,
        y: float = 0.0,
        width: float | None = None,
        height: float | None = None,
        fit: str = "contain",
        corner_radius: float = 0.0,
        opacity: float = 1.0,
        blend_mode: BlendMode | str = BlendMode.NORMAL,
        shadow: DropShadow | None = None,
        adjustment: ColorAdjustment | None = None,
        z_index: int | None = None,
        id: str | None = None,
    ) -> ImageLayer: ...

    def get_layer(self, layer_id: str) -> Layer: ...
    def update_layer(self, layer_id: str, **changes: Any) -> Layer: ...
    def remove_layer(self, layer_id: str) -> None: ...
    def reorder_layer(self, layer_id: str, z_index: int) -> Layer: ...

    def align_to(
        self,
        layer_id: str,
        target: str = "canvas",
        anchor: Anchor | str = Anchor.CENTER,
        *,
        offset_x: float = 0.0,
        offset_y: float = 0.0,
        margin: float = 0.0,
    ) -> Rect: ...

    def place_below(
        self, layer_id: str, reference_id: str, *, gap: float = 16.0, align: str = "left"
    ) -> Rect: ...
    def place_above(
        self, layer_id: str, reference_id: str, *, gap: float = 16.0, align: str = "left"
    ) -> Rect: ...
    def place_right_of(
        self, layer_id: str, reference_id: str, *, gap: float = 16.0, align: str = "top"
    ) -> Rect: ...
    def place_left_of(
        self, layer_id: str, reference_id: str, *, gap: float = 16.0, align: str = "top"
    ) -> Rect: ...

    def assert_within_bounds(self, padding: float = 0.0) -> None: ...
    def assert_no_overlaps(
        self, layer_ids: list[str] | None = None, *, only_text: bool = False
    ) -> None: ...
    def assert_contrast(self, layer_id: str, *, min_ratio: float = 4.5) -> float: ...

    def render_image(self) -> Image.Image: ...
    def render_array(self) -> NDArray[np.uint8]: ...
    def export_png(self, path: str | Path) -> Path: ...
    def inspect_state(self) -> dict[str, Any]: ...


class Document:
    """Headless multi-page vector PDF and raster layout engine."""

    def __init__(
        self,
        size: str | PageSize = "A4",
        margins: Padding | float = 48.0,
        *,
        title: str = "Untitled Document",
        auto_paginate: bool | None = None,
        id: str | None = None,
        session: Session | None = None,
    ) -> None: ...

    @contextmanager
    def transaction(
        self, label: str = "document_edit", *, validate_layout: bool = True
    ) -> Iterator[Document]: ...

    def add_page(self, background: str = "#FFFFFF") -> Page: ...
    def add_heading(
        self,
        text: str,
        *,
        level: int = 1,
        color: str = "#0F172A",
        align: str = "left",
        space_after: float = 12.0,
        id: str | None = None,
    ) -> Heading: ...
    def add_paragraph(
        self,
        text: str,
        *,
        font_size: float = 11.0,
        line_height: float = 1.45,
        color: str = "#334155",
        align: str = "left",
        space_after: float = 10.0,
        id: str | None = None,
    ) -> Paragraph: ...
    def add_bullet_list(
        self,
        items: list[str],
        *,
        font_size: float = 11.0,
        color: str = "#334155",
        indent: float = 18.0,
        item_gap: float = 6.0,
        space_after: float = 12.0,
        id: str | None = None,
    ) -> BulletList: ...
    def add_grid(
        self,
        blocks: list[Block],
        *,
        columns: int | list[float] = 2,
        gap: float = 16.0,
        space_after: float = 14.0,
        id: str | None = None,
    ) -> Grid: ...
    def add_table(
        self,
        headers: list[str],
        rows: list[list[str]],
        *,
        col_widths: list[float] | None = None,
        header_bg: str = "#1E293B",
        header_fg: str = "#FFFFFF",
        zebra_bg: str = "#F8FAFC",
        font_size: float = 10.0,
        cell_padding: float = 8.0,
        space_after: float = 14.0,
        id: str | None = None,
    ) -> Table: ...
    def add_canvas_embed(
        self,
        canvas: RenderableCanvas,
        *,
        width: float | None = None,
        height: float | None = None,
        caption: str | None = None,
        align: str = "center",
        space_after: float = 14.0,
        id: str | None = None,
    ) -> CanvasEmbed: ...
    def add_spacer(self, height: float = 16.0, *, id: str | None = None) -> Spacer: ...
    def add_divider(
        self, *, thickness: float = 1.0, color: str = "#CBD5E1", space_after: float = 12.0, id: str | None = None
    ) -> Divider: ...

    def verify_layout(self) -> None: ...
    def render_pdf_bytes(self) -> bytes: ...
    def export_pdf(self, path: str | Path) -> Path: ...
    def render_pages_images(self, *, dpi: int = 144) -> list[Image.Image]: ...
    def render_pages_arrays(self, *, dpi: int = 144) -> list[NDArray[np.uint8]]: ...
    def export_pages_png(
        self, output_dir: str | Path, *, prefix: str = "page", dpi: int = 144
    ) -> list[Path]: ...
    def inspect_state(self) -> dict[str, Any]: ...
```

---

## 3. Versioned State Graph & Atomic Transaction Lifecycle

### 3.1 Copy-on-Write State Graph Sequence

```mermaid
sequenceDiagram
    participant Agent as "AI Agent Script"
    participant Proj as "Canvas / Document"
    participant Graph as "VersionedStateGraph[StateT]"
    participant Validator as "Invariant Hook (__exit__)"
    participant Sess as "Session / IPCBroadcaster"

    Agent->>Proj: with proj.transaction(label="hero_layout"):
    Proj->>Graph: begin_transaction(label, validator)
    alt Transaction already active
        Graph-->>Agent: raise InvalidTransactionError (OS-E201)
    end
    Graph->>Graph: snapshot = clone_fn(active_state)
    Graph->>Graph: in_transaction = True

    Agent->>Proj: add_text(...) / align_to(...) / add_table(...)
    Proj->>Graph: mutate active_state

    Agent->>Proj: exit with-block
    Proj->>Graph: __exit__(exc_type, exc_val, exc_tb)

    alt Body raised exception OR Validator raises OpenStudioError
        Graph->>Validator: validate(active_state) (if body succeeded)
        Validator-->>Graph: raise SpatialBoundsError / LayoutOverflowError
        Graph->>Graph: active_state = snapshot (Atomic Pointer Restore)
        Graph->>Graph: in_transaction = False
        Graph->>Graph: record TransactionRecord(status="rolled_back")
        Graph->>Sess: notify_rollback(record, error)
        Sess-->>Sess: Non-blocking broadcast("state.rolled_back")
        Graph-->>Agent: re-raise original exception
    else Validation passes cleanly
        Graph->>Validator: validate(active_state)
        Validator-->>Graph: OK
        Graph->>Graph: version += 1
        Graph->>Graph: diff = compute_diff(snapshot, active_state)
        Graph->>Graph: in_transaction = False
        Graph->>Graph: record TransactionRecord(status="committed", diff=diff)
        Graph->>Sess: notify_commit(record)
        Sess-->>Sess: Non-blocking broadcast("state.committed")
    end
```

### 3.2 Typed `VersionedStateGraph` & `Session` Interfaces (`openstudio/core/graph.py`, `session.py`)

```python
from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from types import TracebackType
from typing import Any, Generic, TypeVar

from openstudio.core.ipc import ViewportEvent
from openstudio.core.protocols import StatefulArtifact

StateT = TypeVar("StateT")
ArtifactT = TypeVar("ArtifactT", bound=StatefulArtifact)


@dataclass(frozen=True, slots=True)
class StateDiff:
    """Structural node changes produced by a committed state transaction."""

    added: tuple[str, ...] = ()
    modified: tuple[str, ...] = ()
    removed: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class TransactionRecord:
    """Immutable audit record of a committed transaction."""

    version: int
    label: str
    timestamp: float
    diff: StateDiff


class VersionedStateGraph(Generic[StateT]):
    """Generic copy-on-write state container with atomic rollback and diff tracking."""

    def __init__(
        self,
        initial_state: StateT,
        *,
        clone_fn: Callable[[StateT], StateT] | None = None,
        diff_fn: Callable[[StateT, StateT], StateDiff] | None = None,
    ) -> None: ...

    @property
    def state(self) -> StateT: ...

    @property
    def version(self) -> int: ...

    @property
    def in_transaction(self) -> bool: ...

    @property
    def history(self) -> tuple[TransactionRecord, ...]: ...

    @contextmanager
    def transaction(
        self,
        label: str = "edit",
        *,
        validator: Callable[[StateT], None] | None = None,
        on_commit: Callable[[TransactionRecord, StateT], None] | None = None,
    ) -> Iterator[StateT]: ...

    def inspect_history(self) -> list[dict[str, Any]]: ...


class Session:
    """Workspace coordinator tracking active Canvas/Document artifacts and WebSocket IPC."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8765,
        *,
        enable_ipc: bool = True,
    ) -> None: ...

    def register(self, obj: ArtifactT) -> ArtifactT: ...
    def broadcast(self, event: ViewportEvent) -> bool: ...
    def inspect_state(self) -> dict[str, Any]: ...
    def close(self) -> None: ...
    def __enter__(self) -> Session: ...
    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None: ...
```

### 3.3 Deterministic `StateDiff` Computation

`VersionedStateGraph` invokes `diff_fn(snapshot, active_state) -> StateDiff` comparing each ordered `layer_id` or `block_id` serialized representation before ($E_{\text{before}}$) and after ($E_{\text{after}}$):
- `added`: `tuple(k for k in E_after if k not in E_before)` preserving insertion order.
- `removed`: `tuple(k for k in E_before if k not in E_after)` preserving prior order.
- `modified`: `tuple(k for k in E_after if k in E_before and E_before[k] != E_after[k])`.

---

## 4. Compiler-Style Exception Hierarchy

### 4.1 Class Hierarchy & Error Code Registry (`OS-E001`..`OS-E201`)

```mermaid
classDiagram
    class OpenStudioError {
        +str code
        +str message
        +str? remediation
        +dict~str, Any~ details
    }
    class SpatialBoundsError {
        +str code = "OS-E001"
    }
    class LayerOverlapError {
        +str code = "OS-E002"
    }
    class ContrastError {
        +str code = "OS-E003"
    }
    class LayerNotFoundError {
        +str code = "OS-E004"
    }
    class LayoutOverflowError {
        +str code = "OS-E101"
    }
    class InvalidTransactionError {
        +str code = "OS-E201"
    }

    OpenStudioError <|-- SpatialBoundsError
    OpenStudioError <|-- LayerOverlapError
    OpenStudioError <|-- ContrastError
    OpenStudioError <|-- LayerNotFoundError
    OpenStudioError <|-- LayoutOverflowError
    OpenStudioError <|-- InvalidTransactionError
```

| Error Code | Exception Class | Domain | Trigger Condition | Structured `details` Keys |
| :--- | :--- | :--- | :--- | :--- |
| `OS-E000` | `OpenStudioError` | Core Base | Base class for all OpenStudio domain errors | Arbitrary domain dictionary |
| `OS-E001` | `SpatialBoundsError` | Canvas (`0xx`) | Layer bounding box extends past canvas/safe-padding edges | `layer_id`, `layer_bounds`, `canvas_bounds`, `padding`, `overflow_left`, `overflow_top`, `overflow_right`, `overflow_bottom` |
| `OS-E002` | `LayerOverlapError` | Canvas (`0xx`) | Unintended bounding-box collision between two visible layers | `layer_a_id`, `layer_b_id`, `rect_a`, `rect_b`, `intersection_rect`, `overlap_area` |
| `OS-E003` | `ContrastError` | Canvas (`0xx`) | WCAG 2.1 contrast ratio below `min_ratio` threshold | `layer_id`, `measured_ratio`, `min_ratio`, `foreground_color`, `background_color`, `recommended_color` |
| `OS-E004` | `LayerNotFoundError` | Canvas (`0xx`) | Unknown `layer_id` queried or mutated in scene graph | `layer_id`, `available_ids` |
| `OS-E101` | `LayoutOverflowError` | Document (`1xx`) | Document block/table/slide overflows printable page bounds | `page_index`, `block_id`, `available_width`, `available_height`, `required_width`, `required_height`, `overflow_pt` |
| `OS-E201` | `InvalidTransactionError` | Core Graph (`2xx`) | Nested transaction entry or invalid transaction state operation | `active_label`, `attempted_label` |

### 4.2 Exact Typed Python Exception Constructors (`openstudio/core/errors.py`)

```python
from __future__ import annotations

from typing import Any


class OpenStudioError(Exception):
    """Represent a structured, actionable OpenStudio SDK exception."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "OS-E000",
        remediation: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message: str = message
        self.code: str = code
        self.remediation: str | None = remediation
        self.details: dict[str, Any] = details if details is not None else {}


class SpatialBoundsError(OpenStudioError):
    """Signal that one or more canvas layers extend beyond permitted boundaries (OS-E001)."""

    def __init__(
        self,
        message: str,
        *,
        remediation: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code="OS-E001", remediation=remediation, details=details)


class LayerOverlapError(OpenStudioError):
    """Signal an unintended bounding-box intersection between canvas layers (OS-E002)."""

    def __init__(
        self,
        message: str,
        *,
        remediation: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code="OS-E002", remediation=remediation, details=details)


class ContrastError(OpenStudioError):
    """Signal that a text layer violates WCAG relative luminance contrast thresholds (OS-E003)."""

    def __init__(
        self,
        message: str,
        *,
        remediation: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code="OS-E003", remediation=remediation, details=details)


class LayerNotFoundError(OpenStudioError):
    """Signal that a requested layer identifier does not exist in the scene graph (OS-E004)."""

    def __init__(
        self,
        message: str,
        *,
        remediation: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code="OS-E004", remediation=remediation, details=details)


class LayoutOverflowError(OpenStudioError):
    """Signal that document blocks overflow page printable bounds (OS-E101)."""

    def __init__(
        self,
        message: str,
        *,
        remediation: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code="OS-E101", remediation=remediation, details=details)


class InvalidTransactionError(OpenStudioError):
    """Signal an invalid state transaction operation such as nested entry (OS-E201)."""

    def __init__(
        self,
        message: str,
        *,
        remediation: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code="OS-E201", remediation=remediation, details=details)
```

### 4.3 Multi-Line Compiler-Style Message Templates

Every concrete `OpenStudioError` formats a deterministic 5-line diagnostic block modeled after Rust/Elm compiler diagnostics so LLMs immediately extract the root cause and exact `remediation` call:

```text
[OS-E001] SpatialBoundsError: Layer 'headline' exceeds safe canvas boundaries.
  --> target: layer_id='headline'
  | measured: layer_bounds=(x=1420.0, y=80.0, w=620.0, h=96.0) vs safe_bounds=(x=40.0, y=40.0, w=1840.0, h=1000.0)
  | violation: overflow=(left=0.0px, top=0.0px, right=160.0px, bottom=0.0px)
  = remediation: Call `canvas.align_to("headline", target="canvas", anchor=Anchor.TOP_RIGHT, margin=40.0)` or set `canvas.update_layer("headline", max_width=460.0)`.
```

```text
[OS-E002] LayerOverlapError: Layers 'headline' and 'subtitle' overlap by 8640.0 px^2.
  --> target: layer_a_id='headline', layer_b_id='subtitle'
  | measured: rect_a=(x=120.0, y=100.0, w=540.0, h=80.0), rect_b=(x=120.0, y=164.0, w=540.0, h=48.0)
  | violation: intersection_rect=(x=120.0, y=164.0, w=540.0, h=16.0), overlap_area=8640.0px^2
  = remediation: Call `canvas.place_below("subtitle", "headline", gap=16.0, align="left")`.
```

```text
[OS-E003] ContrastError: Layer 'cta_label' fails minimum WCAG contrast ratio (1.84 < 4.50).
  --> target: layer_id='cta_label'
  | measured: foreground='#94A3B8' over sampled_background='#CBD5E1' -> ratio=1.84:1
  | violation: shortfall=2.66 below required min_ratio=4.50:1
  = remediation: Call `canvas.update_layer("cta_label", color="#0F172A")` for high contrast.
```

```text
[OS-E004] LayerNotFoundError: Layer 'hero_titel' does not exist in Canvas.
  --> target: layer_id='hero_titel'
  | measured: available_ids=['bg_card', 'hero_title', 'cta_btn']
  = remediation: Read `canvas.inspect_state()["layers"]` and use an existing ID (did you mean 'hero_title'?).
```

```text
[OS-E101] LayoutOverflowError: Block 'kpi_table' overflows printable area on page 1.
  --> target: block_id='kpi_table', page_index=0
  | measured: required=(w=864.0pt, h=492.5pt) vs available=(w=864.0pt, h=444.0pt)
  | violation: overflow_pt=48.5pt
  = remediation: Call `doc.add_page()` before adding 'kpi_table', reduce `font_size`/`space_after`, or enable `Document(..., auto_paginate=True)`.
```

```text
[OS-E201] InvalidTransactionError: Cannot open nested transaction 'inner_edit' while 'outer_edit' is active.
  --> target: active_label='outer_edit', attempted_label='inner_edit'
  | violation: nested transaction context on active VersionedStateGraph
  = remediation: Flatten mutations into a single outer `with proj.transaction():` block.
```

---

## 5. Non-Blocking WebSocket IPC Protocol

### 5.1 Connection Topology (`ws://127.0.0.1:8765`)

OpenStudio's IPC transport is designed around **zero-configuration local observability** without ever coupling headless script reliability to GUI uptime:

```mermaid
flowchart LR
    subgraph HeadlessProcess["Headless Agent Python Process"]
        Proj["Canvas / Document"]
        Sess["Session Coordinator"]
        Queue["Bounded Queue (maxsize=4, Drop-Oldest)"]
        Pub["IPCBroadcaster (Fast Probe <= 5ms)"]
        Proj -->|"on_commit / on_rollback"| Sess
        Sess -->|"Thumb + State + Diff"| Queue
        Queue --> Pub
    end

    subgraph PortProbe["Loopback Port 127.0.0.1:8765"]
        Probe{"TCP/WS Hub Listening?"}
    end

    subgraph DesktopProcess["Optional desktop_app (PySide6)"]
        Hub["Asyncio WebSocket Hub (QThread Worker)"]
        Signals["Qt Signals (event_received)"]
        UI["Read-Only 3-Pane Live Viewport"]
        Hub --> Signals --> UI
    end

    Pub --> Probe
    Probe -->|"Yes (< 50ms total)"| Hub
    Probe -->|"No (< 5ms fast-fail)"| Drop["Silent No-Op (Headless Script Continues)"]
```

1. **Persistent `desktop_app` Hub Topology (Primary Workflow):** When a developer opens `python -m desktop_app.main`, `desktop_app/ws_client.py` binds an `asyncio` WebSocket hub server on `ws://127.0.0.1:8765` inside a background `QThread`. Any number of transient agent Python scripts run `Session(enable_ipc=True)`, detect the open loopback socket in `< 1 ms`, stream `ViewportEvent` JSON frames after each committed/rolled-back transaction, and exit cleanly while the viewport retains the latest visual state and history.
2. **Offline Fast-Fail Headless Topology:** When no `desktop_app` hub is running on `127.0.0.1:8765`, `IPCBroadcaster` performs a non-blocking TCP socket reachability check (`socket.create_connection(("127.0.0.1", 8765), timeout=0.004)`). On `OSError` / `ConnectionRefusedError`, it aborts before encoding any PNG preview bytes, keeping total overhead `< 2 ms` (well inside the `< 5 ms` SLA) with zero warnings or exceptions.
3. **Interactive Embedded `Session` Server Mode:** For long-running interactive REPL / notebook sessions where `desktop_app` might attach mid-session, `Session.start_embedded_server()` optionally hosts the `ws://127.0.0.1:8765` broadcast fan-out loop if the port is unbound, immediately replaying the latest `session.hello` + `state.committed` snapshot to newly connected viewports.

### 5.2 `ViewportEvent` Pydantic Schema & Typed `IPCBroadcaster` (`openstudio/core/ipc.py`)

```python
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ViewportEvent(BaseModel):
    """Canonical WebSocket JSON envelope broadcast from headless sessions to desktop_app."""

    event_type: str = Field(default="state_committed")
    artifact_id: str
    artifact_kind: str
    version: int
    timestamp: float
    label: str = Field(default="edit")
    state: dict[str, Any] = Field(default_factory=dict)
    diff: dict[str, Any] | None = Field(default=None)
    preview_png_b64: str | None = Field(default=None)
    pages_png_b64: list[str] | None = Field(default=None)


class IPCBroadcaster:
    """Publish ViewportEvent payloads non-blockingly over ws://host:port."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8765,
        *,
        enabled: bool = True,
        connect_timeout_s: float = 0.02,
    ) -> None: ...

    @property
    def uri(self) -> str: ...

    def publish(self, event: ViewportEvent) -> bool: ...
    def close(self) -> None: ...
```

#### Wire-Format JSON Envelope Example

```json
{
  "event_type": "state_committed",
  "artifact_id": "canvas_launch_01",
  "artifact_kind": "canvas",
  "version": 2,
  "timestamp": 1796787612.418,
  "label": "hero_typography",
  "state": {
    "id": "canvas_launch_01",
    "kind": "canvas",
    "version": 2,
    "width": 1920,
    "height": 1080,
    "background": "#0F172A",
    "layer_count": 2,
    "layers": [
      {
        "id": "headline",
        "type": "TextLayer",
        "z_index": 0,
        "bounds": {"x": 80.0, "y": 120.0, "width": 740.0, "height": 80.0}
      }
    ]
  },
  "diff": {
    "added": ["headline"],
    "modified": [],
    "removed": []
  },
  "preview_png_b64": "iVBORw0KGgoAAAANSUhEUgAA...",
  "pages_png_b64": null
}
```

### 5.3 `50 ms` Frame Budget Strategy

| Stage | Budget Allocation | Engineering Mechanism |
| :--- | :---: | :--- |
| **1. Fast Loopback Port Probe** | `< 2 ms` | Raw `127.0.0.1:8765` TCP probe (`timeout=4ms`) **before** rendering any preview thumbnail; short-circuits immediately when `desktop_app` is closed. |
| **2. Thumbnail Downscaling & Fast PNG Encode** | `< 18 ms` | Preview images are capped at `max_dim = 960 px` (`Image.Resampling.BILINEAR`) and encoded in memory via `io.BytesIO` with `compress_level=1` (fast zlib pass) + `base64.b64encode`. |
| **3. Pydantic v2 Rust JSON Serialization** | `< 3 ms` | `event.model_dump_json()` leverages `pydantic-core` Rust serializer directly to UTF-8 JSON string. |
| **4. Loopback WebSocket Frame Dispatch** | `< 12 ms` | Localhost WebSocket send (`TCP_NODELAY`) with bounded latest-state coalescing (`maxsize=4`) so rapid burst transactions never stall the caller beyond `< 50 ms` total. |

---

## 6. Schema Introspection Pipeline

### 6.1 Automated AST + `inspect` + NumPy Docstring Pipeline

To ensure LLM tool definitions never drift from actual Python runtime signatures, `agent_kit/generate_schemas.py` synthesizes `agent_kit/schemas/canvas_api.json` and `agent_kit/schemas/document_api.json` directly from live module introspection:

```mermaid
flowchart LR
    Targets["Target Classes (Canvas & Document + Supporting Enums/Dataclasses)"] --> Sig["1. inspect.signature & typing.get_type_hints"]
    Targets --> Doc["2. inspect.getdoc -> NumPy Docstring Parser"]
    Targets --> AST["3. Enum Values & Dataclass Field Defaults"]
    Sig --> TypeMap["4. Python Type -> JSON Schema Mapper (Unions, StrEnum, Literals, Arrays)"]
    Doc --> Sections["Parsed Sections: Summary, Parameters, Returns, Raises, Examples"]
    AST --> TypeMap
    TypeMap --> Merge["5. Schema Merger & Deterministic JSON Emitter"]
    Sections --> Merge
    Merge --> CanvasJSON["agent_kit/schemas/canvas_api.json"]
    Merge --> DocJSON["agent_kit/schemas/document_api.json"]
```

### 6.2 Introspection Stages & Type-Mapping Rules

1. **Method & Constructor Discovery:** Iterates over `__init__` and all public non-underscore methods on `Canvas` (for `canvas_api.json`) and `Document` (for `document_api.json`), plus referenced parameter types (`Anchor`, `BlendMode`, `FontStyle`, `DropShadow`, `ColorAdjustment`, `Padding`, `PageSize`, `Rect`).
2. **Type Annotation Resolution:** Evaluates `from __future__ import annotations` strings via `typing.get_type_hints(fn)` into concrete Python runtime types and recursively translates them into Draft 2020-12 JSON Schema descriptors:

| Python Type Annotation | Emitted JSON Schema Fragment |
| :--- | :--- |
| `str` / `Path` | `{"type": "string"}` |
| `int` | `{"type": "integer"}` |
| `float` | `{"type": "number"}` |
| `bool` | `{"type": "boolean"}` |
| `T \| None` | `{"anyOf": [<schema(T)>, {"type": "null"}]}` |
| `StrEnum` subclass (`Anchor`, `BlendMode`, `FontStyle`) | `{"type": "string", "enum": ["top_left", ...]}` |
| `list[T]` / `tuple[float, float]` | `{"type": "array", "items": <schema(T)>}` |
| `dict[str, Any]` | `{"type": "object"}` |
| `@dataclass` (`DropShadow`, `Padding`, `Rect`) | `{"$ref": "#/$defs/<ClassName>"}` |
| Binary/Object handles (`Image.Image`, `NDArray`, `RenderableCanvas`) | `{"type": "string", "x-python-type": "<qualified_name>"}` |

3. **NumPy Docstring Finite-State Parser:** Recognizes underlined NumPy headers (`Parameters\n----------`, `Returns\n-------`, `Raises\n------`, `Examples\n--------`):
   - **Summary:** Leading paragraphs prior to the first underlined section header.
   - **Parameters:** `name : type_expr` header lines followed by 4-space indented multi-line descriptions, merged by exact parameter name into each JSON Schema property's `"description"`.
   - **Returns:** Return type string and semantic description attached to `"returns"`.
   - **Raises:** Exception class names (`SpatialBoundsError`, `LayoutOverflowError`, etc.) cross-referenced against `openstudio.core.errors` to attach exact `"error_code"` (`OS-E001`..`OS-E201`) and trigger descriptions.
   - **Examples:** Runnable Python code blocks preserved verbatim as few-shot usage snippets.

### 6.3 Typed Introspection Signatures (`agent_kit/generate_schemas.py`)

```python
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class ParsedDocstring:
    """Structured representation of a parsed NumPy-convention docstring."""

    summary: str = ""
    parameters: dict[str, str] = field(default_factory=dict)
    returns_type: str = ""
    returns_description: str = ""
    raises: list[dict[str, str]] = field(default_factory=list)
    examples: str = ""


def parse_numpy_docstring(docstring: str | None) -> ParsedDocstring: ...
def annotation_to_json_schema(annotation: Any) -> dict[str, Any]: ...
def introspect_class_api(cls: type[Any], *, schema_name: str) -> dict[str, Any]: ...
def generate_all_schemas(output_dir: Path | None = None) -> tuple[Path, Path]: ...
```

### 6.4 Canonical Emitted JSON Schema Structure (`canvas_api.json` / `document_api.json`)

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "schema_name": "canvas_api",
  "sdk_version": "0.1.0",
  "target_class": "openstudio.canvas.project.Canvas",
  "summary": "Headless 2D raster/vector layer compositor with declarative spatial anchoring.",
  "$defs": {
    "Anchor": {
      "type": "string",
      "enum": [
        "top_left", "top_center", "top_right",
        "center_left", "center", "center_right",
        "bottom_left", "bottom_center", "bottom_right"
      ]
    }
  },
  "methods": {
    "align_to": {
      "summary": "Align a layer against the canvas or a reference layer using a 9-point anchor.",
      "signature": "(layer_id: str, target: str = 'canvas', anchor: Anchor | str = Anchor.CENTER, *, offset_x: float = 0.0, offset_y: float = 0.0, margin: float = 0.0) -> Rect",
      "parameters": {
        "type": "object",
        "required": ["layer_id"],
        "properties": {
          "layer_id": {
            "type": "string",
            "description": "Identifier of the subject layer to reposition."
          },
          "target": {
            "type": "string",
            "default": "canvas",
            "description": "Either 'canvas' or the ID of an existing reference layer."
          },
          "anchor": {
            "$ref": "#/$defs/Anchor",
            "default": "center",
            "description": "Nine-point anchor location on both subject and target."
          },
          "offset_x": {
            "type": "number",
            "default": 0.0,
            "description": "Additional horizontal pixel translation applied after anchoring."
          },
          "offset_y": {
            "type": "number",
            "default": 0.0,
            "description": "Additional vertical pixel translation applied after anchoring."
          },
          "margin": {
            "type": "number",
            "default": 0.0,
            "description": "Inward edge inset in pixels applied along boundary anchors."
          }
        }
      },
      "returns": {
        "type": "Rect",
        "description": "Updated immutable bounding box of the repositioned layer."
      },
      "raises": [
        {
          "exception": "LayerNotFoundError",
          "code": "OS-E004",
          "description": "If layer_id or a non-canvas target ID is not present in the scene."
        }
      ],
      "examples": "canvas.align_to('hero_title', 'canvas', Anchor.TOP_LEFT, margin=64.0)"
    }
  }
}
```


---

## 7. v1.0.0 Implemented Architecture Addendum (Phases 6–26)

Beyond the Phase 0–5 foundation, OpenStudio v1.0.0 (`openstudio-ai`) incorporates six production subsystems while preserving strict headless isolation (`0` GUI imports inside `openstudio/`) and 100% `mypy --strict` typing:

1. **Tool #3 — `openstudio.Timeline` (`openstudio/timeline/`):** Multi-track keyframed motion and video sequencer (`Timeline`, `Track`, `Clip`, `Keyframe`, `Easing`, `Transition`, `Camera2D`, kinetic `Caption` + `.srt`, sequential `append_clip`/`add_pause`, PCM `AudioTrack`/`AudioClip` mixing, `AnimatedCounterClip`, `AnimatedChartClip`, `render_frames_parallel`, and H.264+AAC `.mp4` / `.gif` export). Enforces `TimelineOverlapError` (`OS-E301`) and `TimelineSyncError` (`OS-E302`).
2. **Rust Native Pixel & Geometry Accelerator (`rust_core/`, `openstudio/core/accel.py`):** PyO3 + Rayon native extension (`openstudio._native`) accelerating all 16 Photoshop blend modes (`blend_buffers`), 256-entry RGB `apply_tone_lut`, linear-time `box_blur_rgba`, `evaluate_bezier_cubic`, and `polygon_area_and_bounds` with an automatic pure-NumPy fallback (`openstudio.accel_backend() -> "rust" | "numpy"`) verified to `atol=1` uint8 numerical parity.
3. **Content-Addressed Render Cache & Universal Fonts (`openstudio/core/cache.py`, `fonts.py`):** Thread-safe SHA-256 `RenderCache` wired into `CanvasRenderer` and `Timeline` for sub-millisecond reuse of unchanged layers and static plates; `FontRegistry.register_font()` / `register_font_dir()`, OS font discovery, and `canvas.assert_glyphs_supported()` (`UnsupportedGlyphError` `OS-E005`).
4. **Pro Vector, Pure-Math & Photoshop/Canva Compositor (`openstudio/canvas/`):** `VectorPath` (splines, arcs, Moore-neighbor 2D boolean ops `union`/`subtract`/`intersect`/`xor`, `offset`), `ConicGradient`, `PatternFill`, `TextOnPathLayer` (PNG + SVG `<textPath>`), AST-whitelisted zero-`eval` `SafeMathExpr` procedural builders (`add_parametric_curve`, `add_polar_curve`, `add_implicit_contour`, `add_lsystem`, `add_voronoi`), non-destructive `AdjustmentLayer` (`Curves`, `Levels`, `HSL`, `GradientMap` global or clipped), `LayerStyle` (`DropShadow`, `InnerShadow`, `OuterGlow`, `StrokeOutline`), `ClippingMask` (`clip_to`), `FlexContainer`, `RichTextLayer`, `GroupLayer`, `BrandTheme`, `SmartPalette`, `add_collage_grid()`, and `TextLayer(auto_contrast_pill=True)`.
5. **Publishing & Word Engine (`openstudio/document/`):** Native editable `.docx` export (`docx_exporter.py`), bidirectional `Document.from_docx()` (`docx_importer.py`), `Document.from_markdown()`, cross-page `Paragraph`/`BulletList` splitting, `Heading(keep_with_next=True)`, multi-page `Table(repeat_header=True)`, auto-numbered `TableOfContents`, `Chart`, `Callout`, `MetricStrip`, `Footnote`, clickable `link_url`, `fill_slots()`, and `preflight_audit()` (`OS-W101`–`OS-W105`).
6. **Sandboxed MCP Server, Unified CLI & Bidirectional Workstation (`openstudio/sandbox.py`, `mcp_server.py`, `cli.py`, `desktop_app/`):** AST-validated, path-jailed, timeout-enforced `SafeScriptExecutor` (`SandboxSecurityError` `OS-E601`), bounded LRU `SessionManager`, `openstudio` CLI (`run`, `schemas --verify/--check`, `mcp`, `init-mcp`, `viewport`, `doctor`), and bidirectional `PySide6` Studio Workstation with click-and-drag snapping, live property spinboxes, and `desktop_app/code_emitter.py`.
