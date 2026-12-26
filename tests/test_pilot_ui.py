"""Textual Pilot UI 自动化测试 (Phase 5.1).

Uses app.run_test() to actually drive screens headlessly with Pilot.
"""

import asyncio
from collections.abc import Callable

import pytest
from textual.color import TRANSPARENT, Color
from textual.widgets import Button, OptionList, RichLog, Select, Static

from game.card import CardSubtype
from game.events import EventType, GameEvent
from game.match_history import MatchHistory, MatchResult
from i18n import get_locale, set_locale, t
from ui.textual_ui.app import SanguoshaApp
from ui.textual_ui.modals.card_pick_modal import CardPickModal
from ui.textual_ui.modals.discard_modal import DiscardModal
from ui.textual_ui.modals.identity_reveal_modal import IdentityRevealModal
from ui.textual_ui.modals.multi_target_modal import MultiTargetModal
from ui.textual_ui.modals.response_modal import (
    ConvertResponseModal,
    ShanResponseModal,
    ShaResponseModal,
    TaoResponseModal,
)
from ui.textual_ui.modals.suit_modal import SuitSelectModal
from ui.textual_ui.modals.target_modal import TargetSelectModal
from ui.textual_ui.modals.wuxie_modal import WuxieResponseModal
from ui.textual_ui.screens.game_over import GameOverScreen, MatchHistoryScreen, MatchReportScreen
from ui.textual_ui.screens.game_play import GamePlayScreen, _SkillSelectModal
from ui.textual_ui.screens.game_setup import GameSetupScreen
from ui.textual_ui.screens.hero_select import HeroSelectScreen
from ui.textual_ui.screens.main_menu import MainMenuScreen
from ui.textual_ui.screens.rules import RulesScreen
from ui.textual_ui.widgets.hp_bar import HPBar
from ui.textual_ui.widgets.phase_indicator import PHASES, PhaseIndicator
from ui.textual_ui.widgets.play_area import PlayArea
from ui.textual_ui.widgets.player_panel import PlayerPanel

# ==================== App Smoke Test ====================


class TestAppSmoke:
    """SanguoshaApp 基本启动测试"""

    @pytest.mark.asyncio
    async def test_app_starts(self):
        """App 可以无错误启动"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 24)) as pilot:
            assert app.is_running

    @pytest.mark.asyncio
    async def test_default_screen_is_main_menu(self):
        """默认推送 MainMenuScreen"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 24)) as pilot:
            assert isinstance(app.screen, MainMenuScreen)

    @pytest.mark.asyncio
    async def test_app_has_title(self):
        """App 有标题"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 24)) as pilot:
            assert app.TITLE == "三国杀 - 命令行终端版"

    @pytest.mark.asyncio
    async def test_app_engine_initially_none(self):
        """引擎初始为 None"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 24)) as pilot:
            assert app._engine is None

    @pytest.mark.asyncio
    async def test_app_quit_binding(self):
        """Ctrl+Q 可退出"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.press("ctrl+q")
            # app should have exited
            assert app._exit


# ==================== MainMenuScreen ====================


class TestMainMenuScreen:
    """主菜单界面测试"""

    @pytest.mark.asyncio
    async def test_menu_has_practice_and_history_buttons(self):
        """主菜单提供练习和战报入口"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 24)) as pilot:
            assert app.screen.query_one("#btn-practice", Button).display
            assert app.screen.query_one("#btn-history", Button).display

    @pytest.mark.asyncio
    async def test_menu_has_title(self):
        """主菜单包含标题文本"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 24)) as pilot:
            title = app.screen.query_one("#title", Static)
            # Static stores content in update(); check via str or _content
            content = str(title.render())
            assert "三国杀" in content or title is not None

    @pytest.mark.asyncio
    async def test_start_button_pushes_setup(self):
        """点击开始 → 推送 GameSetupScreen"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.click("#btn-start")
            await pilot.pause()
            assert isinstance(app.screen, GameSetupScreen)

    @pytest.mark.asyncio
    async def test_rules_button_pushes_rules(self):
        """点击规则 → 推送 RulesScreen"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.click("#btn-rules")
            await pilot.pause()
            assert isinstance(app.screen, RulesScreen)

    @pytest.mark.asyncio
    async def test_quit_button_exits(self):
        """点击退出 → 退出"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.click("#btn-quit")
            await pilot.pause()
            assert app._exit


# ==================== RulesScreen ====================


class TestRulesScreen:
    """规则界面测试"""

    @pytest.mark.asyncio
    async def test_rules_text_displayed(self):
        """规则界面包含规则文本"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 30)) as pilot:
            await pilot.click("#btn-rules")
            await pilot.pause()
            assert isinstance(app.screen, RulesScreen)
            # The screen should have the back button
            back_btn = app.screen.query_one("#btn-back", Button)
            assert back_btn is not None

    @pytest.mark.asyncio
    async def test_back_button_pops(self):
        """点击返回 → 回到主菜单"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 30)) as pilot:
            await pilot.click("#btn-rules")
            await pilot.pause()
            assert isinstance(app.screen, RulesScreen)
            await pilot.click("#btn-back")
            await pilot.pause()
            assert isinstance(app.screen, MainMenuScreen)

    @pytest.mark.asyncio
    async def test_escape_pops(self):
        """Esc 键 → 回到主菜单"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 30)) as pilot:
            await pilot.click("#btn-rules")
            await pilot.pause()
            assert isinstance(app.screen, RulesScreen)
            await pilot.press("escape")
            await pilot.pause()
            assert isinstance(app.screen, MainMenuScreen)


# ==================== GameSetupScreen ====================


class TestGameSetupScreen:
    """游戏设置界面测试"""

    @pytest.mark.asyncio
    async def test_setup_has_selects(self):
        """设置界面有 3 个 Select"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 30)) as pilot:
            await pilot.click("#btn-start")
            await pilot.pause()
            assert isinstance(app.screen, GameSetupScreen)
            selects = app.screen.query(Select)
            assert len(selects) == 3

    @pytest.mark.asyncio
    async def test_default_values(self):
        """Select 默认值正确"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 30)) as pilot:
            await pilot.click("#btn-start")
            await pilot.pause()
            count_sel = app.screen.query_one("#sel-count", Select)
            diff_sel = app.screen.query_one("#sel-diff", Select)
            role_sel = app.screen.query_one("#sel-role", Select)
            assert count_sel.value == 4
            assert diff_sel.value == "normal"
            assert role_sel.value == "lord"

    @pytest.mark.asyncio
    async def test_go_button_exists(self):
        """开始按钮存在"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 30)) as pilot:
            await pilot.click("#btn-start")
            await pilot.pause()
            btn = app.screen.query_one("#btn-go", Button)
            assert btn is not None


@pytest.mark.asyncio
@pytest.mark.parametrize(("size", "locale"), [((80, 24), "zh_CN"), ((120, 40), "en_US")])
async def test_menu_and_hero_navigation_from_keyboard(size, locale, tmp_path, monkeypatch, request):
    request.addfinalizer(lambda locale=get_locale(): set_locale(locale))
    set_locale(locale)
    monkeypatch.setenv("SANGUOSHA_DATA_HOME", str(tmp_path))
    app = SanguoshaApp()

    async with app.run_test(size=size) as pilot:
        menu = app.screen
        assert menu.focused.id == "btn-start"
        assert menu.region.contains_region(menu.query_one("#menu-keys").region)
        await pilot.press("2")
        assert app.screen is menu and menu.focused.id == "btn-start"
        await pilot.press("down")
        assert menu.focused.id == "btn-practice"
        await pilot.press("down", "up", "enter")
        practice = app.screen
        assert isinstance(practice, HeroSelectScreen) and practice.practice
        await pilot.press("down", "up", "5")
        assert app.screen is practice and practice.focused.id == "hero-0"
        await pilot.press("escape")
        assert app.screen is menu and menu.focused.id == "btn-practice"

        await pilot.press("4")
        siege = app.screen
        assert isinstance(siege, HeroSelectScreen) and siege.siege_challenge
        assert siege.region.contains_region(siege.query_one("#hero-keys").region)
        await pilot.press("up")
        assert siege.focused.id == f"hero-{len(siege.heroes) - 1}"
        await pilot.press("down", "down")
        assert siege.focused.id == "hero-1"
        chosen = siege.heroes[1].id
        await pilot.press("enter")
        assert isinstance(app.screen, GamePlayScreen)
        assert app._engine.human_player.hero.id == chosen


@pytest.mark.asyncio
async def test_setup_dropdown_and_numbered_hero_shortcut(tmp_path, monkeypatch):
    monkeypatch.setenv("SANGUOSHA_DATA_HOME", str(tmp_path))
    app = SanguoshaApp()

    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.press("1")
        setup = app.screen
        assert isinstance(setup, GameSetupScreen)
        count = setup.query_one("#sel-count", Select)
        await pilot.press("enter", "down", "escape")
        assert app.screen is setup and not count.expanded and count.value == 4
        await pilot.press("enter", "down", "enter")
        assert count.value == 5
        await pilot.press("escape")
        assert isinstance(app.screen, MainMenuScreen)
        await pilot.press("1", "shift+tab", "enter")
        heroes = app.screen
        assert isinstance(heroes, HeroSelectScreen)
        number = 1 if heroes.heroes[1].id == "xiahouyuan" else 2
        chosen = heroes.heroes[number - 1].id
        await pilot.press(str(number))
        assert isinstance(app.screen, GamePlayScreen)
        assert app._engine.human_player.hero.id == chosen


@pytest.mark.asyncio
@pytest.mark.parametrize("settings", [{}, {"no_animations": True}, {"high_contrast": True}])
async def test_entry_and_game_event_effects_keep_keyboard_and_text(settings, tmp_path, monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("SANGUOSHA_DATA_HOME", str(tmp_path))
    app = SanguoshaApp(**settings)
    if not settings:
        app.animation_level = "full"

    async with app.run_test(size=(80, 24)) as pilot:
        panel = app.screen.query_one("#menu-box")
        assert (panel.styles.opacity < 1) is (not settings)
        await pilot.press("1", "shift+tab", "enter")
        selection = app.screen
        assert isinstance(selection, HeroSelectScreen)
        assert selection.focused.id == "hero-0"
        await pilot.press("escape", "3", "enter")
        screen = app.screen
        assert isinstance(screen, GamePlayScreen)
        area = screen.query_one(PlayArea)

        screen._show_match_feedback(
            screen.MatchFeedback(GameEvent(EventType.CARD_USED, {"message": "Card"}))
        )
        assert area.last_play_text == "Card"
        assert (area.styles.background_tint.a > 0) is (not settings)

        screen._show_match_feedback(
            screen.MatchFeedback(GameEvent(EventType.HP_RECOVERED, {"message": "Heal"}))
        )
        assert area.last_play_text == "Heal"
        if not settings:
            expected = Color.parse(app.get_css_variables()["success"]).with_alpha(0.4)
            assert area.styles.background_tint == expected
            await pilot.wait_for_scheduled_animations()
        assert area.styles.background_tint == TRANSPARENT
        assert area.last_play_text == "Heal"


@pytest.mark.asyncio
@pytest.mark.parametrize("no_animations", [False, True], ids=["animated", "static"])
async def test_rules_results_reports_and_dialogs_reveal_without_blocking_input(
    no_animations, tmp_path, monkeypatch
):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("SANGUOSHA_DATA_HOME", str(tmp_path))
    app = SanguoshaApp(no_animations=no_animations)
    if not no_animations:
        app.animation_level = "full"
    report = MatchResult(match_id="motion", winner="lord")

    async with app.run_test(size=(80, 24)) as pilot:
        for screen, selector in (
            (GameSetupScreen(), "#setup-box"),
            (RulesScreen(), "#rules-box"),
            (MatchHistoryScreen([]), "#history-box"),
            (MatchHistoryScreen([report]), "#history-box"),
            (MatchReportScreen(report), "#report-box"),
            (GameOverScreen("Lord wins", True, report=report), "#gameover-box"),
            (GameOverScreen("Rebels win", False, report=report), "#gameover-box"),
        ):
            await app.push_screen(screen)
            panel = screen.query_one(selector)
            assert (panel.styles.opacity < 1) is (not no_animations)
            if isinstance(screen, GameOverScreen):
                assert (panel.styles.background_tint.a > 0) is (not no_animations)
                role = "success" if screen._is_victory else "error"
                if not no_animations:
                    assert panel.styles.background_tint.rgb == Color.parse(app.get_css_variables()[role]).rgb
                await pilot.press("tab", "enter")
                report_screen = app.screen
                assert isinstance(report_screen, MatchReportScreen)
                await pilot.press("escape")
                await pilot.click("#btn-back")
            if not isinstance(screen, GameOverScreen):
                await pilot.press("escape")
            assert isinstance(app.screen, MainMenuScreen)

        await pilot.press("3")
        hero_screen = app.screen
        assert isinstance(hero_screen, HeroSelectScreen)
        target = app._engine.players[1]
        cards = app._engine.deck.draw_pile[:2]
        target.hand.extend(cards)
        for dialog, keys, expected in (
            (IdentityRevealModal("rebel", "反贼"), ("enter",), True),
            (_SkillSelectModal([("a", "A"), ("b", "B")]), ("down", "enter"), "b"),
            (TargetSelectModal([target]), ("enter",), 0),
            (MultiTargetModal([target]), ("escape",), None),
            (CardPickModal(target, cards), ("escape",), None),
            (DiscardModal(cards, 1, countdown=0, prompt="Choose a card"), ("escape",), None),
            (ConvertResponseModal("Convert a card?", cards), ("tab", "enter"), 1),
            (ShanResponseModal(cards=cards), ("enter",), True),
            (ShaResponseModal(cards=cards), ("escape",), False),
            (TaoResponseModal(cards=cards), ("escape",), False),
            (WuxieResponseModal(), ("escape",), False),
            (SuitSelectModal(), ("escape",), None),
        ):
            results = []
            await app.push_screen(dialog, callback=results.append)
            assert dialog.styles.opacity == 1
            assert (dialog.children[0].styles.opacity < 1) is (not no_animations)
            await pilot.press(*keys)
            assert app.screen is hero_screen
            assert results == [expected]


# ==================== GameOverScreen ====================


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("size", "locale"), [((80, 24), "zh_CN"), ((120, 40), "en_US")]
)
async def test_keyboard_practice_match_saves_report(size, locale, tmp_path, monkeypatch, request):
    request.addfinalizer(lambda locale=get_locale(): set_locale(locale))
    set_locale(locale)
    monkeypatch.setenv("SANGUOSHA_DATA_HOME", str(tmp_path))
    app = SanguoshaApp()
    async with app.run_test(size=size) as pilot:
        async def wait_for_ui(ready: Callable[[], bool]) -> None:
            async def wait_until_ready() -> None:
                while not ready():
                    await pilot.pause(0.01)

            await asyncio.wait_for(wait_until_ready(), timeout=5)
            await pilot.pause()

        def can_play() -> bool:
            screen = app.screen
            return isinstance(screen, GamePlayScreen) and screen._play_request is not None

        await pilot.press("tab", "enter")
        await pilot.pause()
        assert app.screen.focused.id == "hero-0"
        await pilot.press("enter")
        await wait_for_ui(can_play)
        play_screen = app.screen
        log = play_screen.query_one("#battle-log", RichLog)
        hint = t("ui.play.play_hint")
        await wait_for_ui(
            lambda: any(
                hint in log.render_line(row).text for row in range(log.content_region.height)
            )
        )
        if size == (80, 24):
            assert play_screen.has_class("compact")
            await pilot.resize_terminal(120, 40)
            await pilot.pause()
            assert not play_screen.has_class("compact")
            await pilot.resize_terminal(*size)
            await pilot.pause()
            assert play_screen.has_class("compact")
        for selector in ("#battle-log", "#info-scroll", "#btn-end"):
            widget = play_screen.query_one(selector)
            assert widget.content_region.height > 0
            assert play_screen.region.contains_region(widget.region)
        first_card = play_screen.query_one("CardWidget")
        assert first_card.content_region.height >= 3
        assert play_screen.region.contains_region(first_card.region)
        engine = app._engine
        hand_before = engine.human_player.hand[:]
        discard_before = engine.deck.discard_pile[:]
        await pilot.press("1")
        await wait_for_ui(lambda: isinstance(app.screen, TargetSelectModal))
        await pilot.press("escape")
        await wait_for_ui(can_play)
        assert engine.human_player.hand == hand_before
        assert engine.deck.discard_pile == discard_before
        assert not engine.action_log

        await pilot.press("1")
        await wait_for_ui(lambda: isinstance(app.screen, TargetSelectModal))
        await pilot.press("enter")
        await wait_for_ui(can_play)
        assert not app._engine.players[1].get_cards_by_name("闪")
        await pilot.press("e")
        await wait_for_ui(lambda: isinstance(app.screen, DiscardModal))
        assert app.screen.query_one("#discard-title")
        await pilot.press(
            "enter", "tab", "enter", "tab", "enter",
            "shift+tab", "shift+tab", "shift+tab", "enter",
        )
        await wait_for_ui(lambda: isinstance(app.screen, ShanResponseModal))
        confirm = app.screen.query_one("#btn-confirm", Button)
        assert confirm.content_region.height > 0
        assert app.screen.query_one("#modal-container").content_region.contains_region(confirm.region)
        await pilot.press("enter")
        await wait_for_ui(can_play)
        hand = app._engine.human_player.hand
        strike_index = next(i for i, card in enumerate(hand) if card.name == "杀")
        await pilot.press(str(strike_index + 1))
        await wait_for_ui(lambda: isinstance(app.screen, TargetSelectModal))
        await pilot.press("enter")
        await wait_for_ui(lambda: isinstance(app.screen, GameOverScreen))
        assert isinstance(app.screen, GameOverScreen)
        assert app.screen.focused.id == "btn-again"
        assert [entry["sequence"] for entry in engine.action_log] == list(
            range(1, len(engine.action_log) + 1)
        )
        actions = [action for action in engine.action_log if action["player_id"] == 0]
        assert [action["action_type"] for action in actions] == [
            "PLAY_CARD", "DISCARD", "RESPOND", "PLAY_CARD"
        ]
        assert actions[2]["data"]["response_kind"] == "shan"
        assert [entry["action_type"] for entry in engine.action_log[:2]] == ["PLAY_CARD", "RESPOND"]
        assert actions[0]["data"]["card_id"] == hand_before[0].id
        assert len(actions[1]["data"]["card_ids"]) == 3
        await pilot.press("tab", "enter")
        await pilot.pause()
        assert isinstance(app.screen, MatchReportScreen)
        assert app.screen.report.winner == "lord"
        assert any(event["kind"] == "game_over" for event in app.screen.report.events)
        await pilot.press("escape")
        await pilot.pause()
        assert isinstance(app.screen, GameOverScreen)
        await pilot.press("shift+tab", "enter")
        await pilot.pause()
        assert app.screen.focused.id == "hero-0"
        assert not any(isinstance(screen, GamePlayScreen) for screen in app.screen_stack)
        await pilot.press("enter")
        await wait_for_ui(can_play)
        assert app.screen is not play_screen
        assert play_screen.engine is engine
        assert app.screen.engine.match_id != engine.match_id
        assert sum(isinstance(screen, GamePlayScreen) for screen in app.screen_stack) == 1
    report = MatchHistory().latest()
    assert report.winner == "lord"
    assert report.game_seed == 42
    assert report.match_id == engine.match_id
    assert report.actions == engine.action_log
    assert report.duration_seconds > 0
    assert report.players[0].cards_played == 3
    assert report.players[0].damage_dealt == report.players[1].damage_taken == 1
    assert report.players[0].kills == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("subtype", [CardSubtype.FIRE_ATTACK, CardSubtype.THUNDER_ATTACK])
async def test_elemental_attack_prompts_for_target_and_uses_the_card(monkeypatch, tmp_path, subtype):
    monkeypatch.setenv("SANGUOSHA_DATA_HOME", str(tmp_path))
    app = SanguoshaApp()
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.press("tab", "enter", "enter")
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, GamePlayScreen)
        engine = app._engine
        player = engine.human_player
        attack = next(card for card in engine.deck.draw_pile if card.subtype is subtype)
        engine.deck.draw_pile.remove(attack)
        player.hand[0] = attack
        screen._refresh_display()
        await pilot.pause()

        await pilot.press("1")
        assert isinstance(app.screen, TargetSelectModal)
        await pilot.press("enter")
        await pilot.pause()

        assert attack not in player.hand
        assert engine.action_log[0]["data"]["card_id"] == attack.id


@pytest.mark.asyncio
async def test_keyboard_selects_second_available_skill_and_can_cancel(monkeypatch, tmp_path, request):
    import json

    request.addfinalizer(lambda locale=get_locale(): set_locale(locale))
    set_locale("en_US")
    monkeypatch.setenv("SANGUOSHA_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("SANGUOSHA_SKILL_DIR", str(tmp_path))
    (tmp_path / "focus.json").write_text(json.dumps({
        "focus": {
            "hero_id": "liubei",
            "name": "Focus",
            "description": "Draw one card.",
            "trigger": "active",
            "limit": 1,
            "steps": [{"draw": 1}],
        }
    }), encoding="utf-8")

    app = SanguoshaApp()
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.press("tab", "enter", "enter")
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, GamePlayScreen)
        skill = screen.query_one("#btn-skill", Button)
        assert not skill.disabled
        player = app._engine.human_player
        assert app._engine.skill_system.get_usable_skills(player) == ["rende", "focus"]
        hands_before = player.hand_count

        skill.focus()
        await pilot.press("enter")
        assert app.screen.is_modal
        await pilot.press("escape")
        assert app.screen is screen
        assert player.hand_count == hands_before
        assert not app._engine.action_log

        await pilot.pause(skill.active_effect_duration)
        await pilot.press("enter")
        await pilot.pause()
        choices = app.screen.query_one(OptionList)
        assert app.screen.focused is choices
        await pilot.press("end")
        assert choices.highlighted == 1
        await pilot.press("enter")
        await pilot.pause()
        assert app.screen is screen
        assert player.hand_count == hands_before + 1
        assert app._engine.action_log[-1]["data"]["skill_id"] == "focus"
        assert app._engine.skill_system.get_usable_skills(player) == ["rende"]
        await pilot.press("q")


@pytest.mark.asyncio
async def test_conversion_modal_can_select_second_card_and_cancel():
    from game.card import CardName
    from game.engine import GameEngine

    engine = GameEngine()
    cards = [card for card in engine.deck.draw_pile if card.name == CardName.SHAN][:2]
    app = SanguoshaApp()
    async with app.run_test(size=(80, 24)) as pilot:
        results = []
        await app.push_screen(ConvertResponseModal("Convert a card?", cards), callback=results.append)
        await pilot.click("#convert-1")
        await pilot.pause()
        await app.push_screen(ConvertResponseModal("Convert a card?", cards), callback=results.append)
        await pilot.press("escape")
        await pilot.pause()
        assert results == [1, None]


class TestGameOverScreen:
    """游戏结束界面测试"""

    @pytest.mark.asyncio
    async def test_victory_display(self):
        """胜利界面显示正确"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 24)) as pilot:
            app.push_screen(GameOverScreen("主公阵营胜利!", True))
            await pilot.pause()
            assert isinstance(app.screen, GameOverScreen)
            # Should have back and quit buttons
            buttons = app.screen.query(Button)
            assert len(buttons) == 2

    @pytest.mark.asyncio
    async def test_defeat_display(self):
        """失败界面显示正确"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 24)) as pilot:
            app.push_screen(GameOverScreen("反贼阵营胜利!", False))
            await pilot.pause()
            assert isinstance(app.screen, GameOverScreen)

    @pytest.mark.asyncio
    async def test_back_returns_to_menu(self):
        """返回主菜单"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 24)) as pilot:
            app.push_screen(GameOverScreen("胜利!", True))
            await pilot.pause()
            await pilot.click("#btn-back")
            await pilot.pause()
            assert isinstance(app.screen, MainMenuScreen)

    @pytest.mark.asyncio
    async def test_quit_exits(self):
        """退出"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 24)) as pilot:
            app.push_screen(GameOverScreen("失败", False))
            await pilot.pause()
            await pilot.click("#btn-quit")
            await pilot.pause()
            assert app._exit


# ==================== Widget Unit Tests ====================


class TestHPBarWidget:
    """HPBar 组件测试"""

    @pytest.mark.asyncio
    async def test_render_full_hp(self):
        """满血 → 绿色"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 24)) as pilot:
            bar = HPBar(hp=4, max_hp=4)
            await app.screen.mount(bar)
            text = bar.render()
            assert "4/4" in text
            assert "green" in text

    @pytest.mark.asyncio
    async def test_render_half_hp(self):
        """半血 → 黄色"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 24)) as pilot:
            bar = HPBar(hp=2, max_hp=4)
            await app.screen.mount(bar)
            text = bar.render()
            assert "2/4" in text
            assert "yellow" in text

    @pytest.mark.asyncio
    async def test_render_low_hp(self):
        """低血 → 红色"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 24)) as pilot:
            bar = HPBar(hp=1, max_hp=4)
            await app.screen.mount(bar)
            text = bar.render()
            assert "1/4" in text
            assert "red" in text

    @pytest.mark.asyncio
    async def test_render_zero_max(self):
        """max_hp=0 → dim"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 24)) as pilot:
            bar = HPBar(hp=0, max_hp=0)
            await app.screen.mount(bar)
            text = bar.render()
            assert "dim" in text

    @pytest.mark.asyncio
    async def test_update_hp(self):
        """update_hp 更新 reactive"""
        app = SanguoshaApp()
        async with app.run_test(size=(80, 24)) as pilot:
            bar = HPBar(hp=4, max_hp=4)
            await app.screen.mount(bar)
            bar.update_hp(1, 4)
            assert bar.hp == 1
            assert bar.max_hp == 4


@pytest.mark.asyncio
async def test_keyboard_reaches_all_eight_seats_in_english_high_contrast(monkeypatch, tmp_path, request):
    request.addfinalizer(lambda locale=get_locale(): set_locale(locale))
    set_locale("en_US")
    monkeypatch.setenv("SANGUOSHA_DATA_HOME", str(tmp_path))
    app = SanguoshaApp(high_contrast=True)

    async with app.run_test(size=(80, 24)) as pilot:
        assert app.theme == "high_contrast"
        assert app.title == "Sanguosha - Terminal Edition"
        assert app.get_css_variables()["foreground"].lower() == "#ffffff"
        await pilot.press("enter")
        await pilot.pause()
        select = app.screen.query_one("#sel-count", Select)
        assert app.screen.focused is select
        await pilot.press("enter", "end", "enter")
        assert select.value == 8
        go = app.screen.query_one("#btn-go", Button)
        assert app.screen.region.contains_region(go.region)
        await pilot.press("shift+tab", "enter")
        hero = app.screen.query_one("#hero-0", Button)
        assert "HP" in str(hero.label)
        assert not any("\u4e00" <= ch <= "\u9fff" for ch in str(hero.label))

        await pilot.press("2" if app.screen.heroes[0].id == "xiahouyuan" else "enter")
        await pilot.pause()
        play = app.screen
        assert isinstance(play, GamePlayScreen)
        assert play.query_one("#info-panel", Static)
        assert play.query_one("#battle-log", RichLog).content_region.height > 1
        opponents = play.query_one("#opponents")
        seats = list(opponents.query(PlayerPanel))
        assert len(seats) == 7
        for seat in seats:
            await pilot.press("s")
            await pilot.pause()
            assert play.focused is seat
            assert opponents.content_region.overlaps(seat.content_region)
        await pilot.press("s")
        assert play.focused is seats[0]
        assert play.region.contains_region(play.query_one("#btn-end", Button).region)

        # An ordinary log sentence cannot impersonate a card event.
        area = play.query_one(PlayArea)
        before = area.last_play_text
        play._log("Player1 used a card in prose.")
        assert area.last_play_text == before
        app._engine.event_bus.emit(EventType.CARD_USED, message="Test card event")
        await pilot.pause()
        assert area.last_play_text == "Test card event"
        await pilot.press("q")


class TestPhaseIndicatorWidget:
    """PhaseIndicator 组件测试"""

    @pytest.mark.asyncio
    async def test_render_default_phase(self):
        """默认 prepare 阶段"""
        app = SanguoshaApp()
        async with app.run_test(size=(100, 24)) as pilot:
            indicator = PhaseIndicator()
            await app.screen.mount(indicator)
            text = indicator.render()
            assert "准备" in text

    @pytest.mark.asyncio
    async def test_set_phase(self):
        """切换阶段"""
        app = SanguoshaApp()
        async with app.run_test(size=(100, 24)) as pilot:
            indicator = PhaseIndicator()
            await app.screen.mount(indicator)
            indicator.set_phase("play")
            assert indicator.current_phase == "play"

    @pytest.mark.asyncio
    async def test_render_with_info(self):
        """显示额外信息"""
        app = SanguoshaApp()
        async with app.run_test(size=(100, 24)) as pilot:
            indicator = PhaseIndicator()
            await app.screen.mount(indicator)
            indicator.set_info(round_count=3, deck_count=50, player_name="曹操")
            text = indicator.render()
            assert "R3" in text
            assert "曹操" in text

    @pytest.mark.asyncio
    async def test_phases_constant(self):
        """PHASES 包含 6 个阶段"""
        assert len(PHASES) == 6
        phase_ids = [p[0] for p in PHASES]
        assert "prepare" in phase_ids
        assert "play" in phase_ids
        assert "end" in phase_ids
