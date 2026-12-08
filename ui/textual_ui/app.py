"""Textual TUI 主应用（M3-T01 / M3-T02）

Screen 切换: MainMenu → GameSetup → GamePlay → GameOver
各 Screen 已拆分至 screens/ 子包。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.app import App
from textual.binding import Binding

from i18n import t
from ui.textual_ui.bridge import TextualUIBridge  # noqa: F401

# -- 向后兼容：从 screens 子包重导出所有 Screen 类 --
from ui.textual_ui.screens import (  # noqa: F401
    GameOverScreen,
    GamePlayScreen,
    GameSetupScreen,
    HeroSelectScreen,
    MainMenuScreen,
    RulesScreen,
)
from ui.textual_ui.themes import ThemeManager

if TYPE_CHECKING:
    from pathlib import Path

    from game.engine import GameEngine


# ==================== App ====================


class SanguoshaApp(App):
    """三国杀 Textual 主应用"""

    TITLE = "三国杀 - 命令行终端版"
    CSS = """
    Screen {
        background: $surface;
    }
    .flash-damage {
        background: $error 30%;
        transition: opacity 300ms;
    }
    .flash-heal {
        background: $success 30%;
        transition: opacity 300ms;
    }
    .flash-skill {
        background: $warning 30%;
        transition: opacity 300ms;
    }
    .card-btn {
        min-width: 16;
        margin: 0 1;
        transition: opacity 150ms;
    }
    """

    CSS += """
    .high-contrast Button:focus,
    .high-contrast Select:focus > SelectCurrent,
    .high-contrast ScrollableContainer:focus,
    .high-contrast CardWidget:focus,
    .high-contrast PlayerPanel:focus {
        border: heavy $accent;
        background: $background;
        color: $text;
        opacity: 100%;
        text-style: bold underline;
    }
    .high-contrast .dead {
        opacity: 100%;
    }
    """

    BINDINGS = [
        Binding("q", "quit_match", show=False, priority=True),
    ]

    def __init__(
        self,
        *,
        practice_checkpoint: Path | None = None,
        resume_engine: GameEngine | None = None,
        high_contrast: bool = False,
        no_animations: bool = False,
    ):
        super().__init__()
        if no_animations or self.no_color:
            self.animation_level = "none"
        self.title = t("ui.app.title")
        self._bindings.bind("ctrl+q", "quit", t("ui.play.quit"), priority=True)
        self.register_theme(ThemeManager("high_contrast").textual_theme())
        self.watch(self, "theme", self._update_contrast_class)
        if high_contrast:
            self.theme = "high_contrast"
        self.practice_checkpoint = practice_checkpoint
        self._engine = resume_engine
        self._difficulty: str = "normal"

    def _update_contrast_class(self, theme: str) -> None:
        self.set_class(theme == "high_contrast", "high-contrast")

    def on_mount(self) -> None:
        self.push_screen(MainMenuScreen())
        if self.practice_checkpoint is not None and self._engine is not None:
            self.push_screen(GamePlayScreen(practice=True))

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if action == "quit_match":
            return isinstance(self.screen, GamePlayScreen) or (
                self.screen.is_modal
                and any(isinstance(screen, GamePlayScreen) for screen in self.screen_stack)
            )
        return super().check_action(action, parameters)

    def action_quit_match(self) -> None:
        for screen in reversed(self.screen_stack):
            if isinstance(screen, GamePlayScreen):
                screen.action_quit_game()
                return

    async def action_quit(self) -> None:
        if any(isinstance(screen, GamePlayScreen) for screen in self.screen_stack):
            self.action_quit_match()
            return
        await super().action_quit()
