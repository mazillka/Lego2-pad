"""Pure math for flick detection and glide decay. No I/O."""
from __future__ import annotations

import math
from typing import Iterator, Sequence

MAX_TICKS = 2000
MIN_SPAN = 0.005  # seconds; below this, velocity is noise


def flick_velocity(
    samples: Sequence[tuple[float, float, float]], window: float = 0.04
) -> tuple[float, float]:
    if len(samples) < 2:
        return (0.0, 0.0)
    t_last = samples[-1][0]
    recent = [s for s in samples if t_last - s[0] <= window]
    if len(recent) < 2:
        return (0.0, 0.0)
    ts = [s[0] for s in recent]
    if max(ts) - min(ts) < MIN_SPAN:
        return (0.0, 0.0)
    n = len(recent)
    mean_t = sum(ts) / n
    denom = sum((t - mean_t) ** 2 for t in ts)
    if denom == 0.0:
        return (0.0, 0.0)
    mean_x = sum(s[1] for s in recent) / n
    mean_y = sum(s[2] for s in recent) / n
    vx = sum((s[0] - mean_t) * (s[1] - mean_x) for s in recent) / denom
    vy = sum((s[0] - mean_t) * (s[2] - mean_y) for s in recent) / denom
    return (vx, vy)


def glide_steps(
    vx: float,
    vy: float,
    *,
    friction: float,
    stop_speed: float,
    max_speed: float,
    tick: float,
) -> Iterator[tuple[int, int]]:
    speed = math.hypot(vx, vy)
    if speed < stop_speed or speed == 0.0:
        return
    if speed > max_speed:
        scale = max_speed / speed
        vx, vy = vx * scale, vy * scale
        speed = max_speed
    decay = math.exp(-friction * tick)
    carry_x = carry_y = 0.0
    for _ in range(MAX_TICKS):
        if math.hypot(vx, vy) < stop_speed:
            return
        carry_x += vx * tick
        carry_y += vy * tick
        dx, dy = int(carry_x), int(carry_y)
        carry_x -= dx
        carry_y -= dy
        yield (dx, dy)
        vx *= decay
        vy *= decay
