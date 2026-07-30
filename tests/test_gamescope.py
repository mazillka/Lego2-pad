from frickpad.gamescope import gamescope_running


def make_proc(tmp_path, comms):
    for pid, comm in comms.items():
        d = tmp_path / str(pid)
        d.mkdir()
        (d / "comm").write_text(comm + "\n")
    (tmp_path / "not-a-pid").mkdir()


def test_detects_gamescope(tmp_path):
    make_proc(tmp_path, {101: "systemd", 202: "gamescope", 303: "steam"})
    assert gamescope_running(proc_root=str(tmp_path)) is True


def test_no_gamescope(tmp_path):
    make_proc(tmp_path, {101: "systemd", 303: "plasmashell"})
    assert gamescope_running(proc_root=str(tmp_path)) is False


def test_detects_wayland_backend_name(tmp_path):
    make_proc(tmp_path, {101: "systemd", 202: "gamescope-wl"})
    assert gamescope_running(proc_root=str(tmp_path)) is True


def test_ignores_session_wrapper_scripts(tmp_path):
    # comm is truncated to 15 chars: "start-gamescope-session" -> "start-gamescope"
    make_proc(tmp_path, {101: "start-gamescope", 102: "gamescope-sessi"})
    assert gamescope_running(proc_root=str(tmp_path)) is False


def test_survives_vanishing_processes(tmp_path):
    make_proc(tmp_path, {101: "systemd"})
    (tmp_path / "999").mkdir()  # dir without comm file (process died mid-scan)
    assert gamescope_running(proc_root=str(tmp_path)) is False
