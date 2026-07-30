import struct

import pytest

from frickpad import evdev
from frickpad.glide import AppConfig, find_touchpad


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


def test_ioctl_numbers_match_kernel_headers():
    # Known-good values computed from linux/input.h and linux/uinput.h macros
    assert evdev.EVIOCGRAB == 0x40044590
    assert evdev.eviocgname(256) == 0x81004506
    assert evdev.eviocgbit(evdev.EV_KEY, 96) == 0x80604521
    # uinput numbers, used in Task 5
    assert evdev.ioc(evdev.IOC_WRITE, "U", 100, 4) == 0x40045564  # UI_SET_EVBIT
    assert evdev.ioc(0, "U", 1, 0) == 0x00005501  # UI_DEV_CREATE


def test_decode_bits():
    # bit 0 and bit 9 set: bytes 0b00000001, 0b00000010
    assert evdev.decode_bits(bytes([0b00000001, 0b00000010])) == {0, 9}
    assert evdev.decode_bits(b"\x00\x00") == set()


def test_pack_uinput_setup_layout():
    from frickpad.uinput import pack_uinput_setup

    buf = pack_uinput_setup("frickpad virtual mouse")
    assert len(buf) == 92
    bustype, vendor, product, version = struct.unpack_from("<HHHH", buf, 0)
    assert bustype == 0x03
    name = buf[8:88].split(b"\x00", 1)[0].decode()
    assert name == "frickpad virtual mouse"
    assert struct.unpack_from("<I", buf, 88)[0] == 0  # ff_effects_max


def test_deviceinfo_touchpad_classification():
    tp = evdev.DeviceInfo(
        path="/dev/input/event5", name="Touchpad",
        abs_codes={evdev.ABS_MT_POSITION_X, evdev.ABS_MT_POSITION_Y, evdev.ABS_X},
        key_codes={evdev.BTN_TOUCH, evdev.BTN_LEFT},
    )
    mouse = evdev.DeviceInfo(
        path="/dev/input/event6", name="Mouse",
        abs_codes=set(), key_codes={evdev.BTN_LEFT},
    )
    assert tp.is_touchpad
    assert not mouse.is_touchpad


# --- touchpad_preference (D-53): name-based ranking, never a hard gate ---


def test_touchpad_preference_touchpad_name_gets_best_rank():
    assert (evdev.touchpad_preference("Touchpad")
            == evdev.TOUCHPAD_PREFERENCE_BEST)


def test_touchpad_preference_real_legion_go_2_name_gets_best_rank():
    # setup.md section 9: irregular double spacing, leading and interior.
    assert (evdev.touchpad_preference("  Legion Controller  Touchpad")
            == evdev.TOUCHPAD_PREFERENCE_BEST)


@pytest.mark.parametrize("name", ["Touchscreen", "Digitizer", "Stylus"])
def test_touchpad_preference_deprioritized_tokens_get_worst_rank(name):
    assert evdev.touchpad_preference(name) == evdev.TOUCHPAD_PREFERENCE_WORST


def test_touchpad_preference_neutral_name_gets_middle_rank():
    assert (evdev.touchpad_preference("Some Random Controller")
            == evdev.TOUCHPAD_PREFERENCE_NEUTRAL)


def test_touchpad_preference_ranks_strictly_order_worst_neutral_best():
    worst = evdev.touchpad_preference("Touchscreen")
    neutral = evdev.touchpad_preference("Some Random Controller")
    best = evdev.touchpad_preference("Touchpad")
    assert worst > neutral > best


def test_touchpad_preference_case_insensitive():
    assert (evdev.touchpad_preference("TOUCHPAD")
            == evdev.touchpad_preference("touchpad"))
    assert (evdev.touchpad_preference("TOUCHSCREEN")
            == evdev.touchpad_preference("touchscreen"))


# --- find_touchpad (D-53): ranked selection, is_touchpad stays the sole gate ---


def _touchpad_info(path, name):
    return evdev.DeviceInfo(
        path=path, name=name,
        abs_codes={evdev.ABS_MT_POSITION_X, evdev.ABS_MT_POSITION_Y},
        key_codes={evdev.BTN_TOUCH},
    )


def test_find_touchpad_prefers_touchpad_name_over_earlier_touchscreen(monkeypatch):
    touchscreen = _touchpad_info("/dev/input/event2", "Touchscreen")
    touchpad = _touchpad_info("/dev/input/event5", "Touchpad")
    monkeypatch.setattr(evdev, "scan_devices", lambda: [touchscreen, touchpad])
    result = find_touchpad(AppConfig())
    assert result.path == "/dev/input/event5"


def test_find_touchpad_returns_lone_touchscreen_rather_than_none(monkeypatch):
    touchscreen = _touchpad_info("/dev/input/event2", "Touchscreen")
    monkeypatch.setattr(evdev, "scan_devices", lambda: [touchscreen])
    result = find_touchpad(AppConfig())
    assert result is not None
    assert result.path == "/dev/input/event2"


def test_find_touchpad_equal_rank_tie_keeps_first_in_scan_order(monkeypatch):
    first = _touchpad_info("/dev/input/event10", "Generic Controller A")
    second = _touchpad_info("/dev/input/event2", "Generic Controller B")
    monkeypatch.setattr(evdev, "scan_devices", lambda: [first, second])
    result = find_touchpad(AppConfig())
    assert result.path == "/dev/input/event10"


def test_find_touchpad_device_filter_overrides_ranking(monkeypatch):
    touchpad = _touchpad_info("/dev/input/event5", "Touchpad")
    other = _touchpad_info("/dev/input/event6", "Generic Controller")
    monkeypatch.setattr(evdev, "scan_devices", lambda: [touchpad, other])
    result = find_touchpad(AppConfig(device_filter="Generic"))
    assert result.path == "/dev/input/event6"


def test_find_touchpad_device_filter_matching_nothing_returns_none(monkeypatch):
    touchpad = _touchpad_info("/dev/input/event5", "Touchpad")
    monkeypatch.setattr(evdev, "scan_devices", lambda: [touchpad])
    result = find_touchpad(AppConfig(device_filter="Nonexistent"))
    assert result is None


def test_find_touchpad_returns_none_when_no_candidate_passes_is_touchpad(monkeypatch):
    mouse = evdev.DeviceInfo(
        path="/dev/input/event6", name="Mouse",
        abs_codes=set(), key_codes={evdev.BTN_LEFT},
    )
    monkeypatch.setattr(evdev, "scan_devices", lambda: [mouse])
    result = find_touchpad(AppConfig())
    assert result is None
