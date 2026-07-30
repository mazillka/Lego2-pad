import math

from ggglide.physics import flick_velocity, glide_steps


def linear_samples(vx, vy, n=10, dt=0.005, t0=100.0):
    return [(t0 + i * dt, vx * i * dt, vy * i * dt) for i in range(n)]


def test_flick_velocity_linear_motion():
    vx, vy = flick_velocity(linear_samples(1000.0, -400.0))
    assert math.isclose(vx, 1000.0, rel_tol=1e-6)
    assert math.isclose(vy, -400.0, rel_tol=1e-6)


def test_flick_velocity_uses_only_recent_window():
    # Old samples move fast, recent 40 ms are stationary -> velocity ~ 0
    old = [(100.0 + i * 0.005, 5000.0 * i * 0.005, 0.0) for i in range(5)]
    recent = [(100.2 + i * 0.005, 999.0, 0.0) for i in range(10)]
    vx, vy = flick_velocity(old + recent, window=0.04)
    assert abs(vx) < 1.0 and abs(vy) < 1.0


def test_flick_velocity_too_few_samples():
    assert flick_velocity([(1.0, 10.0, 10.0)]) == (0.0, 0.0)
    assert flick_velocity([]) == (0.0, 0.0)


def test_flick_velocity_zero_time_span():
    samples = [(1.0, 0.0, 0.0), (1.0, 50.0, 50.0)]
    assert flick_velocity(samples) == (0.0, 0.0)


def test_glide_steps_total_distance_matches_integral():
    # Integral of v0*exp(-f*t) dt from 0..inf = v0/f
    steps = list(glide_steps(1000.0, 0.0, friction=4.0, curve=1.0,
                             stop_speed=10.0, max_speed=99999.0, tick=0.008))
    total_dx = sum(dx for dx, _ in steps)
    assert abs(total_dx - 1000.0 / 4.0) < 15.0  # tolerance: discrete + stop_speed cutoff
    assert all(dy == 0 for _, dy in steps)


def test_glide_steps_clamps_to_max_speed():
    fast = list(glide_steps(100000.0, 0.0, friction=4.0, curve=1.0,
                            stop_speed=10.0, max_speed=2000.0, tick=0.008))
    capped = list(glide_steps(2000.0, 0.0, friction=4.0, curve=1.0,
                              stop_speed=10.0, max_speed=2000.0, tick=0.008))
    assert sum(dx for dx, _ in fast) == sum(dx for dx, _ in capped)


def test_glide_steps_below_stop_speed_yields_nothing():
    assert list(glide_steps(5.0, 5.0, friction=4.0, curve=1.0,
                            stop_speed=100.0, max_speed=2000.0, tick=0.008)) == []


def test_glide_steps_terminates_with_zero_friction():
    steps = list(glide_steps(1000.0, 0.0, friction=0.0, curve=1.0,
                             stop_speed=10.0, max_speed=2000.0, tick=0.008))
    assert len(steps) == 2000  # hard cap prevents infinite glide


def test_glide_steps_carries_fractional_remainder():
    # 30 px/s at 8 ms tick = 0.24 px/tick; over many ticks pixels must not be lost
    steps = list(glide_steps(30.0, 0.0, friction=0.0, curve=1.0,
                             stop_speed=1.0, max_speed=2000.0, tick=0.008))
    assert sum(dx for dx, _ in steps) >= 400  # ~0.24*2000=480 minus rounding slack
