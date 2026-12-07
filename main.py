"""三国杀 - 命令行终端版.

主程序入口

使用方法:
    python main.py
    python main.py --server [HOST:PORT]
    python main.py --connect HOST:PORT
    python main.py --connect wss://HOST:PORT
    python main.py --replay FILE

依赖:
    - Python 3.10+
    - rich / textual
"""

import io
import json
import logging
import sys
from pathlib import Path

from logging_config import setup_logging

logger = logging.getLogger(__name__)

# 确保可以导入项目模块
sys.path.insert(0, str(Path(__file__).parent))

# 向后兼容：旧代码可能引用 SanguoshaGame
from game import __version__ as __version__
from game.game_controller import GameController as SanguoshaGame  # noqa: F401


def main() -> None:
    """Run the selected game or command-line mode."""
    import argparse

    # Keep redirected CLI output readable on legacy Windows code pages.
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper) and not stream.isatty():
            stream.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="三国杀 - 命令行终端版 (Textual TUI)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--server",
        nargs="?",
        const="127.0.0.1",
        default=None,
        metavar="HOST[:PORT]",
        help="启动服务端 (默认 127.0.0.1，端口由 SANGUOSHA_WS_PORT 设置，默认 8765)",
    )
    mode.add_argument(
        "--connect",
        default=None,
        metavar="ADDRESS",
        help="连接到服务端 (如 localhost:8765 或 wss://localhost:8765)",
    )
    parser.add_argument("--lan-preview", action="store_true", help="启用局域网对局内测")
    parser.add_argument(
        "--name",
        default=None,
        help="网络对战时的玩家名称",
    )
    parser.add_argument(
        "--lang",
        choices=["zh_CN", "en_US"],
        default="zh_CN",
        help="语言/Language: zh_CN(默认) / en_US",
    )
    mode.add_argument(
        "--replay",
        default=None,
        metavar="FILE",
        help="回放战报、旧存档或压缩回放",
    )
    parser.add_argument(
        "--step",
        action="store_true",
        help="回放时逐步执行",
    )
    mode.add_argument("--latest-report", action="store_true", help="以 JSON 导出最近一局战报")
    checkpoint_options = parser.add_mutually_exclusive_group()
    checkpoint_options.add_argument(
        "--practice-save", type=Path, metavar="FILE", help="练习局每回合保存到指定文件"
    )
    checkpoint_options.add_argument(
        "--resume-practice", type=Path, metavar="FILE", help="从指定文件恢复练习局"
    )
    parser.add_argument("--high-contrast", action="store_true", help="高对比度 / High contrast")
    args = parser.parse_args()

    # 设置语言
    from i18n import set_locale, t

    set_locale(args.lang)

    interactive = not any((args.server is not None, args.connect, args.replay, args.latest_report))
    if interactive:
        # Textual uses stdout on Windows and stderr on Unix.
        terminal = sys.stdout if sys.platform == "win32" else sys.stderr
        if not sys.stdin.isatty() or not terminal.isatty():
            parser.error(t("main.terminal_required"))

    if args.server is None and not args.latest_report:
        setup_logging(enable_console=False)

    if args.latest_report:
        from dataclasses import asdict

        from game.match_history import MatchHistory

        try:
            report = MatchHistory().latest(raise_on_error=True)
        except OSError as error:
            parser.exit(1, f"{t('ui.report.load_failed', error=error)}\n")
        if report is None:
            parser.exit(1, f"{t('ui.report.empty')}\n")
        print(json.dumps({"format": "sanguosha-match", "version": "1.0", **asdict(report)},
                         ensure_ascii=False, indent=2))
        return

    # M4: 服务端模式
    if args.server is not None:
        from net.server import run_server

        host, _, port = args.server.partition(":")
        try:
            listen_port = int(port) if port else None
        except ValueError:
            parser.error("--server 的端口必须是整数")
        run_server(host or "127.0.0.1", listen_port, lan_preview=args.lan_preview)
        return

    # M4: 客户端模式
    if args.connect is not None:
        import asyncio

        from net.client import cli_client_main

        name = args.name or "玩家"
        if not asyncio.run(cli_client_main(args.connect, name)):
            sys.exit(1)
        return

    # 回放模式
    if args.replay is not None:
        import time as _time
        import zlib

        from game.replay import MATCH_REPLAY, ReplayPlayer
        from game.save_system import EnhancedReplay, parse_save_data
        from ui.input_safety import safe_input

        try:
            with open(args.replay, "rb") as source:
                is_gzip = source.read(2) == b"\x1f\x8b"
            compressed_replay = ReplayPlayer(args.replay) if is_gzip else None
            report = replay = None
            if not is_gzip:
                with open(args.replay, encoding="utf-8") as source:
                    data = json.load(source)
                if isinstance(data, dict) and data.get("format") == "sanguosha-match":
                    report = MATCH_REPLAY.validate_python(data, strict=True)
                else:
                    replay = EnhancedReplay(parse_save_data(data))
        except (OSError, EOFError, ValueError, zlib.error) as error:
            message = t("main.error", error=f"{args.replay}: {error}").strip()
            parser.exit(1, f"{message}\n")

        if compressed_replay is not None:
            print(f"\u25b6 回放: {args.replay}")
            while (event := compressed_replay.next_event()) is not None:
                print(f"[{compressed_replay.current_index}/{compressed_replay.total_events}] "
                      f"{event['action']} {event['result']}".rstrip())
                if args.step:
                    safe_input("")
            return

        if report is not None:
            print(f"\u25b6 回放: {args.replay}")
            for event in report["events"]:
                print(f"[{event['turn']} · {event['phase']}] {event['message']}")
                if args.step:
                    safe_input("")
            return
        assert replay is not None
        summary = replay.get_summary()

        print(f"\u25b6 回放: {args.replay}")
        print(
            f"  玩家数: {summary['player_count']}  "
            f"回合数: {summary['round_count']}  "
            f"动作数: {summary['total_steps']}  "
            f"种子: {summary['seed']}"
        )

        while True:
            action = replay.step_forward()
            if action is None:
                break
            step = replay.current_step
            total = replay.total_steps
            a_type = action.get("action_type", "?")
            pid = action.get("player_id", "?")
            detail = action.get("data", {})
            print(f"[{step}/{total}] {a_type} by Player {pid}  {detail}")
            if args.step:
                safe_input("")
            else:
                _time.sleep(replay.delay)

        print(f"\n\u2714 回放完成 ({summary['progress']})")
        return

    # 默认: Textual TUI 模式
    try:
        from ui.textual_ui import SanguoshaApp

        if args.practice_save is not None and args.practice_save.exists():
            parser.error(f"Checkpoint already exists: {args.practice_save}")
        resume_engine = None
        if args.resume_practice is not None:
            from game.practice_checkpoint import load_practice_checkpoint

            try:
                resume_engine = load_practice_checkpoint(args.resume_practice)
                if resume_engine.human_player is None:
                    parser.error("Checkpoint does not contain a human seat")
            except (OSError, ValueError) as error:
                parser.error(str(error))
        app = SanguoshaApp(
            practice_checkpoint=args.practice_save or args.resume_practice,
            resume_engine=resume_engine,
            high_contrast=args.high_contrast,
        )
        app.run()
    except KeyboardInterrupt:
        logger.info("KeyboardInterrupt - exiting")

        print(t("main.interrupted"))
        sys.exit(0)
    except Exception as e:
        logger.exception("Unhandled exception")

        print(t("main.error", error=e))
        import traceback

        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
