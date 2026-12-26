import asyncio
import json
import subprocess
import sys

import pytest
from textual.widgets import Button, Static

from ai.bot import AIBot, AIDifficulty
from ai.strategy import is_enemy
from game.constants import SIEGE_OPENING_HAND_SIZE, SIEGE_ROUND_LIMIT
from game.engine import GameEngine
from game.hero import Kingdom
from game.match_history import MatchHistory
from game.player import Identity
from game.practice_checkpoint import (
    identity_checkpoint_path,
    load_identity_checkpoint,
    save_identity_checkpoint,
)
from i18n import get_locale, set_locale, t
from ui.textual_ui.app import SanguoshaApp
from ui.textual_ui.screens.game_over import GameOverScreen
from ui.textual_ui.screens.game_play import GamePlayScreen
from ui.textual_ui.screens.hero_select import HeroSelectScreen
from ui.textual_ui.screens.main_menu import MainMenuScreen
from ui.textual_ui.widgets.phase_indicator import PhaseIndicator
from ui.textual_ui.widgets.player_panel import PlayerPanel


def _siege() -> GameEngine:
    engine = GameEngine()
    engine.setup_siege_challenge(seed=42)
    engine.choose_heroes({0: "liubei", 1: "ganning", 2: "guanyu"})
    engine.start_game()
    return engine


def test_both_opponents_get_a_turn_in_the_last_round():
    engine = _siege()
    human, first, second = engine.players
    assert engine.current_player is human
    assert [player.hand_count for player in engine.players] == [SIEGE_OPENING_HAND_SIZE, 4, 4]
    assert is_enemy(first, human, engine=engine)
    assert not is_enemy(first, second, engine=engine)
    engine.round_count = SIEGE_ROUND_LIMIT
    for opponent in (first, second):
        engine.next_turn()
        assert engine.current_player is opponent
        assert not engine.is_game_over()
    engine.next_turn()
    assert engine.is_game_over()
    assert engine.winner_identity == Identity.REBEL
    assert engine.round_count == SIEGE_ROUND_LIMIT
    assert engine.get_winner_message() == t("game.siege.round_limit", limit=SIEGE_ROUND_LIMIT)


@pytest.mark.parametrize("player_alive", [True, False])
def test_siege_checks_elimination(player_alive):
    engine = _siege()
    human, first, second = engine.players
    human.is_alive = player_alive
    first.is_alive = False
    assert engine.check_game_over() is (not player_alive)
    second.is_alive = False
    assert engine.check_game_over()
    assert engine.winner_identity == (Identity.LORD if player_alive else Identity.REBEL)


def test_pre_siege_identity_checkpoint(tmp_path, monkeypatch):
    monkeypatch.setenv("SANGUOSHA_DATA_HOME", str(tmp_path))
    engine = GameEngine()
    engine.setup_game(3, seed=42)
    engine.choose_heroes({0: "liubei", 1: "ganning", 2: "guanyu"})
    engine.start_game()
    engine.ai_bots = {
        player.id: AIBot(player, AIDifficulty.NORMAL) for player in engine.players[1:]
    }
    checkpoint = identity_checkpoint_path(engine.match_id)
    save_identity_checkpoint(engine, checkpoint)
    data = json.loads(checkpoint.read_text(encoding="utf-8"))
    data.pop("siege_challenge")
    checkpoint.write_text(json.dumps(data), encoding="utf-8")
    restored = load_identity_checkpoint(checkpoint)
    assert not restored.siege_challenge
    assert [player.identity for player in restored.players] == [
        player.identity for player in engine.players
    ]
    restored.round_count = SIEGE_ROUND_LIMIT
    for _ in restored.players:
        restored.next_turn()
    assert restored.round_count == SIEGE_ROUND_LIMIT + 1
    assert not restored.is_game_over()


def test_cli_lists_local_modes_and_rejects_removed_network_flags():
    command = [sys.executable, "-m", "main"]
    help_text = subprocess.check_output([*command, "--help"], encoding="utf-8")
    assert all(flag in help_text for flag in ("--replay", "--latest-report", "--resume-practice"))
    for flag in ("--server", "--connect", "--lan-preview"):
        assert flag not in help_text
        result = subprocess.run([*command, flag], capture_output=True, check=False)
        assert result.returncode == 2
        assert b"unrecognized arguments" in result.stderr


@pytest.mark.asyncio
@pytest.mark.parametrize(("size", "locale"), [((80, 24), "zh_CN"), ((120, 40), "en_US")])
async def test_keyboard_siege_resume_and_report(size, locale, tmp_path, monkeypatch):
    async def wait_for(pilot, ready):
        async def wait():
            while not ready():
                await pilot.pause(0.02)

        await asyncio.wait_for(wait(), timeout=10)

    monkeypatch.setenv("SANGUOSHA_DATA_HOME", str(tmp_path))
    old_locale = get_locale()
    set_locale(locale)
    try:
        app = SanguoshaApp()
        async with app.run_test(size=size) as pilot:
            await pilot.press("tab", "tab", "enter")
            await wait_for(
                pilot,
                lambda: (
                    isinstance(app.screen, HeroSelectScreen)
                    and isinstance(app.screen.focused, Button)
                ),
            )
            assert [hero.kingdom for hero in app.screen.heroes] == list(Kingdom)
            hero_box = app.screen.query_one("#hero-box")
            assert hero_box.scroll_y == 0
            assert app.screen.query_one("#siege-rules").region.y >= hero_box.content_region.y
            assert t(
                "ui.siege.rules", hand=SIEGE_OPENING_HAND_SIZE, limit=SIEGE_ROUND_LIMIT
            ) in str(app.screen.query_one("#siege-rules", Static).render())
            await pilot.press("escape")
            assert isinstance(app.screen, MainMenuScreen)
            await pilot.click("#btn-siege")
            await wait_for(
                pilot,
                lambda: (
                    isinstance(app.screen, HeroSelectScreen)
                    and isinstance(app.screen.focused, Button)
                ),
            )
            # Select the Shu candidate so there is no optional pre-judgment prompt.
            await pilot.press("down", "enter")
            await wait_for(
                pilot,
                lambda: (
                    isinstance(app.screen, GamePlayScreen) and app.screen._play_request is not None
                ),
            )
            engine = app.screen.engine
            assert engine.siege_challenge
            phase = app.screen.query_one(PhaseIndicator)
            assert t("ui.siege.round", count=1, limit=SIEGE_ROUND_LIMIT) in phase.render()
            opponent_panels = list(app.screen.query(PlayerPanel))
            assert len(opponent_panels) == 2
            assert all(t("ui.play.hidden_role") not in panel.render() for panel in opponent_panels)
            path = identity_checkpoint_path(engine.match_id)
            assert path.is_file()
            await pilot.press("q")
            await wait_for(pilot, lambda: app._exit)

        saved = load_identity_checkpoint(path)
        assert saved.siege_challenge
        app = SanguoshaApp()
        async with app.run_test(size=size) as pilot:
            await pilot.press("tab", "enter")
            await wait_for(
                pilot,
                lambda: (
                    isinstance(app.screen, GamePlayScreen) and app.screen._play_request is not None
                ),
            )
            resumed = app.screen.engine
            assert resumed.match_id == saved.match_id
            assert resumed.siege_challenge
            for opponent in resumed.players[1:]:
                opponent.is_alive = False
            assert resumed.check_game_over()
            await pilot.press("e")
            await wait_for(pilot, lambda: isinstance(app.screen, GameOverScreen))
            assert app.screen.report.mode == "siege"
            assert app.screen.report.winner == "lord"
            report = MatchHistory().latest()
            assert report is not None and report.mode == "siege"
            assert not path.exists()
            await pilot.click("#btn-again")
            await wait_for(pilot, lambda: isinstance(app.screen, HeroSelectScreen))
            assert app.screen.siege_challenge
    finally:
        set_locale(old_locale)
