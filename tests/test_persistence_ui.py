import asyncio
import json
import os
from collections.abc import Callable

import pytest
from textual.widgets import Button, OptionList

from game.match_history import MatchHistory, MatchResult
from game.practice_checkpoint import identity_checkpoint_path, load_identity_checkpoint
from ui.textual_ui.app import SanguoshaApp
from ui.textual_ui.screens.game_over import MatchHistoryScreen, MatchReportScreen
from ui.textual_ui.screens.game_play import GamePlayScreen
from ui.textual_ui.screens.game_setup import GameSetupScreen
from ui.textual_ui.screens.hero_select import HeroSelectScreen
from ui.textual_ui.screens.main_menu import MainMenuScreen


async def _wait_until(ready: Callable[[], bool]) -> None:
    while not ready():
        await asyncio.sleep(0.02)


@pytest.mark.asyncio
async def test_keyboard_can_open_older_report_at_80_columns(tmp_path, monkeypatch):
    monkeypatch.setenv("SANGUOSHA_DATA_HOME", str(tmp_path))
    history = MatchHistory()
    history.record(MatchResult(match_id="older", timestamp=253402300799.0, winner="lord"))
    history.record(MatchResult(match_id="newer", timestamp=600.0, winner="rebel"))
    history.save()

    app = SanguoshaApp()
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.click("#btn-history")
        assert isinstance(app.screen, MatchHistoryScreen)
        options = app.screen.query_one(OptionList)
        assert options.option_count == 2
        await asyncio.wait_for(_wait_until(lambda: options.has_focus), 5)
        await pilot.press("down", "enter")
        assert isinstance(app.screen, MatchReportScreen)
        assert app.screen.report.match_id == "older"
        await pilot.press("escape")
        assert isinstance(app.screen, MatchHistoryScreen)


@pytest.mark.asyncio
@pytest.mark.parametrize("contents", [b"{", b'{"matches":[{"duration_seconds":NaN}]}'])
async def test_unreadable_history_keeps_menu_open(tmp_path, monkeypatch, contents):
    monkeypatch.setenv("SANGUOSHA_DATA_HOME", str(tmp_path))
    path = tmp_path / "match_history.json"
    path.write_bytes(contents)

    app = SanguoshaApp()
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.click("#btn-history")
        assert isinstance(app.screen, MainMenuScreen)
        assert path.read_bytes() == contents


@pytest.mark.asyncio
async def test_standard_match_checkpoints_and_resumes_through_menu(tmp_path, monkeypatch):
    monkeypatch.setenv("SANGUOSHA_DATA_HOME", str(tmp_path))
    app = SanguoshaApp()
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.press("enter")
        await asyncio.wait_for(_wait_until(lambda: isinstance(app.screen, GameSetupScreen)), 5)
        await pilot.press("shift+tab", "enter")
        await asyncio.wait_for(
            _wait_until(lambda: isinstance(app.screen, HeroSelectScreen)
                        and isinstance(app.screen.focused, Button)),
            5,
        )
        await pilot.press("2" if app.screen.heroes[0].id == "xiahouyuan" else "enter")
        await asyncio.wait_for(_wait_until(lambda: isinstance(app.screen, GamePlayScreen)), 5)
        match_id = app._engine.match_id
        destination = identity_checkpoint_path(match_id)
        await asyncio.wait_for(_wait_until(lambda: app.screen._play_request is not None), 5)
        assert destination.is_file()
        await pilot.press("q")
        await asyncio.wait_for(_wait_until(lambda: app._exit), 5)

    saved = load_identity_checkpoint(destination)
    mtime = destination.stat().st_mtime_ns
    incompatible = identity_checkpoint_path("1" * 32)
    incompatible_data = json.loads(destination.read_bytes())
    incompatible_data.update(match_id=incompatible.stem, content_version="incompatible")
    incompatible.write_text(json.dumps(incompatible_data), encoding="utf-8")
    os.utime(incompatible, ns=(mtime + 1_000_000_000, mtime + 1_000_000_000))
    corrupted = identity_checkpoint_path("2" * 32)
    corrupted.write_bytes(b"{")
    os.utime(corrupted, ns=(mtime + 2_000_000_000, mtime + 2_000_000_000))

    app = SanguoshaApp()
    async with app.run_test(size=(80, 24)) as pilot:
        assert app.screen.query_one("#btn-resume", Button).display
        assert app.screen.query_one("#menu-box").content_region.contains_region(
            app.screen.query_one("#btn-quit", Button).region
        )
        await pilot.press("down")
        assert app.screen.focused.id == "btn-resume"
        await pilot.press("2")
        await asyncio.wait_for(_wait_until(lambda: isinstance(app.screen, GamePlayScreen)), 5)
        assert app._engine.match_id == match_id
        assert app._engine.game_seed == saved.game_seed
        await asyncio.wait_for(_wait_until(lambda: app.screen._play_request is not None), 5)
        assert app._engine.match_events[: len(saved.match_events)] == saved.match_events
        await pilot.press("q")
    assert corrupted.read_bytes() == b"{"
    assert json.loads(incompatible.read_bytes()) == incompatible_data


@pytest.mark.asyncio
async def test_help_and_small_terminal_preserve_play_request(tmp_path, monkeypatch):
    from ui.textual_ui.screens.rules import RulesScreen

    monkeypatch.setenv("SANGUOSHA_DATA_HOME", str(tmp_path))
    app = SanguoshaApp(no_animations=True)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.press("enter", "shift+tab", "enter")
        await pilot.press("2" if app.screen.heroes[0].id == "xiahouyuan" else "enter")
        await asyncio.wait_for(
            _wait_until(
                lambda: isinstance(app.screen, GamePlayScreen) and app.screen._play_request
            ),
            5,
        )
        screen = app.screen
        request = screen._play_request
        await pilot.press("h")
        assert isinstance(app.screen, RulesScreen)
        remaining = screen._countdown_remaining
        await pilot.pause(1.1)
        assert screen._countdown_remaining == remaining
        await pilot.press("escape")
        await pilot.resize_terminal(60, 16)
        await pilot.pause()
        warning = screen.query_one("#size-warning")
        assert warning.display and screen.region.contains_region(warning.region)
        remaining = screen._countdown_remaining
        screen._tick_countdown(request)
        assert screen._countdown_remaining == remaining and not request.done()
        await pilot.resize_terminal(80, 24)
        await pilot.pause()
        assert not warning.display and app.screen is screen
        screen._tick_countdown(request)
        assert screen._countdown_remaining < remaining
        assert screen._play_request is request
        await pilot.press("q")
