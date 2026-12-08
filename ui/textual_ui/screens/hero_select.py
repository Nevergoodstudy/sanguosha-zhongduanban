"""武将选择界面"""

from __future__ import annotations

import copy
from typing import TYPE_CHECKING, cast

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container
from textual.screen import Screen
from textual.widgets import Button, Static

from game.constants import SIEGE_OPENING_HAND_SIZE, SIEGE_ROUND_LIMIT
from game.hero import Kingdom
from i18n import kingdom_name
from i18n import t as _t
from ui.textual_ui.motion import fade_in

if TYPE_CHECKING:
    from game.hero import Hero
    from ui.textual_ui.app import SanguoshaApp


class HeroSelectScreen(Screen):
    """武将选择界面"""

    BINDINGS = [
        Binding("up", "app.focus_previous", show=False),
        Binding("down", "app.focus_next", show=False),
        Binding("escape", "go_back", show=False),
        *(Binding(str(number), f"choose_hero({number})", show=False) for number in range(1, 6)),
    ]
    CSS = """
    HeroSelectScreen {
        align: center middle;
    }
    #hero-box {
        width: 80;
        height: auto;
        max-width: 100%;
        max-height: 90%;
        border: double magenta;
        padding: 1 2;
        overflow-y: auto;
    }
    #hero-title {
        text-align: center;
        text-style: bold;
        color: magenta;
        margin-bottom: 1;
    }
    #hero-box.siege #hero-title, #hero-box.siege .hero-btn {
        margin-bottom: 0;
    }
    #siege-rules {
        margin-bottom: 1;
    }
    .hero-btn {
        width: 100%;
        margin: 0 0 1 0;
    }
    .hero-btn:focus {
        border: heavy $accent;
        text-style: bold underline;
    }
    #hero-keys {
        dock: bottom;
        text-align: center;
    }
    """

    def __init__(
        self, player_count: int, difficulty: str, role_preference: str = "lord", *,
        practice: bool = False, siege_challenge: bool = False,
    ):
        super().__init__()
        self.player_count = player_count
        self.difficulty = difficulty
        self.role_preference = role_preference
        self.practice = practice
        self.siege_challenge = siege_challenge
        self.heroes: list[Hero] = []
        self.is_lord = False

    def on_mount(self) -> None:
        """初始化引擎并准备武将选项"""
        from game.engine import GameEngine
        from game.player import Identity
        from game.skill import SkillSystem

        engine = GameEngine()
        if self.siege_challenge:
            engine.setup_siege_challenge()
        else:
            engine.setup_game(
                self.player_count, human_player_index=0, role_preference=self.role_preference,
                seed=42 if self.practice else None,
            )

        skill_system = SkillSystem(engine)
        engine.set_skill_system(skill_system)

        app = cast("SanguoshaApp", self.app)
        app._engine = engine
        app._difficulty = self.difficulty

        # 准备武将选项
        all_heroes = engine.hero_repo.get_all_heroes()
        assert engine.human_player is not None
        self.is_lord = engine.human_player.identity == Identity.LORD

        lord_heroes = [h for h in all_heroes if any(s.is_lord_skill for s in h.skills)]
        normal_heroes = [h for h in all_heroes if not any(s.is_lord_skill for s in h.skills)]

        if self.practice:
            liubei = engine.hero_repo.get_hero("liubei")
            assert liubei is not None
            self.heroes = [liubei]
        elif self.siege_challenge:
            for faction_id in Kingdom:
                faction = [hero for hero in all_heroes if hero.kingdom == faction_id]
                if faction:
                    self.heroes.append(engine.rng.choice(faction))
        elif self.is_lord:
            available = lord_heroes.copy()
            remaining = 5 - len(available)
            if remaining > 0:
                extra = engine.rng.sample(normal_heroes, min(remaining, len(normal_heroes)))
                available.extend(extra)
            engine.rng.shuffle(available)
            self.heroes = available[:5]
        else:
            self.heroes = engine.rng.sample(normal_heroes, min(3, len(normal_heroes)))

        # 动态创建按钮
        box = self.query_one("#hero-box")
        title = _t("ui.hero.practice") if self.practice else _t("ui.hero.choose")
        if self.is_lord and not self.practice:
            title = _t("ui.hero.lord")
        if self.siege_challenge:
            title = _t("ui.menu.siege")
        box.query_one("#hero-title", Static).update(title)

        for i, hero in enumerate(self.heroes):
            kingdom = kingdom_name(hero.kingdom.value)
            skills_text = " / ".join(s.display_name for s in hero.skills)
            label = _t("ui.hero.option", hero=hero.display_name, kingdom=kingdom, hp=hero.max_hp, skills=skills_text)
            btn = Button(f"{i + 1}. {label}", id=f"hero-{i}", classes="hero-btn", variant="primary")
            box.mount(btn)
        fade_in(box)
        self.call_after_refresh(lambda: self.query_one("#hero-0").focus())

    def compose(self) -> ComposeResult:
        with Container(id="hero-box", classes="siege" if self.siege_challenge else None):
            yield Static(_t("ui.hero.choose"), id="hero-title")
            if self.siege_challenge:
                yield Static(
                    _t("ui.siege.rules", hand=SIEGE_OPENING_HAND_SIZE, limit=SIEGE_ROUND_LIMIT),
                    id="siege-rules",
                )
        yield Static(_t("ui.hero.keys"), id="hero-keys")

    def action_choose_hero(self, number: int) -> None:
        """Press the numbered hero button if that candidate exists."""
        if number <= len(self.heroes):
            self.query_one(f"#hero-{number - 1}", Button).press()

    def action_go_back(self) -> None:
        """Return to the menu before committing to a hero."""
        self.app.pop_screen()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        btn_id = event.button.id or ""
        if btn_id.startswith("hero-"):
            idx = int(btn_id.split("-")[1])
            chosen = self.heroes[idx]
            self._finish_setup(chosen)

    def _finish_setup(self, chosen_hero: Hero) -> None:
        """完成选将并进入游戏"""
        from ai.bot import AIBot, AIDifficulty
        from game.player import Identity

        engine = cast("SanguoshaApp", self.app)._engine
        assert engine is not None and engine.human_player is not None
        hero = copy.deepcopy(chosen_hero)
        engine.human_player.set_hero(hero)

        if self.practice:
            engine.choose_heroes({1: "ganning"})
            self._arrange_practice_deck()
        if not self.practice:
            available = [h for h in engine.hero_repo.get_all_heroes() if h.id != hero.id]
            ai_choices = {}
            for p in engine.players:
                if not p.is_ai or p.hero is not None:
                    continue
                lord_pool = [
                    h for h in available if any(s.is_lord_skill for s in h.skills)
                ] if p.identity == Identity.LORD else []
                choice = engine.rng.choice(lord_pool or available)
                ai_choices[p.id] = choice.id
                available.remove(choice)
            engine.choose_heroes(ai_choices)

        # 设置 AI
        difficulty = AIDifficulty(self.difficulty)
        for p in engine.players:
            if p.is_ai:
                engine.ai_bots[p.id] = AIBot(p, difficulty)

        engine.start_game()
        if self.practice:
            engine.players[0].hp = 2
            engine.players[1].hp = 1

        # 跳过所有 setup screens，进入游戏
        from .game_play import GamePlayScreen

        self.app.switch_screen(GamePlayScreen(practice=self.practice))

    def _arrange_practice_deck(self) -> None:
        from game.card import CardName

        engine = cast("SanguoshaApp", self.app)._engine
        assert engine is not None
        deck = engine.deck
        opening = [
            CardName.SHA, CardName.SHAN, CardName.SHAN, CardName.SHAN,
            CardName.SHAN, CardName.SHA, CardName.SHA, CardName.SHA,
            CardName.SHAN, CardName.SHAN, CardName.SHA, CardName.SHA,
            CardName.SHA, CardName.SHAN,
        ]
        arranged = []
        for name in opening:
            index = next(i for i, card in enumerate(deck.draw_pile) if card.name == name)
            arranged.append(deck.draw_pile.pop(index))
        deck.put_on_top(list(reversed(arranged)))
