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
    curve: float,
    stop_speed: float,
    max_speed: float,
    tick: float,
) -> Iterator[tuple[int, int]]:
    """Emit (dx, dy) pixel deltas for a decaying glide.

    `curve` blends two velocity(t) shapes that both integrate to the same
    total distance v0/friction: curve=0 is a linear ramp to zero over
    T_lin = 2/friction ("steady"); curve=1 is today's exp(-friction*t)
    decay ("front-loaded"). Evaluated from absolute elapsed time each tick
    (not compounded per-tick) because only the exponential component is
    self-similar under repeated multiplication.
    """
    speed = math.hypot(vx, vy)
    if speed < stop_speed or speed == 0.0:
        return
    if speed > max_speed:
        scale = max_speed / speed
        vx, vy = vx * scale, vy * scale
        speed = max_speed
    t_lin = 2.0 / friction if friction > 0 else math.inf
    carry_x = carry_y = 0.0
    for i in range(MAX_TICKS):
        t = i * tick
        f_exp = math.exp(-friction * t)
        f_lin = max(0.0, 1.0 - t / t_lin)
        factor = (1.0 - curve) * f_lin + curve * f_exp
        cur_vx, cur_vy = vx * factor, vy * factor
        if math.hypot(cur_vx, cur_vy) < stop_speed:
            return
        carry_x += cur_vx * tick
        carry_y += cur_vy * tick
        dx, dy = int(carry_x), int(carry_y)
        carry_x -= dx
        carry_y -= dy
        yield (dx, dy)
