"""Shared entrance animation for match dialogs."""

from __future__ import annotations

from typing import TypeVar

from textual.screen import ModalScreen

from ui.textual_ui.motion import fade_in

T = TypeVar("T")


class AnimatedModalScreen(ModalScreen[T]):
    """Reveal the dialog's single content panel over a steady backdrop."""

    def on_mount(self) -> None:
        """Fade in the panel while controls can already receive input."""
        fade_in(self.children[0], duration=0.22)
