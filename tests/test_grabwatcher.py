"""GrabWatcher: toggles EVIOCGRAB based on gamescope_running() AND the live
grab_in_gamescope config value (WR-02) -- a SIGHUP reload that flips the
setting must take effect on the next poll without a daemon restart.

Drives the watcher through its injected probe and the extracted
_poll_once() rather than starting the thread and sleeping at the real
2.0s POLL cadence -- that would be slow and flaky.
"""
from frickpad.glide import AppConfig, ConfigHolder, GrabWatcher


class FakeFcntl:
    """Records ioctl calls instead of touching a real fd."""

    def __init__(self):
        self.calls = []

    def ioctl(self, fd, request, arg):
        self.calls.append((fd, request, arg))


def make_holder(grab_in_gamescope):
    return ConfigHolder(AppConfig(grab_in_gamescope=grab_in_gamescope))


def test_grab_not_acquired_when_grab_in_gamescope_false_even_in_gamescope(monkeypatch):
    fake = FakeFcntl()
    monkeypatch.setattr("frickpad.glide.fcntl", fake)
    holder = make_holder(grab_in_gamescope=False)
    watcher = GrabWatcher(holder, probe=lambda: True)
    watcher.set_fd(99)
    watcher._poll_once()
    assert fake.calls == []  # never grabbed: setting is off


def test_grab_acquired_when_enabled_and_gamescope_running(monkeypatch):
    fake = FakeFcntl()
    monkeypatch.setattr("frickpad.glide.fcntl", fake)
    holder = make_holder(grab_in_gamescope=True)
    watcher = GrabWatcher(holder, probe=lambda: True)
    watcher.set_fd(99)
    watcher._poll_once()
    assert len(fake.calls) == 1
    assert fake.calls[0][2] == 1  # grab


def test_reload_disabling_setting_releases_grab_without_restart(monkeypatch):
    """The heart of WR-02: a SIGHUP that flips grab_in_gamescope to False
    takes effect on the watcher's next poll, no daemon restart needed."""
    fake = FakeFcntl()
    monkeypatch.setattr("frickpad.glide.fcntl", fake)
    holder = make_holder(grab_in_gamescope=True)
    watcher = GrabWatcher(holder, probe=lambda: True)
    watcher.set_fd(99)
    watcher._poll_once()
    assert fake.calls[-1][2] == 1  # grabbed

    holder.set(AppConfig(grab_in_gamescope=False))  # simulates SIGHUP reload
    watcher._poll_once()
    assert fake.calls[-1][2] == 0  # released, same running process


def test_reload_enabling_setting_acquires_grab_without_restart(monkeypatch):
    fake = FakeFcntl()
    monkeypatch.setattr("frickpad.glide.fcntl", fake)
    holder = make_holder(grab_in_gamescope=False)
    watcher = GrabWatcher(holder, probe=lambda: True)
    watcher.set_fd(99)
    watcher._poll_once()
    assert fake.calls == []

    holder.set(AppConfig(grab_in_gamescope=True))  # simulates SIGHUP reload
    watcher._poll_once()
    assert fake.calls[-1][2] == 1


def test_no_fd_yet_no_ioctl_attempted(monkeypatch):
    fake = FakeFcntl()
    monkeypatch.setattr("frickpad.glide.fcntl", fake)
    holder = make_holder(grab_in_gamescope=True)
    watcher = GrabWatcher(holder, probe=lambda: True)
    watcher._poll_once()  # no set_fd() call yet
    assert fake.calls == []
