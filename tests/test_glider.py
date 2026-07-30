"""Tests for Glider thread concurrency and cancel/replace logic."""
import threading
import time

import pytest

from frickpad.glide import AppConfig, ConfigHolder, Glider, Preset
from frickpad.tracker import Flick


def make_holder(*, friction, tick, stop_speed, max_speed, speed_scale) -> ConfigHolder:
    """Wrap a single custom1 Preset + matching AppConfig.tick in a ConfigHolder."""
    preset = Preset(
        friction=friction,
        stop_speed=stop_speed,
        max_speed=max_speed,
        speed_scale=speed_scale,
        curve=1.0,
    )
    cfg = AppConfig(active_preset="custom1", presets={"custom1": preset}, tick=tick)
    return ConfigHolder(cfg)


class FakeMouse:
    """Test double for VirtualMouse: records moves without I/O."""

    def __init__(self):
        self.moves = []
        self.lock = threading.Lock()

    def move(self, dx: int, dy: int) -> None:
        with self.lock:
            self.moves.append((dx, dy))

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


class FailingMouse(FakeMouse):
    """Test double whose move() raises OSError, simulating a lost uinput node."""

    def move(self, dx: int, dy: int) -> None:
        super().move(dx, dy)
        raise OSError("No such device")


def test_glider_cancel_on_exhaustion_does_not_clobber_new_glide():
    """Natural exhaustion should not clobber a concurrently-started new glide."""
    mouse = FakeMouse()
    holder = make_holder(
        friction=0.0,      # No friction for predictable distance
        tick=0.001,        # Fast ticks for test speed
        stop_speed=1.0,
        max_speed=1000.0,
        speed_scale=1.0,
    )

    glider = Glider(mouse, holder)
    glider.start()

    # Start first glide with small velocity
    glider.start_glide(Flick(vx=10.0, vy=0.0))
    time.sleep(0.05)  # Let first glide play

    # Check that moves were recorded
    with mouse.lock:
        first_move_count = len(mouse.moves)
    assert first_move_count > 0, "First glide should have produced moves"

    # While first glide is finishing, start a second glide
    glider.start_glide(Flick(vx=20.0, vy=0.0))
    time.sleep(0.05)  # Let second glide play

    # Check that second glide moves were recorded (not clobbered)
    with mouse.lock:
        total_moves = len(mouse.moves)
    assert total_moves > first_move_count, "Second glide should produce additional moves"


def test_glider_explicit_cancel_is_prompt():
    """Explicit cancel should not emit extra moves after cancellation."""
    mouse = FakeMouse()
    holder = make_holder(
        friction=0.0,
        tick=0.001,
        stop_speed=1.0,
        max_speed=8000.0,  # High speed to make timing clear
        speed_scale=1.0,
    )

    glider = Glider(mouse, holder)
    glider.start()

    # Start a glide with moderate velocity
    glider.start_glide(Flick(vx=100.0, vy=0.0))
    time.sleep(0.01)  # Let glide start

    # Record moves before cancel
    with mouse.lock:
        moves_before = len(mouse.moves)

    # Cancel the glide
    glider.cancel()
    time.sleep(0.02)  # Wait to see if extra moves come

    # Record moves after cancel
    with mouse.lock:
        moves_after = len(mouse.moves)

    # The difference should be small (at most 1-2 ticks of residual moves)
    # With the fix, this should be very close or 0
    extra_moves = moves_after - moves_before
    assert extra_moves <= 2, (
        f"Cancel should be prompt, but {extra_moves} extra moves were emitted "
        f"after cancellation"
    )


def test_glider_replace_glide_mid_flight():
    """Replacing an active glide mid-flight should work correctly."""
    mouse = FakeMouse()
    holder = make_holder(
        friction=0.0,
        tick=0.001,
        stop_speed=1.0,
        max_speed=1000.0,
        speed_scale=1.0,
    )

    glider = Glider(mouse, holder)
    glider.start()

    # Start first glide
    glider.start_glide(Flick(vx=50.0, vy=0.0))
    time.sleep(0.01)

    # Record moves from first glide
    with mouse.lock:
        moves_phase_1 = len(mouse.moves)

    # Immediately replace with different velocity
    glider.start_glide(Flick(vx=100.0, vy=0.0))
    time.sleep(0.01)

    # Record total moves
    with mouse.lock:
        total_moves = len(mouse.moves)

    # Should have moves from both phases
    assert total_moves > moves_phase_1, "Replacement glide should produce additional moves"

    # Verify no crash or deadlock
    glider.cancel()
    time.sleep(0.01)
    assert True, "No deadlock occurred"


def test_glider_survives_oserror_from_mouse_move():
    """An OSError from mouse.move() must not silently kill the glider thread."""
    mouse = FailingMouse()
    holder = make_holder(
        friction=0.0,
        tick=0.001,
        stop_speed=1.0,
        max_speed=1000.0,
        speed_scale=1.0,
    )

    glider = Glider(mouse, holder)
    glider.start()

    glider.start_glide(Flick(vx=50.0, vy=0.0))
    time.sleep(0.05)

    # The move() call raised, but the thread must still be alive and
    # responsive to further work (not silently dead).
    assert glider.is_alive(), "Glider thread must survive an OSError from move()"

    with mouse.lock:
        assert len(mouse.moves) >= 1, "The failing move should still have been attempted"

    # Thread should still accept and play a subsequent glide on a healthy mouse.
    mouse.move = FakeMouse.move.__get__(mouse, FakeMouse)
    glider.start_glide(Flick(vx=50.0, vy=0.0))
    time.sleep(0.05)
    assert glider.is_alive(), "Glider thread must remain alive for subsequent glides"
