from frickpad import evdev
from frickpad.glide import AppConfig, Preset, _rebuild_tracker
from frickpad.tracker import CANCEL, Flick, TouchTracker


def ev(ts, type_, code, value):
    return evdev.InputEvent(ts, type_, code, value)


def swipe(tracker, t0=10.0, n=8, dt=0.005, vx=2000.0, vy=0.0, x0=100, y0=100):
    """Feed a touch-down, n moving frames, then release. Returns feed() result of release."""
    tracker.feed(ev(t0, evdev.EV_KEY, evdev.BTN_TOUCH, 1))
    t = t0
    for i in range(n):
        t = t0 + i * dt
        tracker.feed(ev(t, evdev.EV_ABS, evdev.ABS_MT_POSITION_X, int(x0 + vx * i * dt)))
        tracker.feed(ev(t, evdev.EV_ABS, evdev.ABS_MT_POSITION_Y, int(y0 + vy * i * dt)))
        tracker.feed(ev(t, evdev.EV_SYN, evdev.SYN_REPORT, 0))
    return tracker.feed(ev(t, evdev.EV_KEY, evdev.BTN_TOUCH, 0))


def test_fast_swipe_produces_flick():
    result = swipe(TouchTracker(flick_threshold=500.0), vx=2000.0)
    assert isinstance(result, Flick)
    assert result.vx > 1500.0
    assert abs(result.vy) < 200.0


def test_slow_swipe_produces_no_flick():
    result = swipe(TouchTracker(flick_threshold=500.0), vx=100.0)
    assert not isinstance(result, Flick)  # short still touch may legitimately be a Tap


def test_touch_down_cancels():
    tracker = TouchTracker(flick_threshold=500.0)
    assert tracker.feed(ev(1.0, evdev.EV_KEY, evdev.BTN_TOUCH, 1)) == CANCEL


def test_button_click_cancels():
    tracker = TouchTracker(flick_threshold=500.0)
    assert tracker.feed(ev(1.0, evdev.EV_KEY, evdev.BTN_LEFT, 1)) == CANCEL
    assert tracker.feed(ev(1.0, evdev.EV_KEY, evdev.BTN_LEFT, 0)) is None  # release: no


def test_scroll_cancels():
    tracker = TouchTracker(flick_threshold=500.0)
    assert tracker.feed(ev(1.0, evdev.EV_REL, evdev.REL_WHEEL, -1)) == CANCEL


def test_second_finger_slot_ignored():
    tracker = TouchTracker(flick_threshold=500.0)
    tracker.feed(ev(10.0, evdev.EV_KEY, evdev.BTN_TOUCH, 1))
    for i in range(8):
        t = 10.0 + i * 0.005
        # slot 0 stationary
        tracker.feed(ev(t, evdev.EV_ABS, evdev.ABS_MT_SLOT, 0))
        tracker.feed(ev(t, evdev.EV_ABS, evdev.ABS_MT_POSITION_X, 100))
        tracker.feed(ev(t, evdev.EV_ABS, evdev.ABS_MT_POSITION_Y, 100))
        # slot 1 flying
        tracker.feed(ev(t, evdev.EV_ABS, evdev.ABS_MT_SLOT, 1))
        tracker.feed(ev(t, evdev.EV_ABS, evdev.ABS_MT_POSITION_X, 100 + i * 50))
        tracker.feed(ev(t, evdev.EV_SYN, evdev.SYN_REPORT, 0))
    result = tracker.feed(ev(10.04, evdev.EV_KEY, evdev.BTN_TOUCH, 0))
    assert not isinstance(result, Flick)  # slot 0 didn't move -> no flick


def test_fallback_to_abs_xy_without_mt():
    tracker = TouchTracker(flick_threshold=500.0)
    tracker.feed(ev(10.0, evdev.EV_KEY, evdev.BTN_TOUCH, 1))
    t = 10.0
    for i in range(8):
        t = 10.0 + i * 0.005
        tracker.feed(ev(t, evdev.EV_ABS, evdev.ABS_X, int(100 + 2000 * i * 0.005)))
        tracker.feed(ev(t, evdev.EV_ABS, evdev.ABS_Y, 100))
        tracker.feed(ev(t, evdev.EV_SYN, evdev.SYN_REPORT, 0))
    result = tracker.feed(ev(t, evdev.EV_KEY, evdev.BTN_TOUCH, 0))
    assert isinstance(result, Flick)


def test_second_swipe_not_polluted_by_first():
    tracker = TouchTracker(flick_threshold=500.0)
    assert isinstance(swipe(tracker, t0=10.0, vx=2000.0), Flick)
    assert not isinstance(swipe(tracker, t0=20.0, vx=100.0), Flick)


def tap(tracker, t0=10.0, duration=0.1, x=500, y=500, wiggle=0):
    """Feed touch-down, a few stationary-ish frames, touch-up. Returns release result."""
    tracker.feed(ev(t0, evdev.EV_KEY, evdev.BTN_TOUCH, 1))
    n = 4
    for i in range(n):
        t = t0 + duration * i / n
        tracker.feed(ev(t, evdev.EV_ABS, evdev.ABS_MT_POSITION_X, x + i * wiggle))
        tracker.feed(ev(t, evdev.EV_ABS, evdev.ABS_MT_POSITION_Y, y))
        tracker.feed(ev(t, evdev.EV_SYN, evdev.SYN_REPORT, 0))
    return tracker.feed(ev(t0 + duration, evdev.EV_KEY, evdev.BTN_TOUCH, 0))


def test_quick_still_touch_is_tap():
    from frickpad.tracker import Tap
    result = tap(TouchTracker(flick_threshold=500.0), duration=0.1)
    assert isinstance(result, Tap)


def test_long_touch_is_not_tap():
    assert tap(TouchTracker(flick_threshold=500.0), duration=0.4) is None


def test_moving_touch_is_not_tap():
    # displacement 4*40=120 units > default tap_max_distance
    assert tap(TouchTracker(flick_threshold=99999.0), duration=0.1, wiggle=40) is None


def test_fast_swipe_still_wins_over_tap():
    result = swipe(TouchTracker(flick_threshold=500.0), n=8, dt=0.005, vx=3000.0)
    assert isinstance(result, Flick)


def test_stale_coordinates_from_prior_gesture_do_not_leak_into_next_first_sample():
    """WR-04 regression: _x/_y must be reset on BTN_TOUCH down. Without the
    reset, a new gesture's first SYN_REPORT arriving before its own
    ABS_MT_POSITION_X/Y update would seed _first_sample from the *previous*
    gesture's leftover position, inflating displacement and turning a
    legitimate stationary tap into a dropped (non-)click."""
    from frickpad.tracker import Tap
    tracker = TouchTracker(flick_threshold=99999.0)
    # First gesture ends at (100, 100), leaving _x/_y at that position.
    tracker.feed(ev(1.0, evdev.EV_KEY, evdev.BTN_TOUCH, 1))
    tracker.feed(ev(1.0, evdev.EV_ABS, evdev.ABS_MT_POSITION_X, 100))
    tracker.feed(ev(1.0, evdev.EV_ABS, evdev.ABS_MT_POSITION_Y, 100))
    tracker.feed(ev(1.0, evdev.EV_SYN, evdev.SYN_REPORT, 0))
    tracker.feed(ev(1.02, evdev.EV_KEY, evdev.BTN_TOUCH, 0))

    # Second gesture starts far away at (500, 500), but its first
    # SYN_REPORT arrives before any ABS_MT_POSITION_X/Y update for the new
    # contact -- a plausible driver quirk.
    tracker.feed(ev(2.0, evdev.EV_KEY, evdev.BTN_TOUCH, 1))
    tracker.feed(ev(2.0, evdev.EV_SYN, evdev.SYN_REPORT, 0))  # no ABS yet
    tracker.feed(ev(2.01, evdev.EV_ABS, evdev.ABS_MT_POSITION_X, 500))
    tracker.feed(ev(2.01, evdev.EV_ABS, evdev.ABS_MT_POSITION_Y, 500))
    tracker.feed(ev(2.01, evdev.EV_SYN, evdev.SYN_REPORT, 0))
    result = tracker.feed(ev(2.05, evdev.EV_KEY, evdev.BTN_TOUCH, 0))
    assert isinstance(result, Tap)


def test_tap_with_no_position_frames():
    from frickpad.tracker import Tap
    tracker = TouchTracker(flick_threshold=500.0)
    tracker.feed(ev(10.0, evdev.EV_KEY, evdev.BTN_TOUCH, 1))
    result = tracker.feed(ev(10.05, evdev.EV_KEY, evdev.BTN_TOUCH, 0))
    assert isinstance(result, Tap)  # touch too light to report position still taps


# --- is_touching -------------------------------------------------------

def test_is_touching_false_on_fresh_tracker():
    assert TouchTracker(flick_threshold=500.0).is_touching is False


def test_is_touching_tracks_the_gesture():
    tracker = TouchTracker(flick_threshold=500.0)
    tracker.feed(ev(1.0, evdev.EV_KEY, evdev.BTN_TOUCH, 1))
    assert tracker.is_touching is True
    tracker.feed(ev(1.1, evdev.EV_KEY, evdev.BTN_TOUCH, 0))
    assert tracker.is_touching is False


# --- _rebuild_tracker (glide.py's idle-gated rebuild decision) ---------

def _snapshot(flick_threshold=500.0, tap_max_duration=0.18, tap_max_distance=30.0):
    """Build a (cfg, preset) pair shaped like ConfigHolder.snapshot()'s
    return value, without needing a real config file or holder."""
    cfg = AppConfig(tap_max_duration=tap_max_duration, tap_max_distance=tap_max_distance)
    preset = Preset(flick_threshold=flick_threshold)
    return cfg, preset


def test_rebuild_tracker_skipped_while_touching():
    tracker = TouchTracker(flick_threshold=500.0)
    tracker.feed(ev(1.0, evdev.EV_KEY, evdev.BTN_TOUCH, 1))
    result = _rebuild_tracker(tracker, _snapshot(flick_threshold=999.0))
    assert result is tracker  # gesture in progress -- untouched even though threshold changed


def test_rebuild_tracker_performed_once_touch_has_ended():
    tracker = TouchTracker(flick_threshold=500.0)
    tracker.feed(ev(1.0, evdev.EV_KEY, evdev.BTN_TOUCH, 1))
    tracker.feed(ev(1.1, evdev.EV_KEY, evdev.BTN_TOUCH, 0))
    result = _rebuild_tracker(tracker, _snapshot(flick_threshold=999.0))
    assert result is not tracker
    assert result.flick_threshold == 999.0


def test_rebuild_tracker_replaces_when_idle_and_threshold_changed():
    tracker = TouchTracker(flick_threshold=500.0)
    result = _rebuild_tracker(tracker, _snapshot(flick_threshold=999.0))
    assert result is not tracker
    assert result.flick_threshold == 999.0


def test_rebuild_tracker_carries_tap_params_from_the_same_snapshot():
    tracker = TouchTracker(flick_threshold=500.0)
    result = _rebuild_tracker(
        tracker, _snapshot(flick_threshold=999.0, tap_max_duration=0.3, tap_max_distance=50.0))
    assert result.tap_max_duration == 0.3
    assert result.tap_max_distance == 50.0


def test_rebuild_tracker_noop_when_nothing_changed():
    tracker = TouchTracker(flick_threshold=500.0)
    result = _rebuild_tracker(tracker, _snapshot(flick_threshold=500.0))
    assert result is tracker  # unchanged config causes no churn
