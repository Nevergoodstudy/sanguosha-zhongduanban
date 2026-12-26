"""Collect timing measurements for the game.

提供 @timed 装饰器和全局 metrics 收集，
用于识别热路径和性能瓶颈。

用法:
    from tools.profiling import timed, report_metrics, reset_metrics

    @timed
    def expensive_function():
        ...

    # 查看报告
    report = report_metrics()
"""

from __future__ import annotations

import functools
import logging
import time
from collections.abc import Callable
from typing import Any, TypeVar

logger = logging.getLogger("sanguosha.perf")

# 全局 metrics 存储
_metrics: dict[str, list[float]] = {}

F = TypeVar("F", bound=Callable[..., Any])

# 慢调用阈值 (秒)
_SLOW_THRESHOLD: float = 0.1


def timed(func: F) -> F:
    """Record elapsed time for each call to the decorated function.

    超过阈值的调用会记录 WARNING 级别日志。
    """

    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        start = time.perf_counter()
        result = func(*args, **kwargs)
        elapsed = time.perf_counter() - start
        name = f"{func.__module__}.{func.__qualname__}"
        _metrics.setdefault(name, []).append(elapsed)
        if elapsed > _SLOW_THRESHOLD:
            logger.warning("SLOW: %s took %.3fs", name, elapsed)
        return result

    return wrapper  # type: ignore[return-value]


def report_metrics() -> dict[str, dict[str, float]]:
    """Summarize the recorded timings.

    Returns:
        按函数名组织的指标字典，包含 calls, total_ms, avg_ms, max_ms。
    """
    report: dict[str, dict[str, float]] = {}
    for name, times in _metrics.items():
        report[name] = {
            "calls": len(times),
            "total_ms": sum(times) * 1000,
            "avg_ms": (sum(times) / len(times)) * 1000 if times else 0,
            "max_ms": max(times) * 1000 if times else 0,
        }
    return report


def reset_metrics() -> None:
    """Clear all collected measurements."""
    _metrics.clear()


def get_raw_metrics() -> dict[str, list[float]]:
    """Return raw measurements for further analysis."""
    return _metrics


def battle_baseline() -> None:
    """Measure a repeatable set of eight-seat hard AI matches."""
    import json
    import platform
    import tracemalloc

    from game.engine import GameEngine
    from game.skill import SkillSystem

    measurements = []
    logging.disable(logging.CRITICAL)
    for seed in (42, 43, 44, 45, 46):
        tracemalloc.start()
        engine = GameEngine()
        engine.setup_headless_game(8, "hard", seed=seed)
        engine.set_skill_system(SkillSystem(engine))
        started = time.perf_counter()
        result = engine.run_headless_battle(max_rounds=100)
        elapsed = time.perf_counter() - started
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        measurements.append(
            {
                "seed": seed,
                "rounds": result["rounds"],
                "finished": result["finished"],
                "elapsed_ms": round(elapsed * 1000, 1),
                "peak_traced_bytes": peak,
            }
        )
    print(
        json.dumps(
            {
                "os": platform.platform(),
                "python": platform.python_version(),
                "players": 8,
                "difficulty": "hard",
                "matches": measurements,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    battle_baseline()
