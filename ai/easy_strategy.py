"""简单 AI 策略 — 随机出牌

实现 AIStrategy 协议，用于 EASY 难度。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from game.card import CardName, CardSubtype, CardType
from game.config import get_config

from .strategy import is_enemy

if TYPE_CHECKING:
    from game.card import Card
    from game.engine import GameEngine
    from game.player import Player


class EasyStrategy:
    """简单模式策略：随机出牌"""

    reached_action_limit = False

    def play_phase(self, player: Player, engine: GameEngine) -> None:
        """简单模式：随机出牌"""
        cfg = get_config()
        max_actions = cfg.ai_max_actions
        actions = 0
        self.reached_action_limit = False

        while actions < max_actions:
            actions += 1

            if engine.is_game_over() or not player.is_alive or not player.hand:
                return

            # 随机选择一张牌
            card = engine.rng.choice(player.hand)

            # 尝试使用
            if self._try_use_card(player, card, engine):
                continue

            # 50%概率结束回合
            if engine.rng.random() < 0.5:
                return
        self.reached_action_limit = True

    def choose_discard(self, player: Player, count: int, engine: GameEngine) -> list[Card]:
        """简单模式：随机弃牌"""
        if not player.hand:
            return []
        return engine.rng.sample(player.hand, min(count, len(player.hand)))

    def should_use_qinglong(self, player: Player, target: Player, engine: GameEngine) -> bool:
        """简单模式：有杀且是敌人就继续"""
        sha_count = len(player.get_cards_by_name(CardName.SHA))
        if sha_count > 1:
            return is_enemy(player, target, engine=engine)
        return False

    # ==================== 内部方法 ====================

    def _try_use_card(self, player: Player, card: Card, engine: GameEngine) -> bool:
        """简单模式：尝试使用卡牌"""
        # 装备牌直接使用
        if card.card_type == CardType.EQUIPMENT:
            return engine.play_hand_card(player, card)

        # 自用锦囊
        if card.name in [CardName.WUZHONG, CardName.TAOYUAN]:
            return engine.play_hand_card(player, card)

        # 桃（需要时使用）
        if card.name == CardName.TAO:
            if player.hp < player.max_hp:
                return engine.play_hand_card(player, card)
            return False

        # 需要目标的牌
        if card.is_sha:
            if player.can_use_sha():
                targets = engine.get_targets_in_range(player, card)
                if targets:
                    target = engine.rng.choice(targets)
                    return engine.play_hand_card(player, card, [target])

        elif card.name in [CardName.JUEDOU, CardName.GUOHE]:
            others = engine.get_other_players(player)
            valid_targets = [t for t in others if t.has_any_card() or card.name != CardName.GUOHE]
            if valid_targets:
                target = engine.rng.choice(valid_targets)
                return engine.play_hand_card(player, card, [target])

        elif card.name == CardName.SHUNSHOU:
            others = engine.get_other_players(player)
            valid_targets = [
                t for t in others if engine.in_trick_range(player, t) and t.has_any_card()
            ]
            if valid_targets:
                target = engine.rng.choice(valid_targets)
                return engine.play_hand_card(player, card, [target])

        elif card.name in [CardName.NANMAN, CardName.WANJIAN]:
            return engine.play_hand_card(player, card)

        elif card.name == CardName.LEBUSISHU:
            others = engine.get_other_players(player)
            valid = [
                t for t in others if not any(c.name == CardName.LEBUSISHU for c in t.judge_area)
            ]
            if valid:
                return engine.play_hand_card(player, card, [engine.rng.choice(valid)])

        elif card.name == CardName.BINGLIANG:
            others = engine.get_other_players(player)
            valid = [
                t
                for t in others
                if engine.in_trick_range(player, t)
                and not any(c.name == CardName.BINGLIANG for c in t.judge_area)
            ]
            if valid:
                return engine.play_hand_card(player, card, [engine.rng.choice(valid)])

        elif card.name == CardName.HUOGONG:
            others = engine.get_other_players(player)
            valid = [t for t in others if t.hand_count > 0]
            if valid:
                return engine.play_hand_card(player, card, [engine.rng.choice(valid)])

        elif card.name == CardName.JIEDAO:
            others = engine.get_other_players(player)
            with_weapon = [t for t in others if t.equipment.weapon and t.is_alive]
            for wielder in with_weapon:
                sha_targets = [
                    t
                    for t in engine.players
                    if t.is_alive
                    and t != wielder
                    and t != player
                    and engine.is_in_attack_range(wielder, t)
                ]
                if sha_targets:
                    return engine.play_hand_card(player, card, [wielder, engine.rng.choice(sha_targets)])

        elif card.name == CardName.TIESUO:
            others = [p for p in engine.get_other_players(player) if p.is_alive]
            if others and engine.rng.random() < 0.5:
                targets = engine.rng.sample(others, min(2, len(others)))
                return engine.play_hand_card(player, card, targets)
            else:
                return engine.play_hand_card(player, card)  # 重铸

        elif card.name == CardName.SHANDIAN:
            has_shandian = any(c.name == CardName.SHANDIAN for c in player.judge_area)
            if not has_shandian:
                return engine.play_hand_card(player, card)

        elif card.subtype == CardSubtype.ALCOHOL:
            if not player.alcohol_used and player.can_use_sha():
                sha = player.get_cards_by_name(CardName.SHA)
                if sha:
                    return engine.play_hand_card(player, card)

        return False
