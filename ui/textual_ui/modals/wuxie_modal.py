"""无懈可击响应弹窗 (M-C C4)

修复 P0 缺陷: 原 ask_for_wuxie 硬编码 return None。
弹窗显示锦囊信息 + 5秒倒计时，超时自动放弃。

dismiss(True)  → 使用无懈可击
dismiss(False) → 放弃 / 超时
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal
from textual.timer import Timer
from textual.widgets import Button, Static

from i18n import t
from ui.textual_ui.modals.base import AnimatedModalScreen

if TYPE_CHECKING:
    pass


class WuxieResponseModal(AnimatedModalScreen[bool]):
    """无懈可击响应弹窗 — 5秒倒计时，显示锦囊信息"""

    BINDINGS = [Binding("escape", "pass", show=False)]

    DEFAULT_CSS = """
    WuxieResponseModal {
        align: center middle;
        background: $background 70%;
    }
    WuxieResponseModal > #wuxie-container {
        width: 60;
        max-width: 85%;
        height: auto;
        max-height: 80%;
        border: thick $secondary;
        background: $surface;
        padding: 1 2;
    }
    WuxieResponseModal #wuxie-title {
        text-align: center;
        text-style: bold;
        color: $warning;
        margin-bottom: 1;
    }
    WuxieResponseModal #wuxie-info {
        text-align: center;
        margin-bottom: 1;
    }
    WuxieResponseModal #wuxie-countdown {
        text-align: center;
        color: $error;
        text-style: bold;
        margin-bottom: 1;
    }
    WuxieResponseModal .btn-row {
        layout: horizontal;
        height: auto;
        margin-top: 1;
    }
    WuxieResponseModal .btn-row Button {
        width: 1fr;
        margin: 0 1;
    }
    """

    def __init__(
        self,
        trick_name: str | None = None,
        source_name: str = "",
        target_name: str = "",
        currently_cancelled: bool = False,
        countdown: int = 5,
    ):
        super().__init__()
        self._trick_name = trick_name or t("ui.modal.trick")
        self._source_name = source_name
        self._target_name = target_name
        self._currently_cancelled = currently_cancelled
        self._remaining = countdown
        self._countdown_timer: Timer | None = None

    def compose(self) -> ComposeResult:
        # 构建锦囊信息描述
        info_line = t(
            "ui.modal.wuxie_info", source=self._source_name, target=self._target_name,
            card=self._trick_name,
        )
        if self._currently_cancelled:
            info_line += "\n" + t("ui.modal.wuxie_restore")

        with Container(id="wuxie-container"):
            yield Static(t("ui.modal.wuxie_title"), id="wuxie-title")
            yield Static(info_line, id="wuxie-info")
            if self._remaining:
                yield Static(t("ui.play.countdown", seconds=self._remaining), id="wuxie-countdown")
            with Horizontal(classes="btn-row"):
                yield Button(t("ui.modal.wuxie_use"), id="btn-use-wuxie", variant="warning")
                yield Button(t("ui.modal.pass"), id="btn-skip-wuxie", variant="default")

    def on_mount(self) -> None:
        super().on_mount()  # 淡入动画
        if self._remaining:
            self._countdown_timer = self.set_interval(1.0, self._tick)

    def _tick(self) -> None:
        self._remaining -= 1
        try:
            self.query_one("#wuxie-countdown", Static).update(t("ui.play.countdown", seconds=self._remaining))
        except Exception:
            pass
        if self._remaining <= 0:
            if self._countdown_timer:
                self._countdown_timer.stop()
            self.dismiss(False)

    def action_pass(self) -> None:
        """Pass on the nullification response."""
        self.dismiss(False)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if self._countdown_timer:
            self._countdown_timer.stop()
        if event.button.id == "btn-use-wuxie":
            self.dismiss(True)
        else:
            self.dismiss(False)
