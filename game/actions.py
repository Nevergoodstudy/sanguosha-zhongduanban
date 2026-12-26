"""动作与请求系统
定义玩家操作的标准化接口，实现 UI/逻辑分离
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import TYPE_CHECKING, Any

from i18n import t as _t

from .card import CardName
from .constants import SkillId
from .enums import GamePhase

if TYPE_CHECKING:
    from .card import Card
    from .engine import GameEngine
    from .player import Player


class ActionType(Enum):
    """动作类型枚举"""

    PLAY_CARD = auto()  # 出牌
    USE_SKILL = auto()  # 使用技能
    DISCARD = auto()  # 弃牌
    EQUIP = auto()  # 装备
    RESPOND = auto()  # 响应（出闪、出杀等）
    END_PHASE = auto()  # 结束阶段
    CHOOSE_TARGET = auto()  # 选择目标
    CHOOSE_CARD = auto()  # 选择卡牌
    CHOOSE_OPTION = auto()  # 选择选项


class RequestType(Enum):
    """请求类型枚举"""

    PLAY_SHAN = auto()  # 请求出闪
    PLAY_SHA = auto()  # 请求出杀
    PLAY_TAO = auto()  # 请求出桃
    PLAY_WUXIE = auto()  # 请求出无懈可击
    CHOOSE_TARGET = auto()  # 选择目标
    CHOOSE_CARD = auto()  # 选择卡牌
    CHOOSE_CARDS = auto()  # 选择多张卡牌
    CHOOSE_OPTION = auto()  # 选择选项
    CHOOSE_SUIT = auto()  # 选择花色
    GUANXING = auto()  # 观星排列
    DISCARD = auto()  # 弃牌


@dataclass
class GameAction(ABC):
    """游戏动作基类
    所有玩家操作都应继承此类
    """

    action_type: ActionType
    player_id: int
    timestamp: float = field(default_factory=lambda: __import__("time").time())

    @abstractmethod
    def validate(self, engine: GameEngine) -> tuple[bool, str]:
        """验证动作是否合法

        Returns:
            (是否合法, 错误信息)
        """
        pass

    @abstractmethod
    def execute(self, engine: GameEngine) -> bool:
        """执行动作

        Returns:
            是否执行成功
        """
        pass


def _selected_cards(hand: list[Card], ids: list[int | str]) -> list[Card] | None:
    remaining = list(hand)
    selected = []
    for card_id in ids:
        for index, card in enumerate(remaining):
            if id(card) == card_id or card.id == card_id:
                selected.append(remaining.pop(index))
                break
        else:
            return None
    return selected


@dataclass
class PlayCardAction(GameAction):
    """出牌动作"""

    action_type: ActionType = field(default=ActionType.PLAY_CARD, init=False)
    card_id: int | str = 0
    target_ids: list[int] = field(default_factory=list)

    def validate(self, engine: GameEngine) -> tuple[bool, str]:
        player = engine.get_player_by_id(self.player_id)
        if not player:
            return False, _t("error.player_not_found")

        # 检查是否是当前回合
        if engine.current_player.id != self.player_id:
            return False, _t("error.not_your_turn")

        if engine.phase != GamePhase.PLAY:
            return False, _t("exc.invalid_phase")

        # 检查卡牌是否存在
        card = None
        for c in player.hand:
            if id(c) == self.card_id or c.id == self.card_id:
                card = c
                break

        if not card:
            return False, _t("error.card_not_found")

        return True, ""

    def execute(self, engine: GameEngine) -> bool:
        valid, _ = self.validate(engine)
        if not valid:
            return False

        player = engine.get_player_by_id(self.player_id)
        if player is None:
            return False
        card = next(c for c in player.hand if id(c) == self.card_id or c.id == self.card_id)
        self.card_id = card.id
        targets = []
        for target_id in self.target_ids:
            target = engine.get_player_by_id(target_id)
            if target is None:
                engine.log_event("error", _t("exc.invalid_target"))
                return False
            targets.append(target)

        return engine.use_card(player, card, targets)


@dataclass
class UseSkillAction(GameAction):
    """使用技能动作"""

    action_type: ActionType = field(default=ActionType.USE_SKILL, init=False)
    skill_id: str = ""
    target_ids: list[int] = field(default_factory=list)
    card_ids: list[int | str] = field(default_factory=list)

    def validate(self, engine: GameEngine) -> tuple[bool, str]:
        player = engine.get_player_by_id(self.player_id)
        if not player:
            return False, _t("error.player_not_found")

        if not engine.skill_system:
            return False, _t("error.skill_system_not_init")

        if not engine.skill_system.can_use_skill(self.skill_id, player):
            return False, _t("error.skill_cannot_use")

        return True, ""

    def execute(self, engine: GameEngine) -> bool:
        valid, msg = self.validate(engine)
        if not valid:
            return False

        player = engine.get_player_by_id(self.player_id)
        if player is None or engine.skill_system is None:
            return False
        targets = []
        for target_id in self.target_ids:
            target = engine.get_player_by_id(target_id)
            if target is None or not target.is_alive or target in targets:
                return False
            targets.append(target)
        available = player.get_all_cards() if self.skill_id == SkillId.SHENSU else player.hand
        cards = _selected_cards(available, self.card_ids)
        if cards is None:
            return False
        self.card_ids = [card.id for card in cards]

        return engine.skill_system.use_skill(
            self.skill_id,
            player,
            targets=targets if targets else None,
            cards=cards if cards else None,
        )


@dataclass
class DiscardAction(GameAction):
    """弃牌动作"""

    action_type: ActionType = field(default=ActionType.DISCARD, init=False)
    card_ids: list[int | str] = field(default_factory=list)

    def validate(self, engine: GameEngine) -> tuple[bool, str]:
        player = engine.get_player_by_id(self.player_id)
        if not player:
            return False, _t("error.player_not_found")

        if not self.card_ids:
            return False, _t("error.no_cards_selected")
        if engine.phase != GamePhase.DISCARD or player is not engine.current_player:
            return False, _t("exc.invalid_phase")
        if len(self.card_ids) != player.need_discard:
            return False, _t("exc.invalid_action")

        return True, ""

    def execute(self, engine: GameEngine) -> bool:
        player = engine.get_player_by_id(self.player_id)
        if player is None or not self.card_ids:
            return False

        selected = _selected_cards(player.hand, self.card_ids)
        if selected is None:
            return False
        self.card_ids = [card.id for card in selected]
        engine.discard_cards(player, selected)
        return True


@dataclass
class RespondAction(GameAction):
    """响应动作（出闪、出杀等）"""

    action_type: ActionType = field(default=ActionType.RESPOND, init=False)
    card_id: int | str | None = None
    skill_id: str | None = None
    response_kind: str = ""

    def validate(self, engine: GameEngine) -> tuple[bool, str]:
        player = engine.get_player_by_id(self.player_id)
        if player is None or not player.is_alive:
            return False, _t("error.player_not_found")
        return True, ""

    def execute(self, engine: GameEngine) -> bool:
        player = engine.get_player_by_id(self.player_id)
        if player is None or not player.is_alive or self.card_id is None:
            return False
        available = player.get_all_cards() if self.skill_id == SkillId.JIJIU else player.hand
        selected = _selected_cards(available, [self.card_id])
        if not selected:
            return False
        card = selected[0]
        if self.skill_id and not player.has_skill(self.skill_id):
            return False
        match self.skill_id, self.response_kind:
            case None, "jiu":
                legal = player.is_dying and card.name == CardName.JIU
            case SkillId.JIJIU, "tao":
                legal = player is not engine.current_player and card.is_red
            case None, kind:
                names = {
                    "shan": CardName.SHAN,
                    "tao": CardName.TAO,
                    "wuxie": CardName.WUXIE,
                }
                legal = card.is_sha if kind == "sha" else card.name == names.get(kind)
            case SkillId.WUSHENG, "sha":
                legal = card.is_red
            case SkillId.LONGDAN, "shan":
                legal = card.is_sha
            case SkillId.LONGDAN, "sha":
                legal = card.name == CardName.SHAN
            case _:
                return False
        if not legal:
            return False
        self.card_id = card.id
        if not player.remove_card(card):
            engine.equipment_sys.remove(player, card)
        engine.deck.discard([card])
        if engine.skill_system:
            engine.skill_system.on_card_response(player)
        return True


@dataclass
class EndPhaseAction(GameAction):
    """结束阶段动作"""

    action_type: ActionType = field(default=ActionType.END_PHASE, init=False)

    def validate(self, engine: GameEngine) -> tuple[bool, str]:
        if engine.current_player.id != self.player_id:
            return False, _t("error.not_your_turn")
        return True, ""

    def execute(self, engine: GameEngine) -> bool:
        return True  # 由游戏流程控制


@dataclass
class GameRequest:
    """游戏请求
    引擎向玩家请求输入时使用
    """

    request_type: RequestType
    player_id: int
    message: str = ""
    options: dict[str, Any] = field(default_factory=dict)
    timeout: float = 30.0
    required: bool = True  # 是否必须响应

    # 约束条件
    min_cards: int = 0
    max_cards: int = 1
    card_filter: str | None = None  # 卡牌过滤条件
    target_filter: str | None = None  # 目标过滤条件


@dataclass
class GameResponse:
    """游戏响应
    玩家对请求的响应
    """

    request_type: RequestType
    player_id: int
    accepted: bool = False  # 是否接受/响应
    card_ids: list[int] = field(default_factory=list)
    target_ids: list[int] = field(default_factory=list)
    option: str | int | bool | list[int] | None = None


class ActionValidator:
    """动作验证器
    集中处理所有动作的合法性校验
    """

    @staticmethod
    def validate_play_card(
        player: Player, card: Card, targets: list[Player], engine: GameEngine
    ) -> tuple[bool, str]:
        """验证出牌动作"""
        from .card import CardName
        from .constants import SkillId

        # 检查卡牌是否在手牌中
        if card not in player.hand:
            return False, _t("error.card_not_in_hand")

        # 杀的验证
        if card.is_sha:
            if not player.can_use_sha():
                if not player.has_skill(SkillId.PAOXIAO):
                    return False, _t("error.sha_used")

            if not targets:
                return False, _t("error.sha_no_target")

            for target in targets:
                if not engine.is_in_attack_range(player, target, card):
                    return False, _t("error.target_out_of_range", target=target.name)

                # 空城检测
                if target.has_skill(SkillId.KONGCHENG) and target.hand_count == 0:
                    return False, _t("error.target_kongcheng", target=target.name)

        # 桃的验证
        if card.name == CardName.TAO:
            if player.hp >= player.max_hp:
                return False, _t("error.hp_full")

        # 闪不能主动使用
        if card.name == CardName.SHAN:
            return False, _t("error.shan_passive")

        # 顺手牵羊距离检测
        if card.name == CardName.SHUNSHOU:
            if not targets:
                return False, _t("error.shunshou_need_target")
            for target in targets:
                if not engine.in_trick_range(player, target):
                    return False, _t("error.shunshou_too_far", target=target.name)

        return True, ""

    @staticmethod
    def validate_use_skill(player: Player, skill_id: str, engine: GameEngine) -> tuple[bool, str]:
        """验证技能使用"""
        if not engine.skill_system:
            return False, _t("error.skill_system_not_init")

        if not engine.skill_system.can_use_skill(skill_id, player):
            return False, _t("error.skill_cannot_use")

        return True, ""


class ActionExecutor:
    """动作执行器
    负责执行经过验证的动作
    """

    def __init__(self, engine: GameEngine):
        self.engine = engine

    def execute(self, action: GameAction) -> bool:
        """执行动作"""
        if self.engine.is_game_over():
            return False
        valid, msg = action.validate(self.engine)
        if not valid:
            # 发送错误事件
            if self.engine.event_bus:
                self.engine.event_bus.emit(
                    __import__("game.events", fromlist=["EventType"]).EventType.LOG_MESSAGE,
                    message=_t("error.invalid_action", msg=msg),
                )
            return False

        return action.execute(self.engine)
