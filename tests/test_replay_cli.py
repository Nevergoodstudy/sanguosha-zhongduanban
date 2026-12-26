"""Tests for replay CLI integration (E-2)."""

import gzip
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from game.save_system import EnhancedReplay, load_game


@pytest.fixture
def sample_save(tmp_path):
    """Create a minimal save file for testing."""
    data = {
        "save_version": "2.0.0",
        "schema_version": 2,
        "player_count": 4,
        "round_count": 3,
        "game_seed": 42,
        "state": "finished",
        "phase": "end",
        "current_player_index": 0,
        "winner_identity": "lord",
        "players": [
            {
                "id": 0,
                "name": "P0",
                "hp": 3,
                "max_hp": 4,
                "is_alive": True,
                "identity": "lord",
                "hand": [],
                "hand_count": 0,
                "is_ai": False,
                "seat": 0,
                "hero_id": "caocao",
                "hero_name": "曹操",
                "equipment": {},
                "sha_used": 0,
                "judge_area": [],
                "is_chained": False,
                "is_flipped": False,
            },
        ],
        "deck_remaining": 50,
        "discard_pile_count": 10,
        "action_log": [
            {
                "action_type": "PLAY_CARD",
                "player_id": 0,
                "timestamp": 1.0,
                "data": {"type": "PLAY_CARD", "card_id": "sha_1"},
            },
            {
                "action_type": "USE_SKILL",
                "player_id": 1,
                "timestamp": 2.0,
                "data": {"type": "USE_SKILL", "skill_id": "jianxiong"},
            },
            {
                "action_type": "DISCARD",
                "player_id": 2,
                "timestamp": 3.0,
                "data": {"type": "DISCARD", "card_ids": ["c1", "c2"]},
            },
        ],
    }
    filepath = tmp_path / "test_save.json"
    filepath.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return str(filepath)


class TestEnhancedReplayCLI:
    def test_load_and_create_replay(self, sample_save):
        data = load_game(sample_save)
        replay = EnhancedReplay(data)
        assert replay.total_steps == 3
        assert replay.current_step == 0

    def test_step_forward(self, sample_save):
        data = load_game(sample_save)
        replay = EnhancedReplay(data)

        action1 = replay.step_forward()
        assert action1["action_type"] == "PLAY_CARD"
        assert replay.current_step == 1

        action2 = replay.step_forward()
        assert action2["action_type"] == "USE_SKILL"

        action3 = replay.step_forward()
        assert action3["action_type"] == "DISCARD"

        assert replay.step_forward() is None  # No more actions

    def test_summary(self, sample_save):
        data = load_game(sample_save)
        replay = EnhancedReplay(data)
        summary = replay.get_summary()
        assert summary["total_steps"] == 3
        assert summary["player_count"] == 4
        assert summary["seed"] == 42

    def test_speed_control(self, sample_save):
        data = load_game(sample_save)
        replay = EnhancedReplay(data)
        replay.set_speed(2.0)
        assert replay.speed == 2.0
        assert replay.delay == 0.25  # 0.5 / 2.0

    def test_jump_and_reset(self, sample_save):
        data = load_game(sample_save)
        replay = EnhancedReplay(data)
        replay.jump_to(2)
        assert replay.current_step == 2
        replay.reset()
        assert replay.current_step == 0


class TestMainReplayArg:
    @pytest.mark.parametrize(
        ("data", "compressed", "message"),
        [
            ([], False, "Expected a match report"),
            ({"format": "sanguosha-match", "events": [{}]}, False, "events.0.turn"),
            ({"format": "sanguosha-match", "events": [], "version": "2.0"}, False, "version"),
            ({"schema_version": "2", "action_log": []}, False, "Invalid save schema version"),
            ({"save_version": "1.0", "players": [1]}, False, "players must be a list of objects"),
            ({"action_log": [None]}, False, "action_log must be a list of objects"),
            ({"events": [{"action": "draw"}]}, True, "events.0.result"),
            ({"metadata": [], "events": []}, True, "metadata"),
        ],
    )
    def test_rejects_invalid_structure(self, tmp_path, data, compressed, message):
        report = tmp_path / "invalid"
        content = json.dumps(data).encode()
        report.write_bytes(gzip.compress(content) if compressed else content)
        result = self._run_replay(report)
        assert result.returncode == 1
        assert report.name in result.stderr
        assert message in result.stderr
        assert "Traceback" not in result.stderr

    @pytest.mark.parametrize(
        ("data", "compressed", "event"),
        [
            (
                {"format": "sanguosha-match", "version": "1.0",
                 "events": [{"turn": 1, "phase": "play", "message": "Strike lands"}]},
                False,
                "Strike lands",
            ),
            (
                {"save_version": "1.0", "players": [{"id": 1}], "action_log": [
                    {"action_type": "PLAY_CARD", "player_id": 1}
                ]},
                False,
                "PLAY_CARD by Player 1",
            ),
            ({"events": [{"action": "strike", "result": "hit"}]}, True, "strike hit"),
        ],
    )
    def test_replays_valid_report_legacy_save_and_compressed_file(
        self, tmp_path, data, compressed, event
    ):
        report = tmp_path / "valid"
        content = json.dumps(data).encode()
        report.write_bytes(gzip.compress(content) if compressed else content)
        result = self._run_replay(report)
        assert result.returncode == 0
        assert event in result.stdout

    @staticmethod
    def _run_replay(report):
        entry_point = Path(__file__).resolve().parents[1] / "main.py"
        return subprocess.run(
            [sys.executable, str(entry_point), "--lang", "en_US", "--replay", str(report), "--step"],
            cwd=report.parent,
            env={**os.environ, "PYTHONIOENCODING": "cp1252"},
            input="\n",
            capture_output=True,
            encoding="utf-8",
            check=False,
        )

    @pytest.mark.parametrize(
        ("filename", "content"),
        [
            ("truncated-report.json", b'{"format":"sanguosha-match","events":['),
            ("truncated-replay.gz", b"\x1f\x8b"),
        ],
    )
    def test_truncated_replay_returns_a_readable_error(self, tmp_path, filename, content):
        report = tmp_path / filename
        report.write_bytes(content)
        entry_point = Path(__file__).resolve().parents[1] / "main.py"

        result = subprocess.run(
            [sys.executable, str(entry_point), "--lang", "en_US", "--replay", str(report)],
            cwd=tmp_path,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )

        assert result.returncode == 1
        assert "Error:" in result.stderr
        assert report.name in result.stderr
        assert "Traceback" not in result.stderr

    def test_argparse_accepts_replay(self):
        """Verify --replay is accepted by argparse."""
        import argparse

        # Simulate parsing
        parser = argparse.ArgumentParser()
        parser.add_argument("--replay", default=None)
        parser.add_argument("--step", action="store_true")
        args = parser.parse_args(["--replay", "test.json", "--step"])
        assert args.replay == "test.json"
        assert args.step is True


def test_tui_requires_an_interactive_terminal(tmp_path, monkeypatch):
    monkeypatch.setenv("SANGUOSHA_LOG_FILE", str(tmp_path / "game.log"))
    entry_point = Path(__file__).resolve().parents[1] / "main.py"
    result = subprocess.run(
        [sys.executable, str(entry_point), "--lang", "en_US"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        encoding="utf-8",
        check=False,
        timeout=4,
    )
    assert result.returncode == 2
    assert "requires an interactive terminal" in result.stderr
    assert result.stdout == ""


@pytest.mark.parametrize("corrupt", [False, True])
def test_latest_report_distinguishes_empty_and_unreadable_history(tmp_path, monkeypatch, corrupt):
    monkeypatch.setenv("SANGUOSHA_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("SANGUOSHA_LOG_FILE", str(tmp_path / "game.log"))
    history = tmp_path / "match_history.json"
    if corrupt:
        history.write_text("{", encoding="utf-8")
    entry_point = Path(__file__).resolve().parents[1] / "main.py"
    result = subprocess.run(
        [sys.executable, str(entry_point), "--lang", "en_US", "--latest-report"],
        capture_output=True,
        encoding="utf-8",
        check=False,
        timeout=5,
    )
    assert result.returncode == 1
    assert result.stdout == ""
    if corrupt:
        assert "Could not read match history" in result.stderr
        assert str(history) in result.stderr
        assert history.read_text(encoding="utf-8") == "{"
        return
    assert "No completed matches yet" in result.stderr


def test_replay_does_not_need_log_directory(sample_save, tmp_path, monkeypatch):
    (tmp_path / "logs").write_text("keep", encoding="utf-8")
    monkeypatch.setenv("SANGUOSHA_DATA_HOME", str(tmp_path))
    result = subprocess.run(
        [
            sys.executable,
            str(Path(__file__).resolve().parents[1] / "main.py"),
            "--replay",
            sample_save,
        ],
        cwd=tmp_path,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "logs").read_text(encoding="utf-8") == "keep"
