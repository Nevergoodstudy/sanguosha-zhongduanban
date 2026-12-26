"""Regression cases through the same action and turn paths used by the terminal."""

import asyncio
from collections import Counter

import pytest

from ai.bot import AIBot
from game.card import CardSuit, CardType
from game.engine import GameEngine, GamePhase
from game.events import EventType
from game.player import Identity
from game.skill import SkillSystem


def match(*heroes):
    engine = GameEngine()
    engine.set_skill_system(SkillSystem(engine))
    engine.setup_game(len(heroes), seed=42)
    engine.choose_heroes(dict(enumerate(heroes)))
    engine.start_game()
    for player in engine.players:
        engine.deck.draw_pile.extend(player.hand)
        player.hand.clear()
        if player.is_ai:
            engine.ai_bots[player.id] = AIBot(player)
    engine.phase = GamePhase.PLAY
    return engine


def give(engine, player, name, suit=None):
    pile = engine.deck.draw_pile
    card = next(c for c in pile if c.name == name and (suit is None or c.suit == suit))
    pile.remove(card)
    player.hand.append(card)
    return card


def test_first_death_ends_chain_and_blocks_later_actions():
    engine = match("ganning", "zhangfei", "liubei")
    lord, rebel, spy = engine.players
    rebel.identity, spy.identity = Identity.REBEL, Identity.SPY
    lord.hp = rebel.hp = 1
    lord.is_chained = rebel.is_chained = True
    card = give(engine, lord, "决斗")
    engine.deal_damage(spy, lord, 1, "fire")
    assert engine.winner_identity == Identity.REBEL
    assert rebel.is_alive and rebel.hp == 1
    end = len(engine.match_events)
    assert not engine.play_hand_card(lord, card, [spy])
    assert not engine.use_card(lord, card, [spy])
    engine.deal_damage(spy, rebel, 1)
    engine.next_turn()
    engine.turn_manager.run_turn(spy)
    assert engine.check_game_over() and engine.winner_identity == Identity.REBEL
    assert engine.current_player is lord and rebel.hp == 1
    assert len(engine.match_events) == end
    assert engine.match_events[-1]["kind"] == "game_over"


@pytest.mark.parametrize("seed", [1, 18, 551, 1007])
def test_game_over_is_last_event(seed):
    engine = GameEngine()
    engine.set_skill_system(SkillSystem(engine))
    engine.setup_headless_game(2 + seed % 7, ("easy", "normal", "hard")[seed // 7 % 3], seed)
    result = engine.run_headless_battle()
    kinds = [e["kind"] for e in engine.match_events]
    assert kinds.count("game_over") == 1 and kinds[-1] == "game_over"
    assert result["rounds"] == engine.match_events[-1]["turn"]


@pytest.mark.parametrize(
    "source,target,count,loser",
    [("ganning", "lvbu", 1, 0), ("lvbu", "ganning", 2, 1), ("ganning", "zhangfei", 1, 1)],
)
def test_duel_uses_opponents_wushuang(source, target, count, loser):
    engine = match(source, target)
    a, b = engine.players
    duel = give(engine, a, "决斗")
    give(engine, a, "杀")
    for _ in range(count):
        give(engine, b, "杀")
    assert engine.play_hand_card(a, duel, [b])
    assert [p.max_hp - p.hp for p in engine.players] == [int(i == loser) for i in range(2)]


def test_forced_duel_and_elemental_response():
    engine = match("diaochan", "ganning", "lvbu")
    owner, a, b = engine.players
    give(engine, a, "杀")
    give(engine, b, "雷杀")
    assert engine.use_active_skill("lijian", owner, [a, b], [give(engine, owner, "闪")])
    assert a.hp == a.max_hp - 1 and b.hp == b.max_hp and not b.hand


@pytest.mark.parametrize("hero,name", [("zhangfei", "酒"), ("huatuo", "顺手牵羊")])
def test_dying_repeated_rescue(hero, name):
    engine = match("ganning", hero)
    source, target = engine.players
    target.hp = 1
    give(engine, target, "桃")
    give(engine, target, name, CardSuit.DIAMOND if hero == "huatuo" else None)
    engine.deal_damage(source, target, 2)
    assert target.is_alive and target.hp == 1 and not target.hand and not target.is_drunk


def test_jiuyuan_requires_another_wu_player():
    engine = match("sunquan", "ganning")
    lord, other = engine.players
    lord.is_ai = True
    lord.hp = 1
    give(engine, lord, "桃")
    engine.deal_damage(other, lord, 1)
    assert lord.hp == 1
    other.identity = Identity.LOYALIST
    give(engine, other, "桃")
    engine.deal_damage(None, lord, 1)
    assert lord.hp == 2


@pytest.mark.parametrize(
    "hero,name,legal",
    [
        ("machao", "杀", True),
        ("guanyu", "杀", True),
        ("huangyueying", "顺手牵羊", True),
        ("huangyueying", "兵粮寸断", True),
        ("zhangfei", "杀", False),
    ],
)
def test_opposite_seat(hero, name, legal):
    engine = match(hero, "liubei", "ganning", "caocao")
    player, _, target, _ = engine.players
    card = give(engine, player, name, CardSuit.DIAMOND if hero == "guanyu" else None)
    give(engine, target, "无中生有")
    assert engine.play_hand_card(player, card, [target]) is legal
    assert (card in player.hand) is not legal


@pytest.mark.parametrize("hero,count", [("diaochan", 1), ("caoren", 3), ("xushu", 2)])
def test_end_skills_and_semantic_events(hero, count):
    engine = match(hero, "ganning")
    player = engine.current_player
    events = Counter()
    for kind in (EventType.TURN_START, EventType.TURN_END):
        engine.event_bus.subscribe(kind, lambda event: events.update([event.event_type]))
    engine.turn_manager.run_turn(player)
    assert player.hand_count == 2 + count
    assert player.flipped == (hero == "caoren")
    assert events == {EventType.TURN_START: 1, EventType.TURN_END: 1}
    assert [e["phase"] for e in engine.match_events if e["kind"] == "turn_start"] == ["prepare"]


def test_no_free_shensu_during_play():
    engine = match("xiahouyuan", "ganning")
    player, target = engine.players
    assert not engine.use_active_skill("shensu", player, [target])
    assert target.hp == target.max_hp


@pytest.mark.parametrize("name", ["杀", "决斗", "南蛮入侵", "万箭齐发"])
def test_jianxiong_takes_exact_card_once(name):
    engine = match("liubei", "caocao")
    player, target = engine.players
    card = give(engine, player, name)
    assert engine.play_hand_card(player, card, [target] if name in ("杀", "决斗") else [])
    assert target.hand == [card] and card not in engine.deck.discard_pile
    before = sum(e["kind"] == "skill" for e in engine.match_events)
    engine.deal_damage(player, target, 1)
    assert sum(e["kind"] == "skill" for e in engine.match_events) == before


@pytest.mark.parametrize("equipped", [False, True])
def test_shensu_two_distinct_costs_in_turn(equipped):
    engine = match("xiahouyuan", "ganning")
    owner, target = engine.players
    owner.is_ai = True
    owner.identity = Identity.LORD
    target.identity = Identity.REBEL
    delay = give(engine, owner, "乐不思蜀")
    owner.hand.remove(delay)
    owner.judge_area.append(delay)
    cost = next(c for c in engine.deck.draw_pile if c.card_type == CardType.EQUIPMENT)
    engine.deck.draw_pile.remove(cost)
    if equipped:
        owner.equip_card(cost)
    else:
        owner.hand.append(cost)
    engine.turn_manager.run_turn(owner)
    assert target.hp == target.max_hp - 2
    assert owner.judge_area == [delay] and not owner.get_all_cards()
    assert engine.deck.discard_pile.count(cost) == 1
    assert [a["phase"] for a in engine.action_log] == ["judge", "play"]
    assert [a["data"]["card_ids"] for a in engine.action_log] == [[], [cost.id]]


@pytest.mark.parametrize("bad", ["action", "player", "hp", "overflow", "duplicate", "invalid_id"])
def test_checkpoint_rejects_corruption_without_overwriting(tmp_path, bad):
    import json

    from game.practice_checkpoint import load_identity_checkpoint, save_identity_checkpoint

    engine = match("liubei", "ganning")
    player, target = engine.players
    assert engine.play_hand_card(player, give(engine, player, "杀"), [target])
    path = tmp_path / f"{engine.match_id}.json"
    save_identity_checkpoint(engine, path)
    data = json.loads(path.read_bytes())
    if bad == "action":
        data["actions"].append({})
    if bad == "player":
        data["actions"][0]["player_id"] = 9
    if bad == "hp":
        data["players"][0]["hp"] = -1
    if bad == "overflow":
        data["players"][0]["hp"] = player.max_hp + 1
    if bad == "duplicate":
        data["players"][0]["judge_area"].append(data["draw_pile"][0])
    if bad == "invalid_id":
        data["draw_pile"][0]["id"] = "unknown"
    path.write_text(json.dumps(data))
    contents = path.read_bytes()
    with pytest.raises(ValueError):
        load_identity_checkpoint(path)
    assert path.read_bytes() == contents


def test_checkpoint_binds_skill_pack_at_load_time(tmp_path, monkeypatch):
    import json

    from game.practice_checkpoint import load_identity_checkpoint, save_identity_checkpoint

    directory = tmp_path / "skills"
    directory.mkdir()
    monkeypatch.setenv("SANGUOSHA_SKILL_DIR", str(directory))
    pack = directory / "local.json"
    original = json.dumps(
        {
            "focus": {
                "hero_id": "liubei",
                "description": "Draw 1",
                "name": "Focus",
                "trigger": "active",
                "limit": 1,
                "steps": [{"draw": 1}],
            }
        }
    )
    pack.write_text(original)
    engine = match("liubei", "ganning")
    pack.write_text(original.replace("1", "2"))
    path = tmp_path / f"{engine.match_id}.json"
    save_identity_checkpoint(engine, path)
    with pytest.raises(ValueError, match="different game content"):
        load_identity_checkpoint(path)
    pack.write_text(original)
    restored = load_identity_checkpoint(path)
    assert restored.use_active_skill("focus", restored.current_player)
    assert restored.current_player.hand_count == 1


async def wait_for_ui(pilot, ready):
    async def check():
        while not ready():
            await pilot.pause(0.01)

    await asyncio.wait_for(check(), 5)


@pytest.mark.asyncio
async def test_human_eliminated_in_own_duel_leaves_play_loop(tmp_path, monkeypatch):
    from ui.textual_ui.app import SanguoshaApp
    from ui.textual_ui.modals.identity_reveal_modal import IdentityRevealModal
    from ui.textual_ui.modals.target_modal import TargetSelectModal
    from ui.textual_ui.screens.game_play import GamePlayScreen

    monkeypatch.setenv("SANGUOSHA_DATA_HOME", str(tmp_path))
    engine = match("ganning", "zhangfei", "liubei")
    human, lord, rebel = engine.players
    human.identity, lord.identity, rebel.identity = Identity.SPY, Identity.LORD, Identity.REBEL
    human.hp = 1
    give(engine, human, "决斗")
    give(engine, lord, "杀")
    # The two cards drawn before play must not answer the duel or save the spy.
    pile = engine.deck.draw_pile
    for card in [c for c in pile if c.name == "闪"][:2]:
        pile.remove(card)
        pile.append(card)
    ended = []
    engine.event_bus.subscribe(EventType.TURN_END, lambda event: ended.append(event.data["player"]))
    app = SanguoshaApp(no_animations=True)
    app._engine = engine
    screen = GamePlayScreen()
    async with app.run_test(size=(80, 24)) as pilot:
        await app.push_screen(screen)
        await wait_for_ui(pilot, lambda: isinstance(app.screen, IdentityRevealModal))
        await pilot.press("enter")
        await wait_for_ui(pilot, lambda: screen._play_request is not None)
        await pilot.press("1")
        await wait_for_ui(pilot, lambda: isinstance(app.screen, TargetSelectModal))
        await pilot.press("enter")
        await wait_for_ui(
            pilot, lambda: not human.is_alive and (ended or screen._play_request is not None)
        )
        assert screen._play_request is None
        assert ended and ended[0] is human
        await pilot.press("ctrl+q")


@pytest.mark.asyncio
@pytest.mark.parametrize("cancel", [False, True])
async def test_human_shensu_prompts_and_equipment_cancellation(cancel, tmp_path, monkeypatch):
    from ui.textual_ui.app import SanguoshaApp
    from ui.textual_ui.modals.response_modal import ConvertResponseModal
    from ui.textual_ui.modals.target_modal import TargetSelectModal
    from ui.textual_ui.screens.game_play import GamePlayScreen

    monkeypatch.setenv("SANGUOSHA_DATA_HOME", str(tmp_path))
    engine = match("xiahouyuan", "ganning")
    player, opponent = engine.players
    equipment = give(engine, player, "诸葛连弩")
    opponent.hp = 2
    app = SanguoshaApp(no_animations=True)
    app._engine = engine
    screen = GamePlayScreen(practice=True)
    async with app.run_test(size=(80, 24)) as pilot:
        await app.push_screen(screen)
        await wait_for_ui(pilot, lambda: isinstance(app.screen, TargetSelectModal))
        assert engine.phase == GamePhase.JUDGE
        await pilot.press("enter")
        await wait_for_ui(
            pilot,
            lambda: engine.phase == GamePhase.PLAY and isinstance(app.screen, TargetSelectModal),
        )
        assert opponent.hp == 1 and player.hand == [equipment]
        await pilot.press("enter")
        await wait_for_ui(pilot, lambda: isinstance(app.screen, ConvertResponseModal))
        await pilot.pause()
        assert app.screen.focused.id == "convert-0"
        if cancel:
            await pilot.press("escape")
            await wait_for_ui(pilot, lambda: screen._play_request is not None)
            assert player.hand == [equipment] and opponent.hp == 1
            assert player.skill_used["shensu"] == 1
            assert "shensu" not in engine.skill_system.get_usable_skills(player)
        else:
            await pilot.press("enter")
            await wait_for_ui(pilot, engine.is_game_over)
            assert equipment in engine.deck.discard_pile
            assert player.skill_used["shensu"] == 2 and not opponent.is_alive


def test_discard_turn_requires_current_seat_and_exact_excess():
    engine = match("ganning", "zhangfei")
    owner, other = engine.players
    owner.hp = 1
    first = give(engine, owner, "杀")
    second = give(engine, owner, "闪")
    foreign = give(engine, other, "杀")
    assert not engine.discard_for_turn(owner, [first])
    engine.phase = GamePhase.DISCARD
    assert not engine.discard_for_turn(other, [foreign])
    assert not engine.discard_for_turn(owner, [first, second])
    assert engine.discard_for_turn(owner, [first])
    assert owner.hand == [second] and other.hand == [foreign]


def test_first_aid_can_spend_red_equipment_only_outside_own_turn():
    engine = match("liubei", "huatuo")
    source, target = engine.players
    equipment = next(
        c for c in engine.deck.draw_pile if c.card_type == CardType.EQUIPMENT and c.is_red
    )
    engine.deck.draw_pile.remove(equipment)
    target.equip_card(equipment)
    engine.current_player_index = 1
    assert not engine.request_handler.rescue_cards(target, target)
    engine.current_player_index = 0
    target.hp = 1
    engine.deal_damage(source, target, 1)
    assert target.is_alive and target.hp == 1 and not target.get_all_cards()
    assert engine.deck.discard_pile.count(equipment) == 1


def test_jianxiong_takes_the_forced_strike_not_the_trick():
    engine = match("liubei", "ganning", "caocao")
    user, wielder, target = engine.players
    trick = give(engine, user, "借刀杀人")
    strike = give(engine, wielder, "杀")
    weapon = give(engine, wielder, "诸葛连弩")
    wielder.hand.remove(weapon)
    wielder.equip_card(weapon)
    assert engine.play_hand_card(user, trick, [wielder, target])
    assert target.hand == [strike] and trick in engine.deck.discard_pile
    assert strike not in engine.deck.discard_pile
