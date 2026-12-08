"""对战历史记录系统 (P3-3)

持久化存储每局游戏结果，支持查询和统计分析。
数据以 JSON 格式存储在 data/match_history.json。

用法:
    history = MatchHistory()
    history.record(MatchResult(
        winner="lord",
        player_count=5,
        rounds=12,
        duration_seconds=360.0,
        players=[
            PlayerStat(name="玩家1", hero="曹操", identity="lord",
                       is_ai=False, survived=True, kills=2, damage_dealt=5),
        ],
    ))
    history.save()
    stats = history.get_stats()
"""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from copy import deepcopy
from dataclasses import asdict, dataclass, field, replace
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING, Annotated, Any, Literal

from pydantic import Field, JsonValue, TypeAdapter, ValidationError
from typing_extensions import NotRequired, TypedDict

if TYPE_CHECKING:
    from .engine import GameEngine

logger = logging.getLogger(__name__)

# 默认存储路径
_LEGACY_PATH = Path(__file__).parent.parent / "data" / "match_history.json"


class MatchEvent(TypedDict):
    """A rendered match event with optional structured attribution."""

    turn: int
    phase: str
    message: str
    kind: NotRequired[str]
    source_id: NotRequired[int]
    target_id: NotRequired[int]
    damage: NotRequired[int]


@dataclass(slots=True)
class PlayerStat:
    """单个玩家的对局统计。"""

    name: str = ""
    hero: str = ""
    identity: str = ""  # lord / loyalist / rebel / spy
    is_ai: bool = True
    survived: bool = False
    kills: int = 0
    damage_dealt: int = 0
    damage_taken: int = 0
    cards_played: int = 0
    hero_id: str = ""


@dataclass(slots=True)
class MatchResult:
    """单局游戏结果。"""

    match_id: str = ""
    timestamp: Annotated[float, Field(ge=0, le=253402300799)] = field(default_factory=time.time)
    winner: str = ""  # lord / rebel / spy
    player_count: int = 0
    rounds: int = 0
    duration_seconds: Annotated[float, Field(ge=0, allow_inf_nan=False)] = 0.0
    players: list[PlayerStat] = field(default_factory=list)
    mode: str = "standard"
    game_version: str = ""
    game_seed: int | None = None
    events: list[MatchEvent] = field(default_factory=list)
    actions: list[dict[str, JsonValue]] = field(default_factory=list)
    metrics_version: int = 0
    metrics_complete: bool = True


@dataclass(slots=True)
class _HistoryData:
    matches: list[MatchResult]
    next_id: int | None = None
    version: Literal["1.0", "1.1"] | None = None


_HISTORY_DATA = TypeAdapter(_HistoryData)


class MatchHistory:
    """对战历史管理器。

    支持记录、查询和统计游戏结果。
    数据持久化为 JSON 文件。
    """

    def __init__(self, path: str | Path | None = None) -> None:
        self._path = Path(path) if path else self.default_path()
        self._legacy_path = _LEGACY_PATH if path is None else self._path
        self._records: list[MatchResult] = []
        self._next_id: int = 1
        self._pending: dict[str, tuple[MatchResult, bool]] = {}
        self._cleared = False

    @property
    def records(self) -> list[MatchResult]:
        return list(self._records)

    def load(self, *, raise_on_error: bool = False) -> None:
        """Refresh the history, optionally propagating read errors to the caller."""
        try:
            self._records, self._next_id = self._read()
        except OSError as error:
            if raise_on_error:
                raise
            logger.warning("无法读取对战历史: %s", error)
            self._records, self._next_id = [], 1
        self._pending.clear()
        self._cleared = False

    def _read(self) -> tuple[list[MatchResult], int]:
        for source in dict.fromkeys((self._path, self._legacy_path)):
            try:
                content = source.read_bytes()
            except FileNotFoundError:
                continue
            break
        else:
            return [], 1
        try:
            data = _HISTORY_DATA.validate_json(content, strict=True)
        except ValidationError as error:
            raise OSError(f"Unreadable match history {source}: invalid format") from error
        return data.matches, max(1, data.next_id or len(data.matches) + 1)

    def save(self) -> None:
        """保存历史记录到文件。"""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        # Lock a stable path so replacing the history file never releases the lock.
        with self._path.with_suffix(self._path.suffix + ".lock").open("a+b") as lock_file:
            if sys.platform == "win32":
                import msvcrt

                lock_file.seek(0)
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl

                fcntl.flock(lock_file, fcntl.LOCK_EX)

            records, next_id = self._read()
            if self._cleared:
                records, next_id = [], 1
            reserved_ids = {record.match_id for record in records} | {
                match_id for match_id, (_, generated) in self._pending.items() if not generated
            }
            assigned_ids = []
            for match_id, (result, generated) in self._pending.items():
                if generated:
                    match_id, next_id = self._allocate_id(next_id, reserved_ids)
                    reserved_ids.add(match_id)
                    assigned_ids.append((result, match_id))
                    result = replace(result, match_id=match_id)
                records = [record for record in records if record.match_id != match_id]
                records.append(result)

            self._write(records, next_id)
            for result, match_id in assigned_ids:
                result.match_id = match_id
            self._records, self._next_id = records, next_id
            self._pending.clear()
            self._cleared = False

    def _write(self, records: list[MatchResult], next_id: int) -> None:
        data = {
            "version": "1.1",
            "next_id": next_id,
            "matches": [asdict(record) for record in records],
        }
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=self._path.parent, delete=False
        ) as file:
            temporary = Path(file.name)
            try:
                json.dump(data, file, indent=2, ensure_ascii=False)
                file.flush()
                os.fsync(file.fileno())
                file.close()
                temporary.replace(self._path)
            finally:
                temporary.unlink(missing_ok=True)

    @staticmethod
    def default_path() -> Path:
        configured = os.environ.get("SANGUOSHA_DATA_HOME")
        if configured:
            return Path(configured) / "match_history.json"
        if sys.platform == "darwin":
            return Path.home() / "Library" / "Application Support" / "Sanguosha" / "match_history.json"
        if sys.platform == "win32":
            return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Sanguosha" / "match_history.json"
        directory = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
        return directory / "sanguosha" / "match_history.json"

    def latest(self, *, raise_on_error: bool = False) -> MatchResult | None:
        """Return the newest match after refreshing the history from disk."""
        self.load(raise_on_error=raise_on_error)
        return self._records[-1] if self._records else None

    def record(self, result: MatchResult) -> str:
        """记录一局游戏结果。

        Args:
            result: 游戏结果数据

        Returns:
            分配的 match_id
        """
        generated = not result.match_id
        if generated:
            result.match_id, self._next_id = self._allocate_id(
                self._next_id, {record.match_id for record in self._records}
            )
        self._records = [record for record in self._records if record.match_id != result.match_id]
        self._records.append(result)
        previous = self._pending.pop(result.match_id, None)
        self._pending[result.match_id] = (result, generated or (previous is not None and previous[1]))
        return result.match_id

    @staticmethod
    def _allocate_id(next_id: int, reserved_ids: set[str]) -> tuple[str, int]:
        while f"match_{next_id:06d}" in reserved_ids:
            next_id += 1
        return f"match_{next_id:06d}", next_id + 1

    def get_recent(self, count: int = 10) -> list[MatchResult]:
        """获取最近 N 局记录。"""
        return list(reversed(self._records[-count:]))

    def get_by_id(self, match_id: str) -> MatchResult | None:
        """按 match_id 查询。"""
        for r in self._records:
            if r.match_id == match_id:
                return r
        return None

    def get_stats(self) -> dict[str, Any]:
        """生成总体统计摘要。"""
        if not self._records:
            return {"total_matches": 0}

        wins: dict[str, int] = {}
        total_rounds = 0
        total_duration = 0.0
        total_kills = 0
        human_wins = 0
        human_total = 0

        for r in self._records:
            wins[r.winner] = wins.get(r.winner, 0) + 1
            total_rounds += r.rounds
            total_duration += r.duration_seconds

            for p in r.players:
                total_kills += p.kills
                if not p.is_ai:
                    human_total += 1
                    if self._player_won(p.identity, r.winner):
                        human_wins += 1

        n = len(self._records)
        return {
            "total_matches": n,
            "win_distribution": wins,
            "avg_rounds": total_rounds / n,
            "avg_duration_seconds": total_duration / n,
            "total_kills": total_kills,
            "human_win_rate": human_wins / human_total if human_total else 0.0,
        }

    def get_hero_stats(self) -> dict[str, dict[str, int]]:
        """按武将统计胜率。

        Returns:
            {hero_name: {"wins": N, "total": N}}
        """
        stats: dict[str, dict[str, int]] = {}
        for r in self._records:
            for p in r.players:
                if p.hero not in stats:
                    stats[p.hero] = {"wins": 0, "total": 0}
                stats[p.hero]["total"] += 1
                if self._player_won(p.identity, r.winner):
                    stats[p.hero]["wins"] += 1
        return stats

    def clear(self) -> None:
        """清空所有记录。"""
        self._records.clear()
        self._next_id = 1
        self._pending.clear()
        self._cleared = True

    @staticmethod
    def _player_won(identity: str, winner: str) -> bool:
        """判断玩家身份是否属于获胜方。"""
        if winner == "lord":
            return identity in ("lord", "loyalist")
        if winner == "rebel":
            return identity == "rebel"
        if winner == "spy":
            return identity == "spy"
        return False


def record_completed_match(engine: GameEngine, *, practice: bool) -> tuple[MatchResult, bool]:
    """保存已结算的本地对局，写盘失败时仍可显示本局战报。"""
    try:
        game_version = version("sanguosha")
    except PackageNotFoundError:
        game_version = "source"

    players = {
        player.id: PlayerStat(
            name=player.name,
            hero=player.hero.name if player.hero else "",
            hero_id=player.hero.id if player.hero else "",
            identity=player.identity.value,
            is_ai=player.is_ai,
            survived=player.is_alive,
        )
        for player in engine.players
    }
    for event in engine.match_events:
        kind = event.get("kind")
        source_id = event.get("source_id")
        target_id = event.get("target_id")
        if kind == "damage" and target_id is not None and "damage" in event:
            damage = event["damage"]
            players[target_id].damage_taken += damage
            if source_id is not None:
                players[source_id].damage_dealt += damage
        if kind == "death" and source_id is not None and source_id != target_id:
            players[source_id].kills += 1
    for action in engine.action_log:
        if action["action_type"] in ("PLAY_CARD", "RESPOND"):
            players[action["player_id"]].cards_played += 1

    mode = "practice" if practice else "standard"
    if engine.siege_challenge:
        mode = "siege"
    result = MatchResult(
        match_id=engine.match_id,
        winner=engine.winner_identity.value if engine.winner_identity else "",
        player_count=len(engine.players),
        rounds=engine.round_count,
        duration_seconds=engine.match_duration_seconds,
        players=list(players.values()),
        mode=mode,
        game_version=game_version,
        game_seed=engine.game_seed,
        events=list(engine.match_events),
        actions=deepcopy(engine.action_log),
        metrics_version=1,
        metrics_complete=engine.match_metrics_complete,
    )
    history = MatchHistory()
    history.record(result)
    try:
        history.save()
    except OSError:
        logger.exception("无法保存本局战报")
        return result, False
    return result, True
