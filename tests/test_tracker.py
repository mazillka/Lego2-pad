from ggglide import evdev
from ggglide.tracker import CANCEL, Flick, TouchTracker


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
    assert swipe(TouchTracker(flick_threshold=500.0), vx=100.0) is None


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
    assert result is None  # slot 0 didn't move -> no flick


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
    assert swipe(tracker, t0=20.0, vx=100.0) is None
