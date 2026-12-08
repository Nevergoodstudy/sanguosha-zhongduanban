"""主菜单界面"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from rich.markup import escape
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container
from textual.events import Resize
from textual.screen import Screen
from textual.widgets import Button, Static

from game.match_history import MatchHistory
from game.practice_checkpoint import list_identity_checkpoints, load_latest_identity_checkpoint
from i18n import t as _t
from ui.textual_ui.motion import fade_in

if TYPE_CHECKING:
    from textual.widgets.button import ButtonVariant

    from ui.textual_ui.app import SanguoshaApp

_MENU_OPTIONS: tuple[tuple[str, ButtonVariant], ...] = (
    ("start", "success"),
    ("resume", "default"),
    ("practice", "default"),
    ("siege", "default"),
    ("history", "default"),
    ("rules", "primary"),
    ("quit", "error"),
)


class MainMenuScreen(Screen):
    """主菜单界面"""

    BINDINGS = [
        Binding("up", "app.focus_previous", show=False),
        Binding("down", "app.focus_next", show=False),
        *(
            Binding(str(number), f"choose_option('{option}')", show=False)
            for number, (option, _) in enumerate(_MENU_OPTIONS, start=1)
        ),
    ]

    CSS = """
    MainMenuScreen {
        align: center middle;
    }
    #menu-box {
        width: 60;
        max-width: 100%;
        height: auto;
        max-height: 100%;
        overflow-y: auto;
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
    .menu-btn:focus {
        border: heavy $accent;
        text-style: bold underline;
    }
    MainMenuScreen.compact .menu-btn {
        height: 2;
        border-top: none;
        border-bottom: none;
    }
    #menu-keys {
        dock: bottom;
        text-align: center;
    }
    """

    def compose(self) -> ComposeResult:
        yield Container(
            Static(_t("ui.menu.title"), id="title"),
            *(
                Button(
                    f"{number}. {_t(f'ui.menu.{option}')}",
                    id=f"btn-{option}",
                    classes="menu-btn",
                    variant=variant,
                )
                for number, (option, variant) in enumerate(_MENU_OPTIONS, start=1)
            ),
            id="menu-box",
        )
        yield Static(_t("ui.menu.keys"), id="menu-keys")

    def on_mount(self) -> None:
        """Fade in the menu panel on entry."""
        fade_in(self.query_one("#menu-box"))

    def on_resize(self, event: Resize) -> None:
        """Keep seven choices and their key hints visible in short terminals."""
        self.set_class(event.size.height < 27, "compact")

    def on_screen_resume(self) -> None:
        """Refresh the availability of a saved identity match."""
        try:
            available = bool(list_identity_checkpoints())
        except OSError as error:
            self.notify(_t("ui.checkpoint.load_error", error=error), severity="error")
            available = False
        self.query_one("#btn-resume", Button).display = available

    def action_choose_option(self, option: str) -> None:
        """Press the corresponding menu button if it is available."""
        button = self.query_one(f"#btn-{option}", Button)
        if button.display and button.focusable:
            button.focus()
            button.press()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-practice":
            from .hero_select import HeroSelectScreen

            self.app.push_screen(HeroSelectScreen(2, "easy", practice=True))
            return
        if event.button.id == "btn-siege":
            from .hero_select import HeroSelectScreen

            self.app.push_screen(HeroSelectScreen(3, "normal", siege_challenge=True))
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
