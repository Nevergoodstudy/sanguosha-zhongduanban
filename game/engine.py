"""游戏引擎模块 — Facade / 组合协调器

GameEngine 作为统一入口，组合并协调以下子系统：
  - TurnManager      : 回合阶段流转 (准备/判定/摸牌/出牌/弃牌/结束)
  - CombatSystem      : 杀/闪/决斗/无懈可击
  - EquipmentSystem   : 装备穿戴/移除/护甲效果
  - JudgeSystem        : 延时锦囊判定
  - CardResolver       : 卡牌效果解析 (锦囊/基本牌)
  - CardEffectRegistry : 卡牌效果注册表
  - RequestHandler     : 统一 AI/UI 输入路由
  - SkillSystem        : 技能触发 (外部注入)
  - EventBus           : 事件发布订阅

Engine 本身保留的职责：
  - 游戏状态管理 (玩家、轮次、胜负)
  - 伤害/濒死/死亡系统 (跨子系统协调)
  - 卡牌使用路由 (use_card)
  - AI 决策协调
"""

from __future__ import annotations

import logging
import random
from dataclasses import dataclass, field
from pathlib import Path
from time import monotonic
from typing import TYPE_CHECKING, Any
from uuid import uuid4

logger = logging.getLogger(__name__)

from .card import Card, CardName, CardSubtype, CardSuit, CardType, Deck
from .constants import SIEGE_OPENING_HAND_SIZE, SIEGE_ROUND_LIMIT, IdentityConfig, SkillId
from .events import EventBus, EventType, GameEvent
from .hero import HeroRepository, Kingdom
from .player import Identity, Player

if TYPE_CHECKING:
    from ai.bot import AIBot
    from ui.protocol import GameUI

    from .actions import ActionExecutor, GameAction
    from .match_history import MatchEvent
    from .skill import SkillSystem


# M1-T04: 日志分类 → 语义化事件类型映射
_LOG_CATEGORY_MAP: dict[str, EventType] = {
    "game_setup": EventType.GAME_START,
    "game_start": EventType.GAME_START,
    "game_over": EventType.GAME_END,
    "hero_chosen": EventType.STATE_CHANGED,
    "phase": EventType.STATE_CHANGED,
    "draw_cards": EventType.CARD_DRAWN,
    "play": EventType.CARD_USED,
    "use_card": EventType.CARD_USED,
    "discard": EventType.CARD_DISCARDED,
    "judge": EventType.JUDGE_START,
    "effect": EventType.CARD_EFFECT,
    "dying": EventType.DYING,
    "save": EventType.HP_RECOVERED,
    "heal": EventType.HP_RECOVERED,
    "skill": EventType.SKILL_TRIGGERED,
    "equipment": EventType.EQUIPMENT_EQUIPPED,
    "equip": EventType.EQUIPMENT_EQUIPPED,
    "reward": EventType.STATE_CHANGED,
    "penalty": EventType.STATE_CHANGED,
}


# 枚举已提取到 enums.py，此处 re-export 保持向后兼容
# P2-4: 距离缓存
from .distance_cache import DistanceCache
from .enums import GamePhase, GameState  # noqa: F401  — 公共 API re-export

# P0-4: 玩家管理器 (引擎分解 Step 1)
from .player_manager import PlayerManager

# M1-T01: 导入 TurnManager（GamePhase 已在上方定义，不会循环导入）
from .turn_manager import TurnManager


@dataclass(slots=True)
class GameLogEntry:
    """游戏日志条目类
    用于记录游戏日志（避免与 events.py 中的 GameEvent 冲突）
    """

    event_type: str
    message: str
    source: Player | None = None
    target: Player | None = None
    card: Card | None = None
    extra_data: dict[str, Any] = field(default_factory=dict)

    def __str__(self) -> str:
        return self.message


class GameEngine:
    """游戏引擎 — Facade / 组合协调器

    作为所有子系统的统一入口，通过委托模式将具体逻辑分发到各子系统。
    外部调用方（game_controller / game_play / tests）只需通过
    GameEngine 的公共 API 与游戏交互。
    """

    def __init__(self, data_dir: str = "data"):
        """初始化游戏引擎

        Args:
            data_dir: 数据文件目录路径
        """
        # 获取正确的数据目录路径
        base_path = Path(__file__).parent.parent / data_dir

        # 事件总线（核心解耦组件）
        self.event_bus: EventBus = EventBus()
        self.event_bus.subscribe(EventType.LOG_MESSAGE, self._record_public_event)

        # 核心组件
        self.rng = random.Random()
        self.deck: Deck = Deck(str(base_path / "cards.json"), rng=self.rng)
        self.hero_repo: HeroRepository = HeroRepository(str(base_path / "heroes.json"))

        # P0-4: 玩家管理 — 委托给 PlayerManager
        self._player_mgr: PlayerManager = PlayerManager()
        # 向后兼容: 直接属性访问委托到 PlayerManager
        self.players = self._player_mgr.players  # type: ignore[assignment]
        self.human_player: Player | None = None

        # 游戏状态
        self.state: GameState = GameState.NOT_STARTED
        self.phase: GamePhase = GamePhase.PREPARE
        self.round_count: int = 0
        self.siege_challenge = False
        self.match_id = uuid4().hex
        self.winner_identity: Identity | None = None
        self._match_started_at: float | None = None
        self._match_elapsed_seconds = 0.0
        self.match_metrics_complete = True

        # 事件日志（保留兼容）
        self.event_log: list[GameLogEntry] = []
        self.action_log: list[dict] = []
        self._action_executor: ActionExecutor | None = None
        self._playable_mask: list[bool] = []
        self.match_events: list[MatchEvent] = []
        self.max_log_size: int = 100

        # UI和AI回调
        self.ui: GameUI | None = None
        self.ai_bots: dict[int, AIBot] = {}

        # 技能系统引用
        self.skill_system: SkillSystem | None = None

        # P2-4: 距离缓存 (事件驱动失效)
        self._distance_cache = DistanceCache()
        self._distance_cache.register_events(self.event_bus)

        # 回合管理器（M1-T01: 回合逻辑委托）
        self.turn_manager: TurnManager = TurnManager(self)

        # M1-T02: 卡牌效果注册表（新架构）
        from .effects.registry import create_default_registry

        self.effect_registry = create_default_registry()

        # M1-T03: 请求处理器（统一 AI/UI 输入路由）
        from .request_handler import DefaultRequestHandler

        self.request_handler = DefaultRequestHandler(self)

        # Phase 2.2: 战斗子系统（杀/闪/决斗/无懈可击）
        from .combat import CombatSystem

        self.combat = CombatSystem(self)

        # Phase 2.3: 装备子系统（装备穿戴/移除/护甲效果）
        from .equipment_system import EquipmentSystem

        self.equipment_sys = EquipmentSystem(self)

        # Phase 2.4: 判定子系统（延时锯囊判定）
        from .judge_system import JudgeSystem

        self.judge_sys = JudgeSystem(self)

        # Phase 2.5: 卡牌效果解析器（锯囊/基本牌效果）
        from .card_resolver import CardResolver

        self.card_resolver = CardResolver(self)

    def set_ui(self, ui: GameUI) -> None:
        """设置UI组件并通过EventBus订阅日志消息"""
        self.ui = ui
        # M1-T04: UI 通过 EventBus 订阅，不再由引擎直接 push
        self.event_bus.subscribe(EventType.LOG_MESSAGE, self._on_log_for_ui)

    def _on_log_for_ui(self, event: GameEvent) -> None:
        """EventBus handler: 转发日志消息到 UI"""
        if self.ui:
            msg = event.data.get("message", "")
            if msg:
                self.ui.show_log(msg)

    def _record_public_event(self, event: GameEvent) -> None:
        if self.round_count and (message := event.data.get("message")):
            kind = event.data.get("log_type", "log")
            entry: MatchEvent = {
                "turn": self.round_count,
                "phase": self.phase.value,
                "kind": kind,
                "message": message,
            }
            if kind in ("damage", "death"):
                if (source := event.data.get("source")) is not None:
                    entry["source_id"] = source.id
                if (target := event.data.get("target")) is not None:
                    entry["target_id"] = target.id
                if kind == "damage" and "damage" in event.data:
                    entry["damage"] = event.data["damage"]
            self.match_events.append(entry)

    @property
    def match_duration_seconds(self) -> float:
        """Return elapsed play time across checkpoint sessions."""
        if self._match_started_at is None:
            return self._match_elapsed_seconds
        return self._match_elapsed_seconds + (monotonic() - self._match_started_at)

    def start_match_timing(self, elapsed_seconds: float = 0.0, *, metrics_complete: bool = True) -> None:
        """Start or resume the match timer."""
        self._match_elapsed_seconds = elapsed_seconds
        self._match_started_at = monotonic()
        self.match_metrics_complete = metrics_complete

    def _finish_match_timing(self) -> None:
        self._match_elapsed_seconds = self.match_duration_seconds
        self._match_started_at = None

    def set_skill_system(self, skill_system: SkillSystem) -> None:
        """设置技能系统并注册被动技能事件处理器"""
        self.skill_system = skill_system
        # M1-T04: 被动技能通过 EventBus 监听事件自动触发
        skill_system.register_event_handlers(self.event_bus)

    def execute_action(self, action: "GameAction") -> bool:
        """统一动作执行入口（M2-T01）

        所有玩家行为（出牌/技能/弃牌）都应通过此方法执行，
        以确保统一的校验和日志记录。

        Args:
            action: 要执行的动作

        Returns:
            动作是否执行成功
        """
        from .actions import ActionExecutor

        if self.is_game_over():
            return False

        # 惰性创建执行器
        if self._action_executor is None:
            self._action_executor = ActionExecutor(self)

        log_index = len(self.action_log)
        turn = self.round_count
        phase = self.phase.value
        result = self._action_executor.execute(action)

        if result:
            # Place the initiating action before any responses it caused.
            self.action_log.insert(
                log_index,
                {
                    "action_type": action.action_type.name,
                    "player_id": action.player_id,
                    "sequence": log_index + 1,
                    "turn": turn,
                    "phase": phase,
                    "timestamp": action.timestamp,
                    "data": self._serialize_action(action),
                }
            )
            for index in range(log_index + 1, len(self.action_log)):
                self.action_log[index]["sequence"] = index + 1

        return result

    def play_hand_card(
        self, player: Player, card: Card, targets: list[Player] | tuple[Player, ...] = ()
    ) -> bool:
        """提交当前出牌阶段的手牌操作。"""
        from .actions import PlayCardAction

        return self.execute_action(
            PlayCardAction(
                player.id, card_id=id(card), target_ids=[target.id for target in targets]
            )
        )

    def discard_for_turn(self, player: Player, cards: list[Card]) -> bool:
        """提交当前弃牌阶段的选择。"""
        from .actions import DiscardAction

        return self.execute_action(DiscardAction(player.id, card_ids=[id(card) for card in cards]))

    def use_active_skill(
        self,
        skill_id: str,
        player: Player,
        targets: list[Player] | None = None,
        cards: list[Card] | None = None,
    ) -> bool:
        from .actions import UseSkillAction

        return self.execute_action(
            UseSkillAction(
                player.id,
                skill_id=skill_id,
                target_ids=[p.id for p in targets or []],
                card_ids=[id(card) for card in cards or []],
            )
        )

    def respond_with_card(
        self, player: Player, card: Card, response_kind: str, skill_id: str | None = None
    ) -> bool:
        from .actions import RespondAction

        return self.execute_action(
            RespondAction(
                player.id,
                card_id=id(card),
                skill_id=skill_id,
                response_kind=response_kind,
            )
        )

    def _serialize_action(
        self, action: GameAction
    ) -> dict[str, int | str | list[int] | list[int | str] | None]:
        """序列化动作数据（用于回放）"""
        from .actions import DiscardAction, PlayCardAction, RespondAction, UseSkillAction

        data: dict[str, int | str | list[int] | list[int | str] | None] = {
            "type": action.action_type.name
        }

        if isinstance(action, PlayCardAction):
            data["card_id"] = action.card_id
            data["target_ids"] = action.target_ids
        elif isinstance(action, UseSkillAction):
            data["skill_id"] = action.skill_id
            data["target_ids"] = action.target_ids
            data["card_ids"] = action.card_ids
        elif isinstance(action, RespondAction):
            data["card_id"] = action.card_id
            data["response_kind"] = action.response_kind
            data["skill_id"] = action.skill_id
        elif isinstance(action, DiscardAction):
            data["card_ids"] = action.card_ids

        return data

    def log_event(
        self,
        event_type: str,
        message: str,
        source: Player | None = None,
        target: Player | None = None,
        card: Card | None = None,
        **extra_data: object,
    ) -> None:
        """记录游戏事件并通过事件总线发布

        Args:
            event_type: 事件类型（字符串，兼容旧代码）
            message: 事件消息
            source: 事件来源玩家
            target: 事件目标玩家
            card: 相关卡牌
            **extra_data: 额外数据
        """
        # 同步写入 Python 日志（便于排查运行问题）
        try:
            level = logging.INFO
            et = (event_type or "").lower()
            if et in {"error", "exception"}:
                level = logging.ERROR
            elif et in {"warn", "warning"}:
                level = logging.WARNING

            src_name = source.name if source else None
            tgt_name = target.name if target else None
            card_name = card.display_name if card else None
            logger.log(
                level,
                "[%s] %s | src=%s tgt=%s card=%s",
                event_type,
                message,
                src_name,
                tgt_name,
                card_name,
            )
        except Exception:
            # 日志系统不应影响游戏流程
            pass

        # M1-T04: 发布语义化事件（替代统一的 LOG_MESSAGE）
        semantic_type = _LOG_CATEGORY_MAP.get(event_type, EventType.LOG_MESSAGE)
        self.event_bus.emit(
            semantic_type,
            message=message,
            log_type=event_type,
            source=source,
            target=target,
            card=card,
            **extra_data,
        )

        # 同时发布 LOG_MESSAGE 供 UI 订阅者消费
        if semantic_type != EventType.LOG_MESSAGE:
            self.event_bus.emit(
                EventType.LOG_MESSAGE,
                message=message,
                log_type=event_type,
                source=source,
                target=target,
                **extra_data,
            )

    def setup_game(
        self,
        player_count: int,
        human_player_index: int = 0,
        role_preference: str = "lord",
        *,
        seed: int | None = None,
    ) -> None:
        """设置游戏

        Args:
            player_count: 玩家数量（2-8）
            human_player_index: 人类玩家索引
            role_preference: 身份偏好 ("lord" = 人类固定主公, "random" = 随机分配)
        """
        if player_count < 2 or player_count > 8:
            from i18n import t as _t

            raise ValueError(_t("error.player_count"))

        self.match_id = uuid4().hex
        self.game_seed = seed if seed is not None else self.rng.getrandbits(32)
        self.rng.seed(self.game_seed)
        self.action_log.clear()
        self.match_events.clear()
        self.round_count = 0
        self._role_preference = role_preference
        self.siege_challenge = False

        # 创建玩家
        self.players.clear()
        self.human_player = None
        for i in range(player_count):
            is_human = i == human_player_index and human_player_index >= 0
            from i18n import t as _t

            player = Player(
                id=i,
                name=_t("game.player_name", index=i + 1) if is_human else f"AI_{i + 1}",
                is_ai=not is_human,
                seat=i,
            )
            self.players.append(player)
            if is_human:
                self.human_player = player

        # 分配身份
        self._assign_identities()

        # 重置牌堆
        self.deck.reset()

        self.state = GameState.CHOOSING_HEROES
        from i18n import t as _t

        self.log_event("game_setup", _t("game.setup_complete", count=player_count))

    def setup_siege_challenge(self, *, seed: int | None = None) -> None:
        """Prepare one player and two allied opponents with public identities."""
        self.setup_game(3, seed=seed)
        self.siege_challenge = True
        for opponent in self.players[1:]:
            opponent.identity = Identity.REBEL

    def _assign_identities(self) -> None:
        """分配身份（支持2-8人）- 使用 IdentityConfig (SSOT)"""
        player_count = len(self.players)

        # 使用 constants.py 中的 IdentityConfig 作为单一事实来源
        config = IdentityConfig.get_config(player_count)
        identities = (
            [Identity.LORD] * config.get("lord", 1)
            + [Identity.LOYALIST] * config.get("loyalist", 0)
            + [Identity.REBEL] * config.get("rebel", 1)
            + [Identity.SPY] * config.get("spy", 0)
        )

        role_pref = getattr(self, "_role_preference", "lord")

        if role_pref == "random":
            # 完全随机分配：所有身份洗牌后按座位分配
            self.rng.shuffle(identities)
            for i, player in enumerate(self.players):
                player.identity = identities[i]
        else:
            # 兼容原行为：第一个玩家固定为主公
            self.players[0].identity = identities[0]
            remaining_identities = identities[1:]
            self.rng.shuffle(remaining_identities)
            for i, player in enumerate(self.players[1:], 1):
                if i - 1 < len(remaining_identities):
                    player.identity = remaining_identities[i - 1]

    @property
    def lord_player(self) -> Player | None:
        """获取主公玩家"""
        for p in self.players:
            if p.identity == Identity.LORD:
                return p
        return None

    @property
    def lord_player_index(self) -> int:
        """获取主公玩家的座位索引"""
        for i, p in enumerate(self.players):
            if p.identity == Identity.LORD:
                return i
        return 0

    def choose_heroes(self, choices: dict[int, str]) -> None:
        """为所有玩家选择武将

        Args:
            choices: 玩家ID到武将ID的映射
        """
        for player_id, hero_id in choices.items():
            player = self.get_player_by_id(player_id)
            hero = self.hero_repo.get_hero(hero_id)
            if player and hero:
                # 复制武将对象，避免共享状态
                import copy

                player_hero = copy.deepcopy(hero)
                player.set_hero(player_hero)
                from i18n import t as _t

                self.log_event(
                    "hero_chosen", _t("game.hero_chosen", player=player.name, hero=hero.display_name)
                )

    def auto_choose_heroes_for_ai(self) -> dict[int, str]:
        """为AI玩家自动选择武将

        Returns:
            AI玩家的武将选择
        """
        available_heroes = self.hero_repo.get_all_heroes()
        self.rng.shuffle(available_heroes)

        choices = {}
        used_heroes = set()

        for player in self.players:
            if player.is_ai and player.hero is None:
                for hero in available_heroes:
                    if hero.id not in used_heroes:
                        choices[player.id] = hero.id
                        used_heroes.add(hero.id)
                        break

        return choices

    def start_game(self) -> None:
        """开始游戏"""
        from i18n import t as _t

        if self.state != GameState.CHOOSING_HEROES:
            raise RuntimeError(_t("error.game_state_start"))

        # 确保所有玩家都有武将
        for player in self.players:
            if player.hero is None:
                raise RuntimeError(_t("error.no_hero", player=player.name))

        for player in self.players:
            hand_size = 4
            if self.siege_challenge and player is self.human_player:
                hand_size = SIEGE_OPENING_HAND_SIZE
            cards = self.deck.draw(hand_size)
            player.draw_cards(cards)
            self.log_event(
                "draw_cards", _t("game.draw_cards", player=player.name, count=len(cards))
            )

        self.state = GameState.IN_PROGRESS
        # 从主公开始行动（主公不一定是 player[0]）
        self.current_player_index = self.lord_player_index
        self.round_count = 1
        self.start_match_timing()

        self.log_event("game_start", _t("game.start"))

    @property
    def current_player(self) -> Player:
        """获取当前回合玩家"""
        return self.players[self.current_player_index]

    def get_player_by_id(self, player_id: int) -> Player | None:
        """根据ID获取玩家"""
        for player in self.players:
            if player.id == player_id:
                return player
        return None

    def get_alive_players(self) -> list[Player]:
        """获取所有存活玩家"""
        return [p for p in self.players if p.is_alive]

    def get_other_players(self, player: Player) -> list[Player]:
        """获取除指定玩家外的其他存活玩家"""
        return [p for p in self.players if p.is_alive and p != player]

    def get_all_other_players(self, player: Player) -> list[Player]:
        """获取除指定玩家外的所有其他玩家（含已死亡），用于 UI 显示"""
        return [p for p in self.players if p != player]

    def get_next_player(self, player: Player | None = None) -> Player:
        """获取下一个存活玩家"""
        if player is None:
            player = self.current_player

        start_index = self.players.index(player)
        for i in range(1, len(self.players) + 1):
            next_index = (start_index + i) % len(self.players)
            if self.players[next_index].is_alive:
                return self.players[next_index]

        return player  # 如果只剩一个玩家

    def calculate_distance(self, from_player: Player, to_player: Player) -> int:
        """计算两个玩家之间的距离 (P2-4: 带缓存)

        Args:
            from_player: 起始玩家
            to_player: 目标玩家

        Returns:
            距离值
        """
        if from_player == to_player:
            return 0

        # P2-4: 查询缓存
        cached = self._distance_cache.get(from_player.id, to_player.id)
        if cached is not None:
            return cached

        dist = self._calculate_distance_raw(from_player, to_player)

        # 写入缓存
        self._distance_cache.set(from_player.id, to_player.id, dist)
        return dist

    def _calculate_distance_raw(self, from_player: Player, to_player: Player) -> int:
        """计算原始距离 (无缓存)"""
        alive_players = self.get_alive_players()
        if len(alive_players) <= 1:
            return 0

        # 找到两个玩家在存活玩家中的位置
        try:
            from_index = alive_players.index(from_player)
            to_index = alive_players.index(to_player)
        except ValueError:
            return 999  # 其中一个玩家已死亡

        n = len(alive_players)

        # 计算顺时针和逆时针距离
        clockwise = (to_index - from_index) % n
        counter_clockwise = (from_index - to_index) % n

        # 基础距离取较小值
        base_distance = min(clockwise, counter_clockwise)

        # 应用距离修正
        # -1马：from_player 到其他角色距离-1
        distance_modifier = from_player.equipment.distance_to_others
        if from_player.has_skill(SkillId.MASHU):
            distance_modifier -= 1
        # +1马：to_player 被其他角色计算距离时+1
        distance_modifier += to_player.equipment.distance_from_others

        return max(1, base_distance + distance_modifier)

    def is_in_attack_range(self, attacker: Player, target: Player, card: Card | None = None) -> bool:
        """检查目标是否在攻击范围内

        Args:
            attacker: 攻击者
            target: 目标
            card: 使用的杀，未提供时只计算装备和距离

        Returns:
            是否在攻击范围内
        """
        if target is attacker or not target.is_alive:
            return False
        if card and card.is_sha and card.suit == CardSuit.DIAMOND and attacker.has_skill(SkillId.WUSHENG):
            return True
        return self.calculate_distance(attacker, target) <= attacker.equipment.attack_range

    def get_targets_in_range(self, player: Player, card: Card | None = None) -> list[Player]:
        """List reachable targets, excluding Empty City for a specific Strike."""
        return [
            target for target in self.get_other_players(player)
            if self.is_in_attack_range(player, target, card)
            and not (card and target.has_skill(SkillId.KONGCHENG) and not target.hand)
        ]

    def in_trick_range(self, player: Player, target: Player) -> bool:
        """Apply the range limit for Snatch and Supply Shortage unless Qicai applies."""
        return target is not player and target.is_alive and (
            player.has_skill(SkillId.QICAI) or self.calculate_distance(player, target) <= 1
        )

    # ==================== 回合流程 ====================

    def run_turn(self) -> None:
        """执行当前玩家的回合（委托给 TurnManager）"""
        if self.is_game_over():
            return
        player = self.current_player

        if not player.is_alive:
            self.next_turn()
            return

        self.turn_manager.run_turn(player)

    def phase_prepare(self, player: Player) -> None:
        """准备阶段 — 委托给 TurnManager (Phase 2.6)"""
        self.phase = GamePhase.PREPARE
        self.turn_manager._execute_prepare_phase(player)

    def phase_judge(self, player: Player) -> None:
        """判定阶段 — 委托给 TurnManager (Phase 2.6)"""
        self.phase = GamePhase.JUDGE
        self.turn_manager._execute_judge_phase(player)

    def phase_draw(self, player: Player) -> None:
        """摸牌阶段 — 委托给 TurnManager (Phase 2.6)"""
        self.phase = GamePhase.DRAW
        self.turn_manager._execute_draw_phase(player)

    def phase_play(self, player: Player) -> None:
        """出牌阶段 — 委托给 TurnManager (Phase 2.6)"""
        self.phase = GamePhase.PLAY
        self.turn_manager._execute_play_phase(player)

    def phase_discard(self, player: Player) -> None:
        """弃牌阶段 — 委托给 TurnManager (Phase 2.6)"""
        self.phase = GamePhase.DISCARD
        self.turn_manager._execute_discard_phase(player)

    def phase_end(self, player: Player) -> None:
        """结束阶段 — 委托给 TurnManager (Phase 2.6)"""
        self.phase = GamePhase.END
        self.turn_manager._execute_end_phase(player)

    def next_turn(self) -> None:
        """进入下一个玩家的回合"""
        if self.is_game_over():
            return
        # 找到下一个存活的玩家
        for i in range(1, len(self.players) + 1):
            next_index = (self.current_player_index + i) % len(self.players)
            if self.players[next_index].is_alive:
                self.current_player_index = next_index
                break

        # 如果回到主公，回合数+1
        if self.current_player_index == self.lord_player_index:
            if self.siege_challenge and self.round_count >= SIEGE_ROUND_LIMIT:
                from i18n import t as _t

                self.winner_identity = Identity.REBEL
                self.state = GameState.FINISHED
                self._finish_match_timing()
                self.log_event("game_over", _t("game.siege.round_limit", limit=SIEGE_ROUND_LIMIT))
                return
            self.round_count += 1

    # ==================== 卡牌使用 ====================

    def use_card(self, player: Player, card: Card, targets: list[Player] | None = None) -> bool:
        """提交手牌，成功通过规则校验后由结算模块消耗牌。

        Args:
            player: 使用者
            card: 卡牌
            targets: 目标列表

        Returns:
            是否成功使用
        """
        from i18n import t as _t

        if self.is_game_over() or not player.is_alive:
            return False
        if card not in player.hand:
            self.log_event("error", _t("error.card_not_in_hand"))
            return False

        targets = targets if targets is not None else []
        if len({target.id for target in targets}) != len(targets) or any(
            self.get_player_by_id(target.id) is not target or not target.is_alive
            for target in targets
        ):
            self.log_event("error", _t("exc.invalid_target"))
            return False

        if card.subtype == CardSubtype.DODGE or card.name == CardName.SHAN:
            self.log_event("error", _t("error.shan_passive"))
            return False
        if card.subtype == CardSubtype.COUNTER:
            self.log_event("error", _t("exc.invalid_action"))
            return False

        # 杀类卡牌（普通杀/火杀/雷杀）特殊处理（含 subtype 变体）
        if card.is_sha:
            return self.combat.use_sha(player, card, targets)

        # M1-T02: 优先通过效果注册表路由
        effect = self.effect_registry.get(card.name)
        if effect:
            return effect.resolve(self, player, card, targets)

        # 借刀杀人单独路由
        if card.name == CardName.JIEDAO:
            return self.card_resolver.use_jiedao(player, card, targets)

        # 按子类型 fallback
        if card.subtype == CardSubtype.ALCOHOL:
            return self.card_resolver.use_jiu(player, card)
        if card.subtype == CardSubtype.CHAIN:
            return self.card_resolver.use_tiesuo(player, card, targets)
        if card.is_type(CardType.EQUIPMENT):
            return self.equipment_sys.equip(player, card)

        # 将使用的牌放入弃牌堆
        player.remove_card(card)
        self.deck.discard([card])
        return True

    # ==================== GameContext 协议方法 ====================

    def _request_wuxie(
        self, trick_card: Card, source: Player, target: Player | None = None, is_delay: bool = False
    ) -> bool:
        """请求无懈可击响应 — 委托给 CombatSystem (Phase 2.2)"""
        return self.combat.request_wuxie(trick_card, source, target, is_delay)

    def _ai_should_wuxie(
        self,
        responder: Player,
        source: Player,
        target: Player | None,
        trick_card: Card,
        currently_cancelled: bool,
    ) -> bool:
        """AI 决定是否使用无懈可击

        简单策略：
        - 对敌方使用的有害锦囊（目标是己方）更倾向无懈
        - 对己方收益锦囊不无懈
        - 如果当前已被无懈，考虑是否反无懈
        """
        from ai.strategy import is_enemy

        # 获取 AI bot 进行更智能的判断
        if responder.id in self.ai_bots:
            # 判断敌友关系（使用共享工具函数）
            is_source_enemy = is_enemy(responder, source, engine=self)
            is_target_friendly = target and not is_enemy(responder, target, engine=self)
            is_target_self = target == responder

            # 有害锦囊列表
            harmful_tricks = [
                CardName.JUEDOU,
                CardName.NANMAN,
                CardName.WANJIAN,
                CardName.GUOHE,
                CardName.SHUNSHOU,
                CardName.LEBUSISHU,
                CardName.BINGLIANG,
            ]

            # 锦囊当前未被抵消
            if not currently_cancelled:
                # 有害锦囊且目标是自己或友方 → 无懈
                if trick_card.name in harmful_tricks:
                    if is_target_self or is_target_friendly:
                        return True
                # 收益锦囊且来源是敌人 → 可能无懈（如敌方无中生有）
                if trick_card.name == CardName.WUZHONG and is_source_enemy:
                    # 随机决定是否无懈敌方的无中生有
                    return self.rng.random() < 0.3
            else:
                # 锦囊当前已被抵消，考虑反无懈
                # 有害锦囊被抵消了，且来源是敌人 → 不反无懈（让它失效）
                # 有害锦囊被抵消了，且来源是己方 → 考虑反无懈
                if trick_card.name in harmful_tricks:
                    if not is_source_enemy and (is_target_self or is_target_friendly):
                        # 己方对己方的有害锦囊被抵消？不太可能，跳过
                        pass
                    elif is_source_enemy:
                        # 敌方的有害锦囊被（友方？）抵消了，不需要反无懈
                        pass

        return False

    def discard_cards(self, player: Player, cards: list[Card]) -> None:
        """弃置卡牌"""
        for card in cards:
            player.remove_card(card)
        self.deck.discard(cards)

        if cards:
            cards_str = ", ".join(c.display_name for c in cards)
            from i18n import t as _t

            self.log_event("discard", _t("game.discard", player=player.name, cards=cards_str))

    # ==================== 伤害和死亡 ====================

    def deal_damage(
        self,
        source: Player | None,
        target: Player,
        damage: int,
        damage_type: str = "normal",
        _chain_propagating: bool = False,
        *,
        card: Card | None = None,
    ) -> None:
        """造成伤害（支持属性伤害与铁索连环传导）

        Args:
            source: 伤害来源，None 表示系统伤害（如闪电）
            target: 目标玩家
            damage: 伤害值，必须大于 0
            damage_type: 伤害类型 ("normal", "fire", "thunder")
            _chain_propagating: 内部参数，标记是否为连环传导伤害
            card: 造成伤害的实体牌，技能伤害可为空

        Raises:
            ValueError: 当 damage <= 0 或 target 无效时
        """
        if self.is_game_over():
            return
        # 输入验证
        if damage <= 0:
            logger.warning(f"deal_damage called with invalid damage={damage}")
            return
        if not target or not target.is_alive:
            logger.warning("deal_damage called with invalid target")
            return
        from i18n import t as _t

        source_name = source.name if source else _t("game.damage_system")
        old_hp = target.hp

        # 伤害类型显示
        damage_type_display = {
            "normal": "",
            "fire": _t("game.damage_fire"),
            "thunder": _t("game.damage_thunder"),
        }.get(damage_type, "")

        # Phase 2.3: 装备护甲修正伤害 (藤甲/白银狮子)
        damage = self.equipment_sys.modify_damage(target, damage, damage_type)

        target.take_damage(damage, source)

        # 详细的伤害日志
        self.log_event(
            "damage",
            _t(
                "game.damage",
                target=target.name,
                source=source_name,
                damage=damage,
                type=damage_type_display,
                old_hp=old_hp,
                new_hp=target.hp,
                max_hp=target.max_hp,
            ),
            source=source,
            target=target,
            damage=damage,
        )

        # 先结算本次濒死，再触发受伤技能或向下一名角色传导。
        if target.is_dying:
            self._handle_dying(target, source)
        if self.is_game_over():
            return

        # M1-T04: 发布 DAMAGE_INFLICTED 语义事件（被动技能通过 EventBus 监听触发）
        self.event_bus.emit(
            EventType.DAMAGE_INFLICTED,
            source=source,
            target=target,
            damage=damage,
            damage_type=damage_type,
            card=card,
        )
        if self.is_game_over():
            return
        if source is not None and source is not target:
            for bot in self.ai_bots.values():
                bot.record_behavior(source, "attack", target)

        # 铁索连环传导
        if damage_type in ["fire", "thunder"] and target.is_chained and not _chain_propagating:
            target.break_chain()  # 解除当前目标的连环状态
            self.log_event("chain", _t("game.chain_trigger", player=target.name))

            # 传导给其他被连环的角色（按座位顺序）
            for p in self.players:
                if p.is_alive and p != target and p.is_chained:
                    self.log_event("chain", _t("game.chain_propagate", player=p.name))
                    p.break_chain()  # 解除连环状态
                    self.deal_damage(source, p, damage, damage_type, _chain_propagating=True, card=card)
                    if self.is_game_over():
                        return

    def _handle_dying(self, player: Player, source: Player | None = None) -> None:
        """处理濒死状态

        当玩家体力 <= 0 时触发，向所有玩家请求桃救援

        Args:
            player: 濒死的玩家
            source: 造成此次伤害的角色，失去体力时为空
        """
        if not player:
            logger.error("_handle_dying called with None player")
            return

        from i18n import t as _t

        if self.is_game_over() or not player.is_alive:
            return
        hero_name = player.hero.display_name if player.hero else "???"
        self.log_event(
            "dying", _t("game.dying", player=player.name, hero=hero_name, hp=player.hp),
            source=source, target=player,
        )

        # 从当前回合角色起按座次询问，每人可以连续救援。
        for offset in range(len(self.players)):
            savior = self.players[(self.current_player_index + offset) % len(self.players)]
            if not savior.is_alive:
                continue
            while player.hp <= 0 and not self.is_game_over():
                card = self.request_handler.request_tao(savior, player)
                if card is None:
                    break
                wine = card.name == CardName.JIU and savior is player
                skill = None if wine or card.name == CardName.TAO else SkillId.JIJIU
                if not self.respond_with_card(savior, card, "jiu" if wine else "tao", skill):
                    break
                player.heal(1)
                message = "game.save_wine" if wine else "game.save_first_aid" if skill else "game.save"
                self.log_event(
                    "save", _t(message, savior=savior.name, player=player.name),
                    source=savior, target=player, card=card,
                )
                for bot in self.ai_bots.values():
                    bot.record_behavior(savior, "save", player)
                if (
                    savior is not player and player.has_skill(SkillId.JIUYUAN)
                    and player.identity == Identity.LORD and savior.hero
                    and savior.hero.kingdom == Kingdom.WU
                ):
                    player.heal(1)
                    self.log_event("skill", _t("game.jiuyuan", player=player.name))
            if player.hp > 0 or self.is_game_over():
                return

        self._handle_death(player, source)

    def _ai_should_save(self, savior: Player, dying: Player) -> bool:
        """AI决定是否救援"""
        if savior is dying:
            return True
        from ai.strategy import is_enemy

        return not is_enemy(savior, dying, engine=self)

    def _handle_death(self, player: Player, source: Player | None = None) -> None:
        """处理死亡"""
        if self.is_game_over() or not player.is_alive:
            return
        player.die()
        from i18n import t as _t

        self.log_event(
            "death", _t("game.death", player=player.name, identity=player.identity.chinese_name),
            source=source, target=player,
        )

        # M1-T04: 发布 DEATH 语义事件
        self.event_bus.emit(
            EventType.DEATH,
            target=player,
            source=source,
        )

        # 弃置所有牌
        all_cards = player.get_all_cards() + player.judge_area
        player.judge_area.clear()
        player.hand.clear()
        player.equipment = type(player.equipment)()
        self.deck.discard(all_cards)

        # 检查奖惩
        if source is not None and source is not player and source.is_alive:
            killer = source

            # 杀死反贼，摸三张牌
            if player.identity == Identity.REBEL:
                cards = self.deck.draw(3)
                killer.draw_cards(cards)
                self.log_event("reward", _t("game.reward_rebel", killer=killer.name))

            # 主公杀死忠臣，弃置所有牌
            if killer.identity == Identity.LORD and player.identity == Identity.LOYALIST:
                discard_cards = killer.get_all_cards()
                killer.hand.clear()
                killer.equipment = type(killer.equipment)()
                self.deck.discard(discard_cards)
                self.log_event("penalty", _t("game.penalty_loyalist", killer=killer.name))

        # 检查游戏是否结束
        self.check_game_over()

    def check_game_over(self) -> bool:
        """检查游戏是否结束"""
        if self.is_game_over():
            return True
        alive_players = self.get_alive_players()

        # 检查主公是否存活
        lord = None
        for p in self.players:
            if p.identity == Identity.LORD:
                lord = p
                break

        if lord and not lord.is_alive:
            # 主公死亡
            # 检查是否只剩内奸
            spy_count = sum(1 for p in alive_players if p.identity == Identity.SPY)
            if len(alive_players) == spy_count and spy_count > 0:
                self.winner_identity = Identity.SPY
                self.state = GameState.FINISHED
                self._finish_match_timing()
                from i18n import t as _t

                self.log_event("game_over", _t("game.over_spy_wins"))
                return True
            else:
                self.winner_identity = Identity.REBEL
                self.state = GameState.FINISHED
                self._finish_match_timing()
                self.log_event("game_over", self.get_winner_message())
                return True

        # 检查反贼和内奸是否全部死亡
        rebel_alive = any(p.identity == Identity.REBEL and p.is_alive for p in self.players)
        spy_alive = any(p.identity == Identity.SPY and p.is_alive for p in self.players)

        if not rebel_alive and not spy_alive:
            self.winner_identity = Identity.LORD
            self.state = GameState.FINISHED
            self._finish_match_timing()
            self.log_event("game_over", self.get_winner_message())
            return True

        return False

    def is_game_over(self) -> bool:
        """检查游戏是否结束"""
        return self.state == GameState.FINISHED

    def get_winner_message(self) -> str:
        """获取胜利消息"""
        from i18n import t as _t

        if self.siege_challenge and self.winner_identity == Identity.LORD:
            return _t("game.siege.win")
        if self.siege_challenge and self.winner_identity == Identity.REBEL:
            if self.human_player is not None and self.human_player.is_alive:
                return _t("game.siege.round_limit", limit=SIEGE_ROUND_LIMIT)
            return _t("game.siege.defeat")
        if self.winner_identity == Identity.LORD:
            return _t("game.over_lord_wins")
        elif self.winner_identity == Identity.REBEL:
            return _t("game.over_rebel_wins")
        elif self.winner_identity == Identity.SPY:
            return _t("game.over_spy_wins")
        return _t("game.over_generic")

    # ==================== 无 UI 对战接口（用于压测/AI研究） ====================

    def setup_headless_game(
        self, player_count: int, ai_difficulty: str = "normal", seed: int | None = None
    ) -> None:
        """设置无 UI 对战（用于压力测试与 AI 研究）

        Args:
            player_count: 玩家数量（2-8）
            ai_difficulty: AI 难度 ("easy", "normal", "hard")
            seed: 随机种子（用于复现对局），None 则自动生成

        Raises:
            ValueError: 当玩家数量不在 2-8 范围内时
        """
        from ai.bot import AIBot, AIDifficulty

        if player_count < 2 or player_count > 8:
            from i18n import t as _t

            raise ValueError(_t("error.player_count"))

        # M3-T01: 统一随机种子注入与记录
        if seed is None:
            seed = self.rng.getrandbits(32)
        self.match_id = uuid4().hex
        self.game_seed = seed
        self.rng.seed(seed)
        self.match_events.clear()
        self.round_count = 0
        from i18n import t as _t

        self.siege_challenge = False
        self.log_event("system", _t("game.random_seed", seed=seed))

        # 初始化动作日志（用于回放）
        self.action_log = []

        # 创建玩家（全部为 AI）
        self.players.clear()
        self._assign_identities_for_count(player_count)

        # 随机选择武将
        all_heroes = self.hero_repo.get_all_heroes()
        self.rng.shuffle(all_heroes)

        # 设置 AI 难度
        difficulty_map = {
            "easy": AIDifficulty.EASY,
            "normal": AIDifficulty.NORMAL,
            "hard": AIDifficulty.HARD,
        }
        difficulty = difficulty_map.get(ai_difficulty, AIDifficulty.NORMAL)

        # 先创建玩家并分配身份，再分配武将（确保 set_hero 能正确识别主公 +1 HP）
        for i in range(player_count):
            player = Player(id=i, name=f"AI_{i + 1}", is_ai=True, seat=i)
            self.players.append(player)

        # BUG-FIX: 先分配身份，再分配武将——否则 set_hero 无法识别主公身份，导致主公缺少 +1 HP
        self._assign_identities()

        for i, player in enumerate(self.players):
            # 分配武将
            if i < len(all_heroes):
                import copy

                hero = copy.deepcopy(all_heroes[i])
                player.set_hero(hero)

            # 创建 AI
            self.ai_bots[player.id] = AIBot(player, difficulty)

        # 重置牌堆
        self.deck.reset()

        # 发初始手牌
        for player in self.players:
            cards = self.deck.draw(4)
            player.draw_cards(cards)

        self.state = GameState.IN_PROGRESS
        self.current_player_index = 0
        self.round_count = 1
        self.start_match_timing()

    def _assign_identities_for_count(self, player_count: int) -> None:
        """为指定人数分配身份配置"""
        # 预配置身份（稍后在 _assign_identities 中使用）
        pass  # _assign_identities 会处理

    def run_headless_turn(self, max_actions: int = 50) -> bool:
        """执行当前玩家的无 UI 回合（委托给 TurnManager）

        Args:
            max_actions: 单回合最大操作数（防止死循环）

        Returns:
            回合是否正常完成
        """
        if self.is_game_over():
            return False
        player = self.current_player

        if not player.is_alive:
            self.next_turn()
            return True

        self.turn_manager.run_turn(player)
        return True

    def export_action_log(self, filepath: str | None = None) -> str:
        """导出 action_log 为 JSON 文件（M3-T02）

        Args:
            filepath: 导出路径，None 则自动生成

        Returns:
            导出的文件路径
        """
        import json
        from datetime import datetime

        if not hasattr(self, "action_log"):
            self.action_log = []

        # 构建导出数据
        export_data = {
            "version": "1.0",
            "match_id": self.match_id,
            "exported_at": datetime.now().isoformat(),
            "game_seed": getattr(self, "game_seed", None),
            "player_count": len(self.players),
            "players": [
                {
                    "id": p.id,
                    "name": p.name,
                    "hero": p.hero.name if p.hero else None,
                    "identity": p.identity.value if p.identity else None,
                }
                for p in self.players
            ],
            "winner": self.winner_identity.value if self.winner_identity else None,
            "rounds": self.round_count,
            "actions": self.action_log,
        }

        # 生成文件路径
        if filepath is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            seed_str = f"_seed{self.game_seed}" if hasattr(self, "game_seed") else ""
            filepath = f"logs/action_log_{timestamp}{seed_str}.json"

        # 确保目录存在
        Path(filepath).parent.mkdir(parents=True, exist_ok=True)

        # 写入文件
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(export_data, f, ensure_ascii=False, indent=2)

        from i18n import t as _t

        self.log_event("system", _t("game.action_log_exported", filepath=filepath))
        return filepath

    def run_headless_battle(self, max_rounds: int = 100) -> dict[str, Any]:
        """运行完整的无 UI 对局

        Args:
            max_rounds: 最大回合数

        Returns:
            对局结果字典
        """
        from i18n import t as _t

        first_round = self.round_count
        while self.state == GameState.IN_PROGRESS and self.round_count - first_round < max_rounds:
            self.run_headless_turn()
            self.next_turn()

        return {
            "winner": self.winner_identity.chinese_name
            if self.winner_identity
            else _t("game.timeout"),
            "rounds": self.round_count if self.is_game_over() else self.round_count - first_round,
            "players": [p.name for p in self.players],
            "heroes": [p.hero.name if p.hero else _t("game.no_hero") for p in self.players],
            "identities": [p.identity.chinese_name for p in self.players],
            "finished": self.state == GameState.FINISHED,
        }
