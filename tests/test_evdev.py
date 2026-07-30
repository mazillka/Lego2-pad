import struct

from ggglide import evdev


def make_raw(ts, type_, code, value):
    sec = int(ts)
    usec = int(round((ts - sec) * 1_000_000))
    return struct.pack(evdev.EVENT_FORMAT, sec, usec, type_, code, value)


def test_parse_single_event():
    raw = make_raw(12.5, evdev.EV_KEY, evdev.BTN_TOUCH, 1)
    events = evdev.parse_events(raw)
    assert len(events) == 1
    ev = events[0]
    assert ev.ts == 12.5
    assert ev.type == evdev.EV_KEY
    assert ev.code == evdev.BTN_TOUCH
    assert ev.value == 1


def test_parse_multiple_and_ignores_trailing_partial():
    raw = make_raw(1.0, evdev.EV_ABS, evdev.ABS_MT_POSITION_X, 500)
    raw += make_raw(1.0, evdev.EV_SYN, evdev.SYN_REPORT, 0)
    raw += b"\x00" * 10  # partial record
    events = evdev.parse_events(raw)
    assert [e.code for e in events] == [evdev.ABS_MT_POSITION_X, evdev.SYN_REPORT]


def test_pack_roundtrip():
    raw = evdev.pack_event(3.25, evdev.EV_REL, evdev.REL_X, -7)
    ev = evdev.parse_events(raw)[0]
    assert (ev.ts, ev.type, ev.code, ev.value) == (3.25, evdev.EV_REL, evdev.REL_X, -7)


def test_negative_value_roundtrip():
    raw = evdev.pack_event(0.0, evdev.EV_REL, evdev.REL_Y, -32768)
    assert evdev.parse_events(raw)[0].value == -32768
