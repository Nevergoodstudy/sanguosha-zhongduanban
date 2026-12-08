"""游戏结束界面"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, OptionList, Static

from game.match_history import MatchResult
from i18n import hero_name, identity_name
from i18n import t as _t
from ui.textual_ui.motion import fade_in, pulse_background


def _history_date(timestamp: float) -> str:
    """Display a local date, falling back to UTC outside the platform's range."""
    try:
        date = datetime.fromtimestamp(timestamp)
    except (OSError, OverflowError, ValueError):
        date = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=timestamp)
        return date.strftime("%Y-%m-%d %H:%M UTC")
    return date.strftime("%Y-%m-%d %H:%M")


class GameOverScreen(Screen):
    """游戏结束界面"""

    CSS = """
    GameOverScreen {
        align: center middle;
    }
    #gameover-box {
        width: 50;
        height: auto;
        border: double $primary;
        background: $surface;
        padding: 2;
    }
    #gameover-box.victory { border: double $success; }
    #gameover-box.defeat { border: double $error; }
    #result-text {
        text-align: center;
        text-style: bold;
        margin-bottom: 1;
    }
    """

    def __init__(
        self, message: str, is_victory: bool, *, practice: bool = False,
        report: MatchResult | None = None, report_saved: bool = True,
    ):
        super().__init__()
        self._message = message
        self._is_victory = is_victory
        self.practice = practice
        self.report = report
        self.report_saved = report_saved

    def compose(self) -> ComposeResult:
        icon = _t("ui.result.win" if self._is_victory else "ui.result.loss")
        color = "green" if self._is_victory else "red"
        with Container(id="gameover-box", classes="victory" if self._is_victory else "defeat"):
            yield Static(f"[bold {color}]{icon}[/bold {color}]", id="result-text")
            yield Static(self._message, markup=False)
            if self.report:
                yield Button(_t("ui.result.again"), id="btn-again", variant="success")
                yield Button(_t("ui.report.current"), id="btn-report")
                if not self.report_saved:
                    yield Static(_t("ui.report.save_failed"))
            yield Button(_t("ui.result.menu"), id="btn-back", variant="primary")
            yield Button(_t("ui.menu.quit"), id="btn-quit", variant="error")

    def on_mount(self) -> None:
        """Reveal the result and briefly highlight the outcome."""
        panel = self.query_one("#gameover-box")
        fade_in(panel)
        pulse_background(panel, "success" if self._is_victory else "error", duration=0.75)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-report":
            self.app.push_screen(MatchReportScreen(self.report))
            return
        if event.button.id == "btn-again":
            if self.practice:
                from .hero_select import HeroSelectScreen

                self.app.switch_screen(HeroSelectScreen(2, "easy", practice=True))
                return
            if self.report and self.report.mode == "siege":
                from .hero_select import HeroSelectScreen

                self.app.switch_screen(HeroSelectScreen(3, "normal", siege_challenge=True))
                return
            from .game_setup import GameSetupScreen

            self.app.switch_screen(GameSetupScreen())
            return
        if event.button.id == "btn-back":
            from .main_menu import MainMenuScreen

            while len(self.app.screen_stack) > 2:
                self.app.pop_screen()
            if not isinstance(self.app.screen, MainMenuScreen):
                self.app.switch_screen(MainMenuScreen())
            return
        if event.button.id == "btn-quit":
            self.app.exit()


class MatchHistoryScreen(Screen):
    """Select a match report from newest to oldest."""

    BINDINGS = [Binding("escape", "close_history", show=False)]
    CSS = """
    MatchHistoryScreen { align: center middle; }
    #history-box {
        width: 90%;
        height: 90%;
        border: round $accent;
        padding: 1 2;
    }
    #history-reports { height: 1fr; }
    """

    def __init__(self, reports: list[MatchResult]):
        super().__init__()
        self.reports = reports

    def compose(self) -> ComposeResult:
        """Display stored matches or an empty-history message."""
        with Container(id="history-box"):
            yield Static(_t("ui.menu.history"))
            if self.reports:
                yield OptionList(
                    *(
                        Text(_t(
                            "ui.report.history_entry",
                            date=_history_date(report.timestamp),
                            mode=_t(f"ui.report.mode.{report.mode}", fallback=report.mode),
                            winner=identity_name(report.winner),
                            players=report.player_count,
                            rounds=report.rounds,
                        ))
                        for report in self.reports
                    ),
                    id="history-reports",
                )
            if not self.reports:
                yield Static(_t("ui.report.empty"))
            yield Button(_t("ui.report.back"), id="btn-history-back", variant="primary")

    def on_mount(self) -> None:
        """Reveal the history panel, including its empty state."""
        fade_in(self.query_one("#history-box"))

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        """Open the selected report."""
        self.app.push_screen(MatchReportScreen(self.reports[event.option_index]))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Close history when the back button is pressed."""
        self.action_close_history()

    def action_close_history(self) -> None:
        """Return to the previous screen."""
        self.app.pop_screen()


class MatchReportScreen(Screen):
    """Display the result, statistics, and timeline of one match."""

    BINDINGS = [Binding("escape", "close_report", show=False)]
    CSS = """
    MatchReportScreen { align: center middle; }
    #report-box {
        width: 90%;
        height: 90%;
        border: round $accent;
        padding: 1 2;
    }
    #report-events { height: 1fr; }
    """

    def __init__(self, report: MatchResult | None):
        super().__init__()
        self.report = report

    def compose(self) -> ComposeResult:
        report = self.report
        with Container(id="report-box"):
            yield Static(_t("ui.report.current"))
            if report:
                yield Static(_t(
                    "ui.report.summary", winner=identity_name(report.winner),
                    players=report.player_count, rounds=report.rounds,
                ), markup=False)
                if report.game_version:
                    yield Static(_t("ui.report.version", version=report.game_version), markup=False)
                with VerticalScroll(id="report-events"):
                    if report.metrics_version:
                        if not report.metrics_complete:
                            yield Static(_t("ui.report.metrics_partial"), markup=False)
                        yield Static(
                            _t("ui.report.duration", seconds=round(report.duration_seconds)),
                            markup=False,
                        )
                        for player in report.players:
                            hero = hero_name(player.hero_id, fallback=player.hero)
                            yield Static(_t(
                                "ui.report.player_stats", player=player.name, hero=hero,
                                cards=player.cards_played, dealt=player.damage_dealt,
                                taken=player.damage_taken, kills=player.kills,
                            ), markup=False)
                    yield Static("\n".join(
                        f"{event['turn']} · {event['message']}" for event in report.events
                    ), markup=False)
            if not report:
                yield Static(_t("ui.report.empty"))
            yield Button(_t("ui.report.back"), id="btn-report-back", variant="primary")

    def on_mount(self) -> None:
        """Reveal the report panel on entry."""
        fade_in(self.query_one("#report-box"))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.action_close_report()

    def action_close_report(self) -> None:
        self.app.pop_screen()
