"""Design token system and built-in ``BrandTheme`` presets shared across OpenStudio."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar


@dataclass(frozen=True, slots=True)
class BrandTheme:
    """Define cohesive color, typography, radius, and spacing tokens for OpenStudio projects.

    Parameters
    ----------
    name : str
        Human-readable theme identifier.
    primary : str
        Primary brand accent hex color.
    secondary : str
        Secondary brand accent hex color.
    accent : str
        Highlight / status accent hex color.
    background : str
        Base canvas, page, or video backdrop hex color.
    surface : str
        Elevated card or panel background hex color.
    text_primary : str
        High-contrast primary heading and body text hex color.
    text_secondary : str
        Muted secondary / caption text hex color.
    font_heading : str, default="sans"
        Logical font family for headings (``"sans"``, ``"serif"``, or ``"mono"``).
    font_body : str, default="sans"
        Logical font family for body copy.
    radius : float, default=12.0
        Default corner radius in pixels/points.
    spacing : float, default=16.0
        Base layout rhythm spacing in pixels/points.
    """

    name: str
    primary: str
    secondary: str
    accent: str
    background: str
    surface: str
    text_primary: str
    text_secondary: str
    font_heading: str = "sans"
    font_body: str = "sans"
    radius: float = 12.0
    spacing: float = 16.0

    PRESETS: ClassVar[dict[str, BrandTheme]]

    @classmethod
    def resolve(cls, theme: BrandTheme | str) -> BrandTheme:
        """Resolve a built-in theme preset name or return an existing ``BrandTheme``.

        Parameters
        ----------
        theme : BrandTheme or str
            Preset name (``"midnight_pro"``, ``"editorial_light"``, ``"swiss_grid"``,
            or ``"warm_studio"``) or custom ``BrandTheme`` instance.

        Returns
        -------
        BrandTheme
            Resolved theme instance.

        Raises
        ------
        ValueError
            Raised when ``theme`` is an unknown preset string.
        """
        if isinstance(theme, BrandTheme):
            return theme
        key = theme.strip().lower()
        if key not in cls.PRESETS:
            raise ValueError(
                f"Unknown BrandTheme preset {theme!r}. "
                f"Available presets: {sorted(cls.PRESETS.keys())}."
            )
        return cls.PRESETS[key]

    @classmethod
    def list_presets(cls) -> list[str]:
        """Return sorted names of all built-in ``BrandTheme`` presets."""
        return sorted(cls.PRESETS.keys())

    def to_dict(self) -> dict[str, Any]:
        """Serialize all design tokens into a JSON-compatible dictionary."""
        return asdict(self)


BrandTheme.PRESETS = {
    "midnight_pro": BrandTheme(
        name="midnight_pro",
        primary="#38BDF8",
        secondary="#818CF8",
        accent="#22C55E",
        background="#0B1120",
        surface="#1E293B",
        text_primary="#F8FAFC",
        text_secondary="#CBD5E1",
        font_heading="sans",
        font_body="sans",
        radius=16.0,
        spacing=20.0,
    ),
    "editorial_light": BrandTheme(
        name="editorial_light",
        primary="#0F172A",
        secondary="#334155",
        accent="#2563EB",
        background="#FFFFFF",
        surface="#F8FAFC",
        text_primary="#0F172A",
        text_secondary="#475569",
        font_heading="serif",
        font_body="sans",
        radius=8.0,
        spacing=16.0,
    ),
    "swiss_grid": BrandTheme(
        name="swiss_grid",
        primary="#DC2626",
        secondary="#111827",
        accent="#F59E0B",
        background="#FAFAFA",
        surface="#F1F5F9",
        text_primary="#111827",
        text_secondary="#374151",
        font_heading="sans",
        font_body="sans",
        radius=0.0,
        spacing=16.0,
    ),
    "warm_studio": BrandTheme(
        name="warm_studio",
        primary="#B45309",
        secondary="#7C2D12",
        accent="#0D9488",
        background="#FAF7F2",
        surface="#F3ECE1",
        text_primary="#1C1917",
        text_secondary="#57534E",
        font_heading="serif",
        font_body="sans",
        radius=12.0,
        spacing=18.0,
    ),
}

__all__ = ["BrandTheme"]
