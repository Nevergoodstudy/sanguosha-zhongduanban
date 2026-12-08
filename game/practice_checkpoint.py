"""Versioned checkpoints between local turns."""

from __future__ import annotations

import logging
import os
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal

from pydantic import BaseModel, Field, JsonValue, model_validator

from ai.bot import AIBot, AIDifficulty

from .card import Card
from .constants import SIEGE_ROUND_LIMIT
from .engine import GameEngine
from .enums import GamePhase, GameState
from .hero import Hero, Skill
from .match_history import MatchEvent, MatchHistory
from .player import Identity, Player
from .skill import SkillSystem

logger = logging.getLogger(__name__)

# Previous bundled versions used compatible practice decks and preset heroes.
_PREVIOUS_PRACTICE_CONTENT = (
    "5b91aa8eab9b3ab1e2656523e8811429e7aa11cf35b0d736e2aff8302b090a41",
    "4915d6738e4c936bb0410a75aaa655740d9b613a76ede1830137e12a17547cbc",
)


@lru_cache(maxsize=1)
def _bundled_content_version() -> str:
    data_directory = Path(__file__).resolve().parent.parent / "data"
    fingerprint = sha256()
    for filename in (
        "cards.json", "heroes.json", "heroes_new.json", "card_effects.json",
        "skill_config.json", "skill_dsl.json",
    ):
        fingerprint.update(filename.encode("ascii"))
        fingerprint.update(data_directory.joinpath(filename).read_text(encoding="utf-8").encode("utf-8"))
    return fingerprint.hexdigest()


def _content_version() -> str:
    bundled = _bundled_content_version()
    plugin_directory = os.environ.get("SANGUOSHA_SKILL_DIR")
    if not plugin_directory:
        return bundled
    fingerprint = sha256(bytes.fromhex(bundled))
    for path in sorted(Path(plugin_directory).glob("*.json")):
        fingerprint.update(path.name.encode("utf-8"))
        fingerprint.update(sha256(path.read_bytes()).digest())
    return fingerprint.hexdigest()


class _TurnCheckpoint(BaseModel):
    """Store the complete state needed to start the next turn."""

    version: Literal[1]
    rules_version: Literal[1, 2]
    content_version: str | None = None
    match_id: str | None = None
    seed: int
    random_state: tuple[int, tuple[int, ...], float | None]
    round_count: int
    current_player_index: int
    phase: GamePhase
    skills_enabled: bool
    players: tuple[Player, ...]
    draw_pile: list[Card]
    discard_pile: list[Card]
    actions: list[dict[str, JsonValue]]
    events: list[MatchEvent]
    elapsed_seconds: float = Field(default=0, ge=0, allow_inf_nan=False)
    metrics_complete: bool = False

    @model_validator(mode="after")
    def _check_report_references(self) -> _TurnCheckpoint:
        player_ids = {player.id for player in self.players}
        for event in self.events:
            if "source_id" in event and event["source_id"] not in player_ids:
                raise ValueError("Checkpoint refers to an unknown source player")
            if "target_id" in event and event["target_id"] not in player_ids:
                raise ValueError("Checkpoint refers to an unknown target player")
        for action in self.actions:
            if action.get("action_type") in ("PLAY_CARD", "RESPOND"):
                player_id = action.get("player_id")
                if type(player_id) is not int or player_id not in player_ids:
                    raise ValueError("Checkpoint refers to an unknown acting player")
        return self


class PracticeCheckpoint(_TurnCheckpoint):
    """A two-seat practice checkpoint, including files from earlier releases."""

    format: Literal["sanguosha-practice"]
    rules_version: Literal[1]
    players: tuple[Player, Player]

    @model_validator(mode="after")
    def _check_seats(self) -> PracticeCheckpoint:
        if (
            self.round_count < 1
            or self.current_player_index not in (0, 1)
            or [player.id for player in self.players] != [0, 1]
            or not all(player.hero and player.is_alive for player in self.players)
            or not self.players[1].is_ai
        ):
            raise ValueError("Invalid practice checkpoint seats or turn")
        return self


PracticeCheckpoint.model_rebuild(_types_namespace={"Card": Card, "Hero": Hero, "Skill": Skill})


class _BotCheckpoint(BaseModel):
    difficulty: AIDifficulty
    identity_guess: dict[int, Identity]


class IdentityCheckpoint(_TurnCheckpoint):
    """A local identity match with one human seat and saved AI state."""

    format: Literal["sanguosha-identity"]
    content_version: str
    match_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    bots: dict[int, _BotCheckpoint]
    siege_challenge: bool = False

    @model_validator(mode="after")
    def _check_seats(self) -> IdentityCheckpoint:
        if (
            self.round_count < 1
            or not 2 <= len(self.players) <= 8
            or not 0 <= self.current_player_index < len(self.players)
            or not self.players[self.current_player_index].is_alive
            or [player.id for player in self.players] != list(range(len(self.players)))
            or [player.seat for player in self.players] != list(range(len(self.players)))
            or not all(player.hero for player in self.players)
            or sum(player.identity == Identity.LORD for player in self.players) != 1
            or sum(not player.is_ai for player in self.players) != 1
            or set(self.bots) != {player.id for player in self.players if player.is_ai}
        ):
            raise ValueError("Invalid identity checkpoint seats or turn")
        if self.siege_challenge != (self.rules_version == 2):
            raise ValueError("Checkpoint rules version does not match the selected mode")
        if self.siege_challenge and (
            self.round_count > SIEGE_ROUND_LIMIT
            or tuple(player.identity for player in self.players)
            != (Identity.LORD, Identity.REBEL, Identity.REBEL)
            or self.players[0].is_ai
            or not self.players[0].is_alive
            or not any(player.is_alive for player in self.players[1:])
        ):
            raise ValueError("Invalid siege challenge checkpoint")
        return self


IdentityCheckpoint.model_rebuild(_types_namespace={"Card": Card, "Hero": Hero, "Skill": Skill})


def identity_checkpoint_path(match_id: str) -> Path:
    """Return the local checkpoint path for one identity match."""
    return MatchHistory.default_path().with_name("checkpoints") / f"{match_id}.json"


def list_identity_checkpoints() -> list[Path]:
    """List unfinished identity checkpoint files from most to least recent."""
    directory = MatchHistory.default_path().with_name("checkpoints")
    checkpoints = list(directory.glob("*.json"))
    if not checkpoints:
        return []
    history = MatchHistory()
    history.load()
    completed_ids = {report.match_id for report in history.records}
    candidates = []
    for path in checkpoints:
        if path.stem in completed_ids:
            continue
        try:
            candidates.append((path.stat().st_mtime_ns, path))
        except FileNotFoundError:
            continue
    return [path for _, path in sorted(candidates, reverse=True)]


def save_practice_checkpoint(engine: GameEngine, destination: Path) -> None:
    """Save from the game worker after the next seat has been selected."""
    _save_checkpoint(engine, destination, practice=True)


def save_identity_checkpoint(engine: GameEngine, destination: Path) -> None:
    """Save a local identity game at the start of a turn."""
    _save_checkpoint(engine, destination, practice=False)


def _save_checkpoint(engine: GameEngine, destination: Path, *, practice: bool) -> None:
    state: _TurnCheckpoint = _TurnCheckpoint.model_construct(
        version=1,
        rules_version=2 if engine.siege_challenge and not practice else 1,
        content_version=_content_version(),
        match_id=engine.match_id,
        seed=engine.game_seed,
        random_state=engine.rng.getstate(),
        round_count=engine.round_count,
        current_player_index=engine.current_player_index,
        phase=engine.phase,
        skills_enabled=engine.skill_system is not None,
        players=tuple(engine.players),
        draw_pile=engine.deck.draw_pile,
        discard_pile=engine.deck.discard_pile,
        actions=engine.action_log,
        events=engine.match_events,
        elapsed_seconds=engine.match_duration_seconds,
        metrics_complete=engine.match_metrics_complete,
    )
    fields = dict(state)
    checkpoint: _TurnCheckpoint
    if practice:
        checkpoint = PracticeCheckpoint.model_construct(format="sanguosha-practice", **fields)
    if not practice:
        bots = {
            player_id: _BotCheckpoint(
                difficulty=bot.difficulty,
                identity_guess=bot.identity_guess,
            )
            for player_id, bot in engine.ai_bots.items()
        }
        checkpoint = IdentityCheckpoint.model_construct(
            format="sanguosha-identity", bots=bots, siege_challenge=engine.siege_challenge, **fields
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(checkpoint.model_dump_json().encode("utf-8"))
            file.flush()
            os.fsync(file.fileno())
            file.close()
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)


def load_practice_checkpoint(source: Path) -> GameEngine:
    """Restore a practice game from a checkpoint made before the next turn."""
    checkpoint = PracticeCheckpoint.model_validate_json(source.read_bytes())
    return _restore_checkpoint(checkpoint)


def load_identity_checkpoint(source: Path) -> GameEngine:
    """Restore a local identity game at the start of a turn."""
    checkpoint = IdentityCheckpoint.model_validate_json(source.read_bytes())
    if checkpoint.match_id != source.stem:
        raise ValueError("Checkpoint filename does not match the saved identity match")
    return _restore_checkpoint(checkpoint)


def load_latest_identity_checkpoint() -> GameEngine | None:
    """Restore the newest usable unfinished identity checkpoint."""
    latest_error = None
    for path in list_identity_checkpoints():
        try:
            return load_identity_checkpoint(path)
        except (OSError, ValueError) as error:
            logger.warning("Could not load identity checkpoint %s: %s", path, error)
            if latest_error is None:
                latest_error = error
    if latest_error is not None:
        raise latest_error
    return None


def _restore_checkpoint(checkpoint: PracticeCheckpoint | IdentityCheckpoint) -> GameEngine:
    supported_content: tuple[str | None, ...] = (_content_version(),)
    if isinstance(checkpoint, PracticeCheckpoint) and not os.environ.get("SANGUOSHA_SKILL_DIR"):
        supported_content += (None, *_PREVIOUS_PRACTICE_CONTENT)
    if checkpoint.content_version not in supported_content:
        raise ValueError("Checkpoint was created with different game content")
    engine = GameEngine()
    if isinstance(checkpoint, IdentityCheckpoint):
        engine.siege_challenge = checkpoint.siege_challenge
    if checkpoint.match_id is not None:
        engine.match_id = checkpoint.match_id
    engine.game_seed = checkpoint.seed
    engine.rng.setstate(checkpoint.random_state)
    engine.players.extend(checkpoint.players)
    engine.human_player = next((player for player in engine.players if not player.is_ai), None)
    engine.deck.draw_pile = checkpoint.draw_pile
    engine.deck.discard_pile = checkpoint.discard_pile
    if checkpoint.skills_enabled:
        engine.set_skill_system(SkillSystem(engine))
    for player in engine.players:
        if player.is_ai:
            saved_bot = checkpoint.bots[player.id] if isinstance(checkpoint, IdentityCheckpoint) else None
            bot = AIBot(player, saved_bot.difficulty if saved_bot else AIDifficulty.EASY)
            if saved_bot:
                bot.identity_guess.update(saved_bot.identity_guess)
            engine.ai_bots[player.id] = bot
    engine.round_count = checkpoint.round_count
    engine.current_player_index = checkpoint.current_player_index
    engine.state = GameState.IN_PROGRESS
    engine.phase = checkpoint.phase
    engine.action_log = checkpoint.actions
    engine.match_events = checkpoint.events
    engine.start_match_timing(checkpoint.elapsed_seconds, metrics_complete=checkpoint.metrics_complete)
    return engine
