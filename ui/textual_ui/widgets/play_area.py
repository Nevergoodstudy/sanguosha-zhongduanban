"""PlayArea — 中央出牌展示区 (三国杀OL风格)

显示最近打出的卡牌，附带淡出效果。
"""

from __future__ import annotations

from rich.markup import escape
from textual.reactive import reactive
from textual.widgets import Static

from i18n import t


class PlayArea(Static):
    """中央出牌展示区"""

    DEFAULT_CSS = """
    PlayArea {
        width: 100%;
        height: auto;
        min-height: 3;
        max-height: 5;
        content-align: center middle;
        text-align: center;
        border: round $secondary;
        padding: 0 1;
    }
    """

    last_play_text = reactive("", layout=True)
    _fade_timer = None

    def render(self) -> str:
        return escape(self.last_play_text) if self.last_play_text else t("ui.play.recent")

    def show_feedback(self, message: str) -> None:
        """Show the latest match event and restart its display timer."""
        self.last_play_text = message
        if self._fade_timer is not None:
            self._fade_timer.stop()
        self._fade_timer = self.set_timer(5.0, self._fade_out)

    def _fade_out(self) -> None:
        """淡出效果"""
        self.last_play_text = ""
        self._fade_timer = None
