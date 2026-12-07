"""Two actual clients exercising a LAN game over loopback."""

import asyncio
import os
import shutil
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from game.card import CardName
from game.engine import GameEngine
from net.client import GameClient
from net.protocol import MsgType, RoomState, ServerMsg
from net.server import GameServer

ROOT = Path(__file__).resolve().parents[1]


@asynccontextmanager
async def running_server(arguments, env):
    server = await asyncio.create_subprocess_exec(
        sys.executable, *arguments, "--lan-preview",
        cwd=ROOT, env=env, stderr=asyncio.subprocess.PIPE,
    )
    try:
        async def wait_until_listening():
            while line := await server.stderr.readline():
                if "三国杀服务端启动" in line.decode("utf-8"):
                    return
            pytest.fail("server exited before listening")

        await asyncio.wait_for(wait_until_listening(), timeout=10)
        yield
    finally:
        if server.returncode is None:
            server.terminate()
        await asyncio.wait_for(server.wait(), timeout=5)


@pytest.fixture
def cli_env(tmp_path, unused_tcp_port):
    env = {key: value for key, value in os.environ.items() if not key.startswith("SANGUOSHA_")}
    return {
        **env,
        "PYTHONIOENCODING": "utf-8",
        "NO_PROXY": "127.0.0.1,localhost",
        "no_proxy": "127.0.0.1,localhost",
        "SANGUOSHA_LOG_FILE": str(tmp_path / "game.log"),
        "SANGUOSHA_WS_PORT": str(unused_tcp_port),
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("arguments", "limit", "close_code"),
    [
        (("-m", "main", "--server"), "SANGUOSHA_WS_MAX_CONN", 1013),
        (("-m", "net.server"), "SANGUOSHA_WS_MAX_CONN_PER_IP", 1008),
    ],
)
async def test_server_cli_enforces_configured_connection_limit(arguments, limit, close_code, cli_env):
    cli_env[limit] = "1"
    cli_env["SANGUOSHA_LOG_LEVEL"] = "DEBUG"
    uri = f"ws://127.0.0.1:{cli_env['SANGUOSHA_WS_PORT']}"
    async with running_server(arguments, cli_env), connect(uri) as allowed:
        welcome = ServerMsg.from_json(await asyncio.wait_for(allowed.recv(), timeout=5))
        assert welcome.type == MsgType.HEARTBEAT_ACK
        async with connect(uri) as rejected:
            with pytest.raises(ConnectionClosed) as closed:
                await asyncio.wait_for(rejected.recv(), timeout=5)
        assert closed.value.rcvd.code == close_code
    if welcome.data["token"] in Path(cli_env["SANGUOSHA_LOG_FILE"]).read_text(encoding="utf-8"):
        pytest.fail("A reconnect token appeared in the server debug log", pytrace=False)


@pytest.mark.asyncio
async def test_client_cli_verifies_wss_trust_and_hostname(tmp_path, cli_env):
    openssl = shutil.which("openssl")
    if openssl is None:
        pytest.skip("requires openssl to create a short-lived local certificate")
    cert = tmp_path / "server.pem"
    key = tmp_path / "server-key.pem"
    subprocess.run(
        [
            openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
            "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1",
            "-keyout", str(key), "-out", str(cert),
        ],
        capture_output=True, check=True, timeout=10,
    )
    cli_env.update(SANGUOSHA_WS_SSL_CERT=str(cert), SANGUOSHA_WS_SSL_KEY=str(key))
    async with running_server(("-m", "main", "--server"), cli_env):
        for host, trusted_cert, expected_code in (
            ("127.0.0.1", str(cert), 0),
            ("127.0.0.1", str(tmp_path / "missing-ca.pem"), 1),
            ("localhost", str(cert), 1),
        ):
            uri = f"wss://{host}:{cli_env['SANGUOSHA_WS_PORT']}"
            client = await asyncio.create_subprocess_exec(
                sys.executable, "-m", "main", "--connect", uri,
                cwd=ROOT, env={**cli_env, "SSL_CERT_FILE": trusted_cert, "SSL_CERT_DIR": str(tmp_path)},
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            assert client.stdin is not None and client.stdout is not None
            stage = "handshake"
            try:
                if expected_code == 0:
                    prompt = await asyncio.wait_for(client.stdout.readline(), timeout=15)
                    assert prompt.startswith(b"create ["), prompt
                    stage = "quit"
                    client.stdin.write(b"quit\n")
                    await client.stdin.drain()
                    await asyncio.wait_for(client.wait(), timeout=15)
                else:
                    _, stderr = await asyncio.wait_for(client.communicate(), timeout=15)
                    assert "TLS 证书" in stderr.decode("utf-8")
                assert client.returncode == expected_code
            except asyncio.TimeoutError:
                log = Path(cli_env["SANGUOSHA_LOG_FILE"]).read_text(encoding="utf-8")
                pytest.fail(f"TLS client timed out during {stage} for {uri}\n{log[-2000:]}")
            finally:
                if client.returncode is None:
                    client.kill()
                    await client.wait()
                client.stdin.close()


def test_server_cli_rejects_incomplete_tls_configuration(cli_env):
    result = subprocess.run(
        [sys.executable, "-m", "main", "--server", "--lan-preview"],
        cwd=ROOT, env={**cli_env, "SANGUOSHA_WS_SSL_CERT": "unused.pem"},
        capture_output=True, text=True, encoding="utf-8", timeout=10,
    )
    assert result.returncode == 1
    assert "请同时配置 SANGUOSHA_WS_SSL_CERT 和 SANGUOSHA_WS_SSL_KEY" in result.stderr


@pytest.mark.asyncio
async def test_two_lan_players_finish_and_can_restore_their_prompt(monkeypatch):
    start_game = GameEngine.start_game

    def start_with_reproducible_hand(engine):
        start_game(engine)
        player = engine.current_player
        opponent = next(p for p in engine.players if p is not player)
        for seat, names in (
            (player, [CardName.WUZHONG, CardName.SHA]),
            (opponent, [CardName.SHAN]),
        ):
            engine.deck.discard(seat.hand[:])
            seat.hand.clear()
            for name in names:
                card = next(c for c in engine.deck.draw_pile if c.name == name)
                engine.deck.draw_pile.remove(card)
                seat.hand.append(card)
        opponent.hp = 1
        # Cover two turn draws, Yingzi's extra draw, and two Wuzhong draws.
        safe_draws = [card for card in engine.deck.draw_pile if card.name == CardName.SHAN][:5]
        for card in safe_draws:
            engine.deck.draw_pile.remove(card)
        engine.deck.draw_pile.extend(safe_draws)

    monkeypatch.setattr(GameEngine, "start_game", start_with_reproducible_hand)
    server = GameServer(host="127.0.0.1", port=0, lan_preview=True)
    listening = asyncio.create_task(server.start())
    first, second = GameClient(), GameClient()
    clients = (first, second)
    events = asyncio.Queue()
    tasks = []
    for client in clients:
        client.reconnect_delay = 0.05
        for kind in (
            MsgType.HEARTBEAT_ACK,
            MsgType.ROOM_CREATED,
            MsgType.ROOM_JOINED,
            MsgType.GAME_REQUEST,
            MsgType.GAME_STATE,
            MsgType.GAME_OVER,
            MsgType.ERROR,
        ):
            client.on(kind, lambda msg, client=client: events.put_nowait((client, msg)))

    async def receive(kind, sender=None, request_type=None):
        async def matching():
            while True:
                client, message = await events.get()
                if message.type == MsgType.ERROR:
                    pytest.fail(message.data["message"])
                if (
                    message.type == kind
                    and (sender is None or client is sender)
                    and (request_type is None or message.data["request_type"] == request_type)
                ):
                    return client, message.data

        return await asyncio.wait_for(matching(), 5)

    try:

        async def wait_until_listening():
            while not server.port:
                await asyncio.sleep(0.01)

        await asyncio.wait_for(wait_until_listening(), 5)
        for client in clients:
            client.server_url = f"ws://127.0.0.1:{server.port}"
            tasks.append(asyncio.create_task(client.run()))
            await receive(MsgType.HEARTBEAT_ACK, client)

        await first.create_room("甲", max_players=2, ai_fill=False)
        _, created = await receive(MsgType.ROOM_CREATED, first)
        room_id = created["room_id"]
        await second.join_room("乙", room_id)
        await receive(MsgType.ROOM_JOINED, second)
        for client in clients:
            await client.set_ready()
        room = server.rooms[room_id]

        async def wait_until_ready():
            while not all(player.ready for player in room.players.values()):
                await asyncio.sleep(0.01)

        await asyncio.wait_for(wait_until_ready(), 5)
        await first.start_game()

        for _ in clients:
            client, request = await receive(MsgType.GAME_REQUEST, request_type="choose_hero")
            await client.choose_hero(request["options"]["heroes"][0]["id"])

        _, first_view = await receive(MsgType.GAME_STATE, first)
        _, second_view = await receive(MsgType.GAME_STATE, second)
        assert first_view["seat_id"] != second_view["seat_id"]
        for view in (first_view, second_view):
            assert "seed" not in view
            assert all("hand" not in seat for seat in view["players"])
            assert all(seat["identity"] in {"lord", None} for seat in view["players"])
        actor, play = await receive(MsgType.GAME_REQUEST, request_type="play")
        defender = second if actor is first else first
        defender_view = second_view if defender is second else first_view
        original_id, original_token = actor.player_id, actor.auth_token

        # Simulate losing the transport while the player is choosing a card.
        await actor._ws.close()
        _, joined = await receive(MsgType.ROOM_JOINED, actor)
        assert joined["resumed"]
        assert actor.player_id == original_id
        assert actor.auth_token != original_token
        _, restored = await receive(MsgType.GAME_STATE, actor)
        assert restored["seat_id"] != defender_view["seat_id"]
        _, restored_prompt = await receive(MsgType.GAME_REQUEST, actor, "play")
        assert restored_prompt == play

        wuzhong = next(c for c in play["options"]["cards"] if c["name"] == CardName.WUZHONG)
        await actor.play_card(wuzhong["id"])
        _, play = await receive(MsgType.GAME_REQUEST, actor, "play")
        assert all(c["name"] != CardName.WUZHONG for c in play["options"]["cards"])
        sha = next(c for c in play["options"]["cards"] if c["name"] == CardName.SHA)
        await actor.play_card(sha["id"], [defender_view["seat_id"]])
        await receive(MsgType.GAME_REQUEST, defender, "play_shan")
        await defender.respond("play_shan", False)

        _, result = await receive(MsgType.GAME_OVER, request_type=None)
        assert result["winner"] == "lord"
        assert result["reason"] == "complete"
        assert room.state == RoomState.FINISHED
        assert room.task is None
        assert room.pending is None
    finally:
        await asyncio.gather(*(client.disconnect() for client in clients))
        await asyncio.gather(*tasks)
        server.stop()
        await asyncio.wait_for(listening, 5)


def test_lan_skill_uses_selected_hand_position_and_rejects_partial_targets():
    from dataclasses import replace

    from game.actions import UseSkillAction
    from game.enums import GamePhase
    from net.match import LanMatch

    replies = iter([
        {"action_type": "use_skill", "skill_id": "rende", "target_ids": [1], "card_ids": [1]},
        {"action_type": "end_turn"},
    ])
    match = LanMatch({10: "甲", 11: "乙"}, 2, lambda *_: next(replies), lambda _: None, lambda: False)
    engine = match.engine
    player, recipient = engine.players
    engine.choose_heroes({player.id: "liubei", recipient.id: "sunquan"})
    engine.start_game()
    engine.current_player_index = 0
    engine.phase = GamePhase.PLAY
    first = engine.deck.draw(1)[0]
    second = replace(first)
    player.hand[:] = [first, second]
    for target_ids, card_ids in [([1, 99], [id(second)]), ([1], [id(second), -1])]:
        assert not engine.execute_action(
            UseSkillAction(player.id, skill_id="rende", target_ids=target_ids, card_ids=card_ids)
        )
    assert not engine.action_log
    match._play(player)
    assert player.hand[0] is first
    assert recipient.hand[-1] is second
    assert engine.action_log[0]["data"] == {
        "type": "USE_SKILL", "skill_id": "rende", "target_ids": [1], "card_ids": [second.id]
    }
