"""Structural typing protocols decoupling core, canvas, and document subsystems."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

import numpy as np
from numpy.typing import NDArray
from PIL import Image


@runtime_checkable
class StatefulArtifact(Protocol):
    """Define the structural interface for inspectable OpenStudio workspace artifacts."""

    @property
    def id(self) -> str:
        """Return the stable unique identifier of the artifact."""
        ...

    def inspect_state(self) -> dict[str, Any]:
        """Return a JSON-serializable state snapshot of the artifact.

        Returns
        -------
        dict[str, Any]
            Structured state dictionary for agent inspection and IPC synchronization.
        """
        ...


@runtime_checkable
class RenderableCanvas(StatefulArtifact, Protocol):
    """Define the structural interface for 2D canvases embeddable inside documents."""

    @property
    def width(self) -> int:
        """Return the canvas width in pixels."""
        ...

    @property
    def height(self) -> int:
        """Return the canvas height in pixels."""
        ...

    def render_image(self) -> Image.Image:
        """Render the canvas into an in-memory RGBA ``PIL.Image.Image``.

        Returns
        -------
        Image.Image
            Composited RGBA Pillow image buffer.
        """
        ...

    def render_array(self) -> NDArray[np.uint8]:
        """Render the canvas into an ``(H, W, 4)`` RGBA ``uint8`` NumPy array.

        Returns
        -------
        NDArray[np.uint8]
            Composited RGBA pixel array.
        """
        ...


__all__ = ["RenderableCanvas", "StatefulArtifact"]
