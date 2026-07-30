import struct

from frickpad import evdev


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
