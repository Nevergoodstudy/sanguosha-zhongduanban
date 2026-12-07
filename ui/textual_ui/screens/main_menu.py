"""主菜单界面"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from rich.markup import escape
from textual.app import ComposeResult
from textual.containers import Container
from textual.screen import Screen
from textual.widgets import Button, Static

from game.match_history import MatchHistory
from game.practice_checkpoint import list_identity_checkpoints, load_latest_identity_checkpoint
from i18n import t as _t

if TYPE_CHECKING:
    from ui.textual_ui.app import SanguoshaApp


class MainMenuScreen(Screen):
    """主菜单界面"""

    CSS = """
    MainMenuScreen {
        align: center middle;
    }
    #menu-box {
        width: 60;
        height: auto;
        border: double green;
        padding: 0 2;
    }
    #title {
        text-align: center;
        text-style: bold;
        color: red;
        margin-bottom: 1;
    }
    .menu-btn {
        width: 100%;
    }
    """

    def compose(self) -> ComposeResult:
        yield Container(
            Static(_t("ui.menu.title"), id="title"),
            Button(_t("ui.menu.start"), id="btn-start", classes="menu-btn", variant="success"),
            Button(_t("ui.menu.resume"), id="btn-resume", classes="menu-btn"),
            Button(_t("ui.menu.practice"), id="btn-practice", classes="menu-btn"),
            Button(_t("ui.menu.history"), id="btn-history", classes="menu-btn"),
            Button(_t("ui.menu.rules"), id="btn-rules", classes="menu-btn", variant="primary"),
            Button(_t("ui.menu.quit"), id="btn-quit", classes="menu-btn", variant="error"),
            id="menu-box",
        )

    def on_screen_resume(self) -> None:
        """Refresh the availability of a saved identity match."""
        try:
            available = bool(list_identity_checkpoints())
        except OSError as error:
            self.notify(_t("ui.checkpoint.load_error", error=error), severity="error")
            available = False
        self.query_one("#btn-resume", Button).display = available

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-practice":
            from .hero_select import HeroSelectScreen

            self.app.push_screen(HeroSelectScreen(2, "easy", practice=True))
            return
        if event.button.id == "btn-history":
            from .game_over import MatchHistoryScreen

            history = MatchHistory()
            try:
                history.load(raise_on_error=True)
            except OSError as error:
                self.notify(escape(_t("ui.report.load_failed", error=error)), severity="error")
                return
            self.app.push_screen(MatchHistoryScreen(list(reversed(history.records))))
            return
        if event.button.id == "btn-resume":
            from .game_play import GamePlayScreen

            try:
                engine = load_latest_identity_checkpoint()
                if engine is None:
                    event.button.display = False
                    return
            except (OSError, ValueError) as error:
                self.notify(_t("ui.checkpoint.load_error", error=error), severity="error")
                return
            cast("SanguoshaApp", self.app)._engine = engine
            self.app.push_screen(GamePlayScreen())
            return
        if event.button.id == "btn-start":
            from .game_setup import GameSetupScreen

            self.app.push_screen(GameSetupScreen())
        elif event.button.id == "btn-rules":
            from .rules import RulesScreen

            self.app.push_screen(RulesScreen())
        elif event.button.id == "btn-quit":
            self.app.exit()
