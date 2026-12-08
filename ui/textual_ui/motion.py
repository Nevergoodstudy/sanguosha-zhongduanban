"""Presentation effects shared by the Textual screens and widgets."""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.color import TRANSPARENT, Color

if TYPE_CHECKING:
    from textual.widget import Widget


def allows_effects(widget: Widget) -> bool:
    """Honor the animation level and keep the high-contrast theme steady."""
    return widget.app.animation_level == "full" and not widget.app.has_class("high-contrast")


def fade_in(widget: Widget, *, duration: float = 0.28) -> None:
    """Reveal an interactive panel without changing its layout or focus."""
    if allows_effects(widget):
        widget.styles.opacity = 0.60
        widget.styles.animate("opacity", 1.0, duration=duration, easing="out_cubic")


def pulse_background(widget: Widget, role: str, *, duration: float = 0.55) -> None:
    """Highlight a panel briefly while keeping its text at full opacity."""
    if allows_effects(widget):
        color = Color.parse(widget.app.get_css_variables()[role])
        widget.styles.background_tint = color.with_alpha(0.4)
        widget.styles.animate(
            "background_tint", color.with_alpha(0), final_value=TRANSPARENT,
            duration=duration, easing="out_quad",
        )
