# Phase 1: Daemon config foundation - Pattern Map

**Mapped:** 2026-07-30
**Files analyzed:** 6 (all extend existing modules — no new source files this phase)
**Analogs found:** 6 / 6 (self-analogs: each modified file is its own primary pattern source, since this phase's core designs — `ConfigHolder`, `ModeWatcher`, blended `curve` — are novel and have no external precedent per RESEARCH.md)

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|--------------------|------|-----------|-----------------|----------------|
| `src/ggglide/glide.py` (`Config`→`AppConfig`/`Preset`, `ConfigHolder`, SIGHUP handler) | model + config-loader | event-driven (signal) + CRUD (load/validate/migrate) | `src/ggglide/glide.py::Config.load` (self, lines 31-59) | exact — extending in place |
| `src/ggglide/glide.py` (`ModeWatcher` new class) | service (background thread) | event-driven (poll transition) | `src/ggglide/glide.py::GrabWatcher` (lines 124-161) | exact — structural twin, deliberately independent |
| `src/ggglide/glide.py` (`Glider.start_glide` config-fetch change) | service | streaming (tick-based playback) | `src/ggglide/glide.py::Glider` (lines 62-121, self) | exact — in-place modification |
| `src/ggglide/glide.py` (`run_daemon`/`main` — SIGHUP registration, `ModeWatcher` startup, migration-on-load) | controller/bootstrap | event-driven | `src/ggglide/glide.py::run_daemon`/`main` (lines 202-260, self) | exact — in-place modification |
| `src/ggglide/physics.py` (`glide_steps` gains `curve`) | utility (pure compute) | transform | `src/ggglide/physics.py::glide_steps` (lines 35-64, self) | exact — in-place modification |
| `src/ggglide/tracker.py` (`TouchTracker.is_touching` public accessor) | model/state-machine | event-driven | `src/ggglide/tracker.py::TouchTracker` (lines 27-111, self) | exact — additive, in-place |
| `config.example.json` (rewrite to v2 shape) | config | file-I/O | `config.example.json` (self, current v1 content) | exact — content rewrite, same file |
| `device/config.legion-go-2.json` (decide fate: update or annotate) | config | file-I/O | `device/config.legion-go-2.json` (self) | exact — same file |
| `tests/test_config.py` (extend for v2/migration) | test | CRUD | `tests/test_config.py` (self, lines 1-30) | exact |
| `tests/test_physics.py` (extend for `curve`) | test | transform | `tests/test_physics.py` (self, lines 1-67) | exact |
| `tests/test_glide.py` or similar (new: `ConfigHolder`, `ModeWatcher`, SIGHUP) | test | event-driven | `tests/test_glider.py` (self, thread-test pattern, lines 1-177) + `tests/test_gamescope.py` (tmp_path fixture pattern, lines 1-37) | role-match |

**No new source files are needed** — RESEARCH.md's "Recommended Project Structure" is explicit: this phase extends `glide.py`, `physics.py`, `tracker.py` in place; `gamescope.py` is reused unchanged.

## Pattern Assignments

### `src/ggglide/glide.py` — `Config` → `AppConfig`/`Preset` + migration + validation

**Analog:** itself, `Config.load` classmethod (`src/ggglide/glide.py:49-59`)

**Current load/validate pattern to extend** (lines 49-59):
```python
@classmethod
def load(cls, path: str | None) -> "Config":
    if path is None:
        return cls()
    with open(path) as f:
        data = json.load(f)
    known = {f.name for f in dataclasses.fields(cls)}
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"unknown config keys: {sorted(unknown)}")
    return cls(**data)
```
**What to change per D-08/D-09 (and diverge from today's strict-reject-on-unknown-key behavior):**
- Unknown keys become **lenient** (log + ignore) instead of `raise ValueError` — this is a deliberate behavior change from the current test (`tests/test_config.py::test_unknown_key_rejected`), which will need updating/superseding for v2.
- Missing keys already fall through to dataclass defaults via `cls(**data)` — that part of the existing pattern is directly reusable for D-09's "fill from defaults."
- Corrupt JSON / bad preset id / out-of-range values become **strict** (raise), caught by the SIGHUP handler's `try/except`, per D-08.

**Dataclass pattern to mirror for `Preset`/`AppConfig`** (same file, lines 31-47 — the existing `Config` dataclass is the direct style template: plain `@dataclass`, inline comments explaining each field's units/rationale):
```python
@dataclass
class Config:
    flick_threshold: float = 1000.0  # touchpad units/sec
    friction: float = 3.0            # 1/sec
    ...
```
Use this same comment-per-field style for the new `Preset`/`AppConfig` dataclasses (see RESEARCH.md's illustrative shape). Use `@dataclass(frozen=True)` (matching `Flick`/`Tap` in `tracker.py:16-24`) for `Preset`/`AppConfig` since they're swapped wholesale, never mutated in place (RESEARCH.md's lock-free `ConfigHolder` requirement).

**`Flick`/`Tap` frozen-dataclass precedent** (`src/ggglide/tracker.py:16-24`):
```python
@dataclass(frozen=True)
class Flick:
    vx: float
    vy: float

@dataclass(frozen=True)
class Tap:
    """Short, near-stationary touch — a click candidate (no button hardware)."""
```
This is the codebase's existing immutable-value-object convention — copy this shape directly for `Preset`/`AppConfig`.

**Atomic file write pattern:** no existing precedent in this codebase (no prior `os.replace`/`tempfile` usage found) — follow RESEARCH.md's documented `os.replace()`-from-temp-file-in-same-directory pattern for the migration backup/write (`config.json.v1.bak`) and the v2 rewrite.

---

### `src/ggglide/glide.py` — `ModeWatcher` (new class)

**Analog:** `GrabWatcher` (`src/ggglide/glide.py:124-161`) — structural twin, but must NOT share its conditional-start gating (Pitfall 1).

**Full pattern to mirror** (lines 124-161):
```python
class GrabWatcher(threading.Thread):
    POLL = 2.0

    def __init__(self):
        super().__init__(daemon=True, name="grab-watcher")
        self._lock = threading.Lock()
        self._fd: int | None = None
        self._grabbed = False

    def set_fd(self, fd: int | None) -> None:
        with self._lock:
            self._fd = fd
            self._grabbed = False  # fresh fd starts ungrabbed

    def run(self) -> None:
        while True:
            want = gamescope_running()
            with self._lock:
                fd = self._fd
                if fd is not None and want != self._grabbed:
                    try:
                        fcntl.ioctl(fd, evdev.EVIOCGRAB, 1 if want else 0)
                        self._grabbed = want
                        log.info("touchpad grab %s (gamescope %s)", ...)
                    except OSError as e:
                        log.warning("grab toggle failed: %s", e)
            time.sleep(self.POLL)
```
**Key differences for `ModeWatcher`:**
- Same `daemon=True`, `name="mode-watcher"`, `POLL = 2.0`, `while True: ... gamescope_running() ... time.sleep(self.POLL)` skeleton.
- Instead of an `fd`/`_grabbed` lock-protected pair, it holds a reference to the `ConfigHolder` and calls `holder.get()`/`holder.set()` — no `threading.Lock` needed here (GIL-atomic swap per RESEARCH.md Pattern 1/2).
- **Critical divergence from `GrabWatcher`'s call site:** `GrabWatcher` is started conditionally in `run_daemon` (`if cfg.grab_in_gamescope: watcher = GrabWatcher(); watcher.start()`, lines 206-209) — `ModeWatcher` must be started **unconditionally**, with no such gate (Pitfall 1 in RESEARCH.md).

---

### `src/ggglide/glide.py` — SIGHUP handler + `run_daemon`/`main`

**Analog:** `run_daemon`/`main` (`src/ggglide/glide.py:202-260`, self) + RESEARCH.md's `install_sighup_reload` illustrative pattern (no existing signal-handling code in this codebase to copy from — this is genuinely new).

**Current bootstrap pattern to extend** (lines 202-209, 244-256):
```python
def run_daemon(cfg: Config) -> int:
    with VirtualMouse() as mouse:
        glider = Glider(mouse, cfg)
        glider.start()
        watcher = None
        if cfg.grab_in_gamescope:
            watcher = GrabWatcher()
            watcher.start()
        while True:
            ...

def main(argv=None) -> int:
    ...
    cfg = Config.load(args.config)
    log.info("config: %s", cfg)
    try:
        return run_daemon(cfg)
    except KeyboardInterrupt:
        log.info("interrupted, exiting")
        return 0
```
**Additions needed (follow this file's existing logging style — `log.info`/`log.warning`/`log.error` with `%s`-style formatting, matching lines 190, 195, 213, 220, 226, 235):**
```python
def _on_sighup(signum, frame):
    try:
        new_cfg = AppConfig.load(path)
    except Exception as e:
        log.error("SIGHUP reload rejected, keeping current config: %s", e)
        return
    holder.set(new_cfg)
    log.info("config reloaded via SIGHUP")
signal.signal(signal.SIGHUP, _on_sighup)
```
Register this in `run_daemon` (or `main`) before entering the blocking read loop, and start `ModeWatcher` unconditionally alongside the existing conditional `GrabWatcher` start.

---

### `src/ggglide/physics.py` — `glide_steps` gains `curve`

**Analog:** itself (`src/ggglide/physics.py:35-64`)

**Current compounding-decay pattern (to be replaced, not extended — see Pitfall 2):**
```python
decay = math.exp(-friction * tick)
carry_x = carry_y = 0.0
for _ in range(MAX_TICKS):
    if math.hypot(vx, vy) < stop_speed:
        return
    carry_x += vx * tick
    carry_y += vy * tick
    dx, dy = int(carry_x), int(carry_y)
    carry_x -= dx
    carry_y -= dy
    yield (dx, dy)
    vx *= decay
    vy *= decay
```
**Structural elements to preserve exactly** (same file): the `speed = math.hypot(vx, vy)` early-return guard (lines 44-46), the `max_speed` clamp (lines 47-50), the `carry_x`/`carry_y` fractional-remainder accumulator pattern (lines 52, 56-60 — do not change this, it's what `test_glide_steps_carries_fractional_remainder` verifies), and the `MAX_TICKS` hard cap loop bound (line 53, module constant `MAX_TICKS = 2000` at line 7).

**What must change:** replace the per-tick `vx *= decay` compounding with RESEARCH.md's absolute-elapsed-time evaluation (`t = i * tick`, `factor(t, curve) = (1-curve)*f_lin(t) + curve*f_exp(t)`, applied via `vx * factor` fresh each iteration) — see RESEARCH.md's "Curve Parameter" section for the exact derivation and the fully-worked illustrative implementation.

---

### `src/ggglide/tracker.py` — `TouchTracker.is_touching` accessor

**Analog:** itself (`src/ggglide/tracker.py:27-42`)

**Existing private state to expose:**
```python
class TouchTracker:
    def __init__(self, flick_threshold: float, window: float = 0.04,
                 tap_max_duration: float = 0.18, tap_max_distance: float = 30.0):
        ...
        self._touching = False
```
Add a `@property is_touching(self) -> bool: return self._touching` — simple additive change, no new pattern needed beyond standard Python `@property` convention (not otherwise used in this file today, but trivial and consistent with the dataclass-based codebase style).

---

## Shared Patterns

### Logging convention
**Source:** `src/ggglide/glide.py` (module-level `log = logging.getLogger("ggglide")`, line 28)
**Apply to:** All new log statements in `ConfigHolder`, `ModeWatcher`, SIGHUP handler, migration code.
```python
log.info("using %s (%s)", info.path, info.name)
log.warning("grab toggle failed: %s", e)
log.error("mouse.move failed: %s", e)
```
Always `%s`-style lazy formatting (not f-strings) in log calls, consistent with every existing call site in `glide.py`.

### Thread skeleton (daemon threads)
**Source:** `GrabWatcher` (`src/ggglide/glide.py:124-161`) and `Glider` (`src/ggglide/glide.py:62-121`)
**Apply to:** `ModeWatcher`
```python
class XWatcher(threading.Thread):
    POLL = 2.0
    def __init__(self):
        super().__init__(daemon=True, name="x-watcher")
    def run(self) -> None:
        while True:
            ...
            time.sleep(self.POLL)
```

### Lock-free vs lock-protected state
**Source:** `Glider` uses `threading.Lock` around `self._steps` (`glide.py:69, 83-84, 88-93, 100-101, 107-114`) because it's mutated in place across threads with multi-step check-then-act sequences. `GrabWatcher` similarly locks `_fd`/`_grabbed`.
**Apply to:** `ConfigHolder` deliberately does **NOT** follow this lock pattern — RESEARCH.md is explicit that `ConfigHolder.get()`/`.set()` must be lock-free (single attribute read/write, GIL-atomic) specifically because it's touched from the SIGHUP handler, where `threading.Lock` risks deadlock. This is an intentional divergence from the existing `Glider`/`GrabWatcher` locking convention — call this out in the plan so the executor doesn't "fix" it by adding a lock for consistency.

### Frozen dataclass for shared/swapped state
**Source:** `Flick`/`Tap` (`src/ggglide/tracker.py:16-24`)
**Apply to:** `Preset`, `AppConfig` — both must be `@dataclass(frozen=True)` since whole-object replacement (never in-place mutation) is the concurrency-safety mechanism for the config swap.

### Config-fetch-at-use-point (breaking from "capture at construction")
**Source:** current `Glider.__init__(self, mouse, cfg)` captures `cfg` once (`glide.py:65-68`, `self._cfg = cfg`) and `start_glide` reads `self._cfg` (`glide.py:74`).
**Apply to:** `Glider.start_glide` must change to call `holder.get()` fresh at the top instead of using `self._cfg`; `run_daemon`'s per-device loop (`glide.py:230-232`, `tracker = TouchTracker(cfg.flick_threshold, ...)`) must rebuild `TouchTracker` from `holder.get()` only when `not tracker.is_touching` (Pitfall 4).

### Test file conventions
**Source:** `tests/test_glider.py` (thread + `FakeMouse` test-double pattern, lines 11-34) and `tests/test_gamescope.py` (`tmp_path` fixture + helper `make_proc`/similar builder function, lines 4-9)
**Apply to:** New tests for `ConfigHolder`, `ModeWatcher`, SIGHUP reload, migration:
```python
def make_proc(tmp_path, comms):
    for pid, comm in comms.items():
        d = tmp_path / str(pid)
        d.mkdir()
        (d / "comm").write_text(comm + "\n")
```
Use `tmp_path` for any file-based test (config load/migrate/backup), plain functions (not classes) for test cases, `pytest.raises(ValueError, match=...)` for strict-validation-failure assertions (`tests/test_config.py:25-29`).

## No Analog Found

None — every file in scope is an in-place extension of existing, already-analyzed source. The `curve` blend math and the `ConfigHolder`/SIGHUP mechanism have no analog *within this codebase or externally* (RESEARCH.md confirms no reference implementation exists), but the illustrative code in RESEARCH.md's "Code Examples" section stands in as the pattern source for those pieces — flagged here so the planner treats RESEARCH.md (not a codebase analog) as authoritative for those two specific sub-patterns.

## Metadata

**Analog search scope:** `src/ggglide/` (glide.py, physics.py, tracker.py, gamescope.py, evdev.py, uinput.py), `tests/` (all 6 test files), `config.example.json`, `device/config.legion-go-2.json`
**Files scanned:** 10
**Pattern extraction date:** 2026-07-30
```
