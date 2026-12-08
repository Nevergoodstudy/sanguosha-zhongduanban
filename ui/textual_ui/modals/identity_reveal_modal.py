"""IdentityRevealModal — 身份揭示模态窗口

游戏开始时弹出，向人类玩家展示其被分配的身份和胜利条件。
仅当人类不是主公时显示（主公身份本就公开）。
"""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Container
from textual.widgets import Button, Static

from game.win_checker import get_identity_win_condition
from i18n import t
from ui.textual_ui.modals.base import AnimatedModalScreen

# 身份颜色
_IDENTITY_COLORS = {
    "lord": "bold red",
    "loyalist": "bold yellow",
    "rebel": "bold green",
    "spy": "bold blue",
}


class IdentityRevealModal(AnimatedModalScreen[bool]):
    """身份揭示模态窗口"""

    CSS = """
    IdentityRevealModal {
        align: center middle;
    }
    #reveal-box {
        width: 60;
        height: auto;
        border: double $accent;
        padding: 2 3;
        background: $surface;
    }
    #reveal-title {
        text-align: center;
        text-style: bold;
        color: cyan;
        margin-bottom: 1;
    }
    #reveal-identity {
        text-align: center;
        margin: 1 0;
    }
    #reveal-condition {
        text-align: center;
        margin: 1 0;
    }
    #btn-confirm {
        width: 100%;
        margin-top: 1;
    }
    """

    def __init__(self, identity_value: str, identity_chinese: str):
        super().__init__()
        self.identity_value = identity_value
        self.identity_chinese = identity_chinese

    def compose(self) -> ComposeResult:
        color = _IDENTITY_COLORS.get(self.identity_value, "white")
        condition = get_identity_win_condition(self.identity_value)
        yield Container(
            Static(t("ui.modal.identity_title"), id="reveal-title"),
            Static(
                t("ui.play.identity", role=f"[{color}]{self.identity_chinese}[/{color}]"),
                id="reveal-identity",
            ),
            Static(t("ui.play.objective", condition=condition), id="reveal-condition"),
            Static(t("ui.modal.identity_hint"), id="reveal-hint"),
            Button(t("ui.modal.confirm"), id="btn-confirm", variant="success"),
            id="reveal-box",
        )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-confirm":
            self.dismiss(True)
