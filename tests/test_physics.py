import math

import pytest

from frickpad.physics import MAX_TICKS, flick_velocity, glide_steps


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


@pytest.mark.parametrize("curve", [0.0, 0.25, 0.5, 0.75, 1.0])
def test_glide_steps_distance_preserved_across_curve(curve):
    # Same footing as test_glide_steps_total_distance_matches_integral:
    # total distance stays within the same discretisation tolerance at
    # every point on the curve dial, not just the exponential endpoint.
    steps = list(glide_steps(1000.0, 0.0, friction=4.0, curve=curve,
                             stop_speed=10.0, max_speed=99999.0, tick=0.008))
    total_dx = sum(dx for dx, _ in steps)
    assert abs(total_dx - 1000.0 / 4.0) < 15.0  # tolerance: discrete + stop_speed cutoff


def test_glide_steps_linear_curve_terminates_at_ramp_duration():
    # curve=0.0 is a straight ramp to zero at t = 2/friction; it must not
    # trail off past that duration (computed, not hardcoded, so it tracks
    # the tick constant if that ever changes).
    friction = 4.0
    tick = 0.008
    steps = list(glide_steps(1000.0, 0.0, friction=friction, curve=0.0,
                             stop_speed=10.0, max_speed=99999.0, tick=tick))
    max_ticks_expected = math.ceil((2.0 / friction) / tick) + 2
    assert len(steps) <= max_ticks_expected


def test_glide_steps_exponential_tail_outlasts_linear_ramp():
    # curve=1.0's long exponential tail must take strictly more ticks than
    # curve=0.0's steady linear ramp for identical inputs.
    friction = 4.0
    tick = 0.008
    linear = list(glide_steps(1000.0, 0.0, friction=friction, curve=0.0,
                              stop_speed=10.0, max_speed=99999.0, tick=tick))
    exponential = list(glide_steps(1000.0, 0.0, friction=friction, curve=1.0,
                                   stop_speed=10.0, max_speed=99999.0, tick=tick))
    assert len(exponential) > len(linear)


def test_glide_steps_curve_one_is_more_front_loaded_than_curve_zero():
    # "Front-loaded" (curve=1.0) vs "steady" (curve=0.0): the fraction of
    # total distance emitted in each glide's own first quarter of ticks is
    # strictly higher for the exponential shape. Scale-free by construction
    # so it doesn't depend on the two glides having the same tick count.
    friction = 4.0
    tick = 0.008
    linear = list(glide_steps(1000.0, 0.0, friction=friction, curve=0.0,
                              stop_speed=10.0, max_speed=99999.0, tick=tick))
    exponential = list(glide_steps(1000.0, 0.0, friction=friction, curve=1.0,
                                   stop_speed=10.0, max_speed=99999.0, tick=tick))

    def first_quarter_fraction(steps):
        total = sum(abs(dx) for dx, _ in steps)
        quarter_len = max(1, len(steps) // 4)
        first_quarter = sum(abs(dx) for dx, _ in steps[:quarter_len])
        return first_quarter / total if total else 0.0

    assert first_quarter_fraction(exponential) > first_quarter_fraction(linear)


def test_glide_steps_zero_friction_zero_curve_hits_max_ticks():
    # Linear component at friction=0 is defined as constant 1.0 (no decay),
    # matching the exponential component's own friction=0 behaviour --
    # must not divide by zero and must still be bounded by MAX_TICKS.
    steps = list(glide_steps(1000.0, 0.0, friction=0.0, curve=0.0,
                             stop_speed=10.0, max_speed=2000.0, tick=0.008))
    assert len(steps) == MAX_TICKS


@pytest.mark.parametrize("curve", [0.0, 0.25, 0.5, 0.75, 1.0])
def test_glide_steps_preserves_direction_at_every_curve(curve):
    # A flick with a negative vy must yield only non-positive dy values,
    # regardless of the decay shape blend.
    steps = list(glide_steps(0.0, -1000.0, friction=4.0, curve=curve,
                             stop_speed=10.0, max_speed=99999.0, tick=0.008))
    assert steps  # sanity: the glide actually produced steps to check
    assert all(dy <= 0 for _, dy in steps)
