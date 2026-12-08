"""游戏规则界面"""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Static

from i18n import t
from ui.textual_ui.motion import fade_in


class RulesScreen(Screen):
    """游戏规则界面"""

    BINDINGS = [Binding("escape", "go_back", show=False)]

    CSS = """
    RulesScreen {
        align: center middle;
    }
    #rules-box {
        width: 70;
        height: 30;
        max-height: 100%;
        border: round cyan;
        padding: 1 2;
    }
    #rules-scroll {
        height: 1fr;
        overflow-y: auto;
    }
    #btn-back {
        width: 100%;
        margin-top: 1;
    }
    """

    def compose(self) -> ComposeResult:
        yield Container(
            VerticalScroll(
                Static(t("ui.rules.body"), markup=True),
                id="rules-scroll",
            ),
            Button(t("ui.rules.back"), id="btn-back", variant="primary"),
            id="rules-box",
        )

    def on_mount(self) -> None:
        """Reveal the rules panel on entry."""
        fade_in(self.query_one("#rules-box"))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-back":
            self.app.pop_screen()

    def action_go_back(self) -> None:
        """Esc 键返回"""
        self.app.pop_screen()
