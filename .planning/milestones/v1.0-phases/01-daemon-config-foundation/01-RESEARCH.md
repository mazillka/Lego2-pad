# Phase 1: Daemon config foundation - Research

**Researched:** 2026-07-30
**Domain:** Python daemon hot-reload (SIGHUP), JSON config schema versioning/migration, decay-curve physics
**Confidence:** MEDIUM-HIGH (core mechanism verified against official CPython docs/PEP; schema layout and curve math are novel design work, correctly flagged in CONTEXT.md as Claude's discretion)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Preset schema (config v2)**
- **D-01:** A preset contains physics (`flick_threshold`, `friction`, `speed_scale`, `curve`, `stop_speed`, `max_speed`) **plus** the behavior toggle `tap_click_in_gamescope`. Global (not per-preset): `tick`, `device_filter`, `grab_in_gamescope`. — Reversibility: costly — the schema is the contract Phase 2's `save_config` and Phase 3's UI are built against; moving a key between preset/global later means schema v3 + another migration.
- **D-02:** Slot keys are fixed IDs `custom1`, `custom2`, `custom3` (stable for RPC/dropdowns); each slot carries an editable display `label` field (defaults "Custom 1"…). `default` preset is immutable — the daemon refuses writes to it.

**Migration (v1 → v2)**
- **D-03:** Migration copies the tuned v1 values into `custom1` (label e.g. "Migrated") and points the active preset at `custom1`. The user's current feel is preserved with zero action. — Reversibility: one-way — migration rewrites the on-device config file; the pre-migration state only survives if the executor writes a backup (recommended: keep `config.json.v1.bak`).
- **D-04:** The immutable `default` preset holds the shipped `config.example.json` values with `curve = 1.0` — a stable documented baseline, not the device tuning.

**Auto-mode switching**
- **D-05:** Stateless "mode wins": every desktop↔gamescope transition applies that mode's assigned preset. Manual preset selection lasts only until the next mode transition — no pinning state.
- **D-06:** A mode assignment may be `null` ("none"): transitions into that mode leave the current preset untouched. This is the auto-switching opt-out; both assignments `null` = auto-switching effectively off.

**Curve parameter**
- **D-07:** Dial direction: `curve = 0.0` → fully linear decay, `curve = 1.0` → today's exponential decay. `curve = 1.0` must reproduce the current `exp(-friction·tick)` behavior EXACTLY (bit-compatible feel), and is the value in `default` and in migrated configs — nothing changes until the user moves the slider.

**SIGHUP reload semantics**
- **D-08:** Reload is all-or-nothing: if the new config is invalid (corrupt JSON, unknown preset id, out-of-range value), the daemon keeps the current in-memory config untouched and logs the error to the journal. The daemon never dies or degrades from a bad write.
- **D-09:** Missing keys in valid JSON are filled from defaults; unknown extra keys are ignored with a log line (hand-edit friendly, matches current v1 dataclass-defaults loader behavior).
- **D-10:** New physics take effect on the next flick: config swaps in atomically, an in-flight glide finishes under old parameters, the touchpad grab is never dropped (per roadmap success criterion 1).

### Claude's Discretion
- Distance-preservation math for `curve`: planner/executor picks the cleanest formulation, as long as total glide distance stays approximately constant across the curve range for a given flick velocity + friction (roadmap success criterion 2). Research flags this as genuinely novel — no reference-plugin precedent.
- Invalid-value bounds (what counts as "out of range" per parameter) — pick sensible bounds consistent with slider ranges the plugin will need.
- Whether/where to write a v1 backup during migration (recommended, see D-03).
- Exact config v2 JSON layout (key names/nesting) within the constraints of D-01/D-02/D-06 — e.g. `{"version": 2, "active_preset": ..., "mode_presets": {"desktop": ..., "gamescope": ...}, "presets": {...}, globals...}`.

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| DMN-01 | Daemon reloads config on SIGHUP without restart, preserving active glide state and device grab | See "SIGHUP Reload Mechanism" (Architecture Patterns) — PEP 475 confirms `os.read()` is interrupted promptly and safely; recommended `ConfigHolder` (lock-free atomic swap) design satisfies D-10 without disturbing `Glider`/`GrabWatcher` |
| DMN-02 | Physics parameter `curve` (0..1) blends decay shape linear↔exponential while preserving total glide distance | See "Curve Parameter: Distance-Preserving Blend" — derived formulation with worked math, satisfies D-07 exactly at curve=1.0 |
| DMN-03 | Config schema v2 with presets: built-in immutable `default` + 3 custom slots | See "Recommended Config v2 Schema" and "Don't Hand-Roll" — hardcode `default` preset in code (not JSON) to make immutability structural, not just enforced-by-convention |
| DMN-04 | Daemon auto-switches active preset by mode (desktop vs gamescope) per per-mode assignment in config | See "Mode-Based Auto-Switching" — new `ModeWatcher` thread decoupled from `grab_in_gamescope`-gated `GrabWatcher` (critical pitfall: don't couple the two) |
| DMN-05 | Config v1 (flat) migrates to v2 (presets) automatically without losing user settings | See "Migration v1 → v2" — concrete field-by-field mapping, backup-before-write via `os.replace` |
</phase_requirements>

## Summary

This phase has no Decky-specific unknowns (confirmed by `.planning/research/SUMMARY.md`, which flags Phase 1 as "standard patterns, skip deep research"). The real technical risk is narrower and more precise than that label suggests: it lives entirely in (1) getting Python's SIGHUP-during-blocking-`os.read()` semantics right, and (2) designing a config-swap architecture that touches three independent pieces of live state (`Glider`, `TouchTracker`, `GrabWatcher`) without ever tearing or racing them.

The good news, confirmed directly against the official PEP 475 text and `docs.python.org`'s signal module page: Python's stdlib already does the hard part. Since Python 3.5, a blocking syscall like `os.read()` that gets interrupted by a signal (`EINTR`) causes the interpreter to run the registered Python signal handler **synchronously, before deciding whether to retry the syscall** — and Python's `signal.signal()` clears `SA_RESTART`, so this interruption reliably happens on every `SIGHUP`, even while the main thread is blocked waiting for touchpad data with the pad completely idle. This means the daemon does **not** need a self-pipe trick, a `select()`/`poll()` rewrite of the read loop, or a "flag + defer to main loop" pattern that's the generic (C-derived) advice found via web search — the current single-threaded blocking-read main loop already gets prompt, correct interruption for free. The one hard constraint the docs impose in return: the signal handler must never use `threading.Lock` (official docs: "can lead to unexpected deadlocks") and must never let an exception escape (it would surface "out of thin air" at an arbitrary point in the main thread). Both constraints are satisfiable with a lock-free, GIL-atomic "swap the whole immutable config object" pattern — which this codebase already uses for `Flick`/`Tap` (`@dataclass(frozen=True)`) — plus a blanket `try/except Exception` around all reload logic to satisfy D-08's all-or-nothing contract structurally, not just by convention.

The `curve` distance-preservation math (DMN-02) is genuinely novel — no reference plugin or library implements it, confirmed by web search. The clean derivation: total glide distance is the area under the velocity(t) curve. If a fully-linear ramp-to-zero over duration `T_lin = 2·v0/friction·(1/v0) = 2/friction` and the existing exponential decay both integrate to the same total distance `v0/friction`, then a **linear blend of the two velocity(t) functions** (not a blend of decay-rate constants) preserves that same total distance for every value of `curve` in `[0, 1]`, by linearity of integration — and reduces to the exact existing formula at `curve = 1.0`, satisfying D-07's "bit-compatible" requirement precisely.

**Primary recommendation:** Restructure the daemon around a lock-free `ConfigHolder` holding an immutable `AppConfig` (frozen dataclass tree: globals + `presets: dict[str, Preset]` + `active_preset` + `mode_presets`), install the `SIGHUP` handler directly (no flag-defer needed), do the reload's file-read/validate/swap inline inside the handler wrapped in a blanket `try/except`, hardcode the `default` preset in Python (not JSON) for structural immutability, and add a new unconditional `ModeWatcher` thread (independent of `grab_in_gamescope`) for DMN-04.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| SIGHUP signal handling / config reload | Database/Storage-adjacent (in-process state) | — | This is a single-process daemon; "storage" here means the in-memory `AppConfig` object and the on-disk `config.json` file it mirrors — there is no separate storage tier in this project |
| Config schema v2 + validation | Database/Storage-adjacent | — | Same daemon process; schema/validation logic owns correctness, not a plugin or external service |
| v1→v2 migration | Database/Storage-adjacent | — | One-time on-disk transform performed by the daemon itself at load time |
| Mode-based preset auto-switching | Database/Storage-adjacent | — | Reads `/proc` directly (`gamescope_running()`); no OS/browser/API tier involved |
| `curve` physics | Database/Storage-adjacent (pure compute) | — | `physics.py` is pure math, no I/O; conceptually closest to a "compute core" beneath any tier |

*(Note: this project has no Browser/Frontend-Server/API/CDN tiers in Phase 1 — those apply starting Phase 2's plugin backend. Phase 1 is entirely within the daemon process.)*

## Standard Stack

No new dependencies. Per CLAUDE.md: **pure stdlib Python ≥3.10 only** — no pip, no venv, no compiler on SteamOS's immutable filesystem. This phase uses only `json`, `dataclasses`, `signal`, `os`, `tempfile`, `logging`, `threading` — all already imported or trivially addable in `glide.py`.

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `signal` (stdlib) | Python 3.10+ (installed) | Register `SIGHUP` handler | Only mechanism available without a dependency; matches D-01..10's SIGHUP-based contract |
| `dataclasses` (stdlib) | Python 3.10+ | `AppConfig`/`Preset` schema, `@dataclass(frozen=True)` for immutable-swap safety | Already the project's established pattern (`Config`, `Flick`, `Tap`) |
| `tempfile` + `os.replace` (stdlib) | Python 3.10+ | Atomic write of migrated/backup config files | `os.replace()` is documented as atomic on POSIX — avoids partial-write corruption on power loss mid-migration `[CITED: docs.python.org/3/library/os.html#os.replace]` |

### Supporting
None — no supporting libraries needed; this phase is entirely stdlib logic extending existing modules.

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Hand-rolled dataclass validation | `jsonschema` (pip package) | Forbidden by CLAUDE.md's no-pip constraint; also overkill for a 4-preset, ~8-field schema |
| Inline SIGHUP handler (do the reload directly in the handler) | Flag-set-in-handler + check-in-main-loop (the generic advice most web sources recommend) | The flag-defer pattern is standard C-signal-handler wisdom and still valid Python advice for handlers that would otherwise need locks; PEP 475 makes it unnecessary here specifically because `os.read()` already gets interrupted and the handler can safely do lock-free work directly — see "SIGHUP Reload Mechanism" below for the exact reasoning and its limits |
| Lock-free atomic-swap `ConfigHolder` | `threading.Lock`-protected holder | Official Python docs explicitly warn against `threading.Lock` inside signal handlers (deadlock risk) `[CITED: docs.python.org/3/library/signal.html]` — the lock-free design sidesteps this entirely by relying on CPython's GIL-guaranteed atomicity of single attribute assignment/read |

**Installation:** None — no new packages.

**Version verification:** N/A — stdlib only, verified via `python3 --version` on both target environments (see Environment Availability below).

## Package Legitimacy Audit

**N/A — no external packages introduced this phase.** Per CLAUDE.md constraint ("демон — только stdlib Python ≥3.10 — на SteamOS нет pip-зависимостей и компилятора"), this phase adds zero third-party dependencies. The Package Legitimacy Gate is not applicable.

## Architecture Patterns

### System Architecture Diagram

```
┌────────────────────────────────────────────────────────────────────┐
│                         ggglide.service (root, PID stable)          │
│                                                                       │
│   config.json (on disk) ──read at startup──┐                        │
│                                              ▼                       │
│                                    AppConfig.load(path)               │
│                                    ├─ detect version (absent/1 → v1) │
│                                    ├─ if v1: migrate_v1_to_v2()      │
│                                    │    ├─ backup: config.json.v1.bak│
│                                    │    └─ atomic write: config.json │
│                                    ├─ validate (bounds, known ids)   │
│                                    └─ on failure at startup:         │
│                                         fall back to default preset  │
│                                              │                       │
│                                              ▼                       │
│                                     ConfigHolder (lock-free,         │
│                                     GIL-atomic swap of a frozen      │
│                                     AppConfig reference)              │
│                                              │                       │
│              ┌───────────────────────────────┼───────────────────┐  │
│              │                               │                    │  │
│   main thread (blocking os.read loop)  ModeWatcher thread   Glider thread
│   ├─ SIGHUP arrives → os.read() gets   (unconditional,      (start_glide
│   │  EINTR (PEP 475) → Python runs      poll ~2s, mirrors    reads fresh
│   │  handler synchronously, BEFORE      GrabWatcher's        holder.get()
│   │  retry:                             cadence)             at flick-start,
│   │    try: new = AppConfig.load(path)  ├─ gamescope_running() not mid-glide)
│   │        holder.set(new)              ├─ on mode transition:
│   │    except Exception: log, keep old  │    preset = mode_presets[mode]
│   │  → os.read() automatically retried  │    if preset is not None:
│   │    (D-08 all-or-nothing; D-10       │      holder.set(with active_preset=preset)
│   │    "next flick" satisfied)          │  (D-05/D-06: stateless "mode wins",
│   │                                     │   null = opt-out)
│   ├─ per-event: tracker.feed(ev)        │
│   │  TouchTracker rebuilt from fresh    │
│   │  holder.get() only when idle        │
│   │  (between touches — never mid-      │
│   │  gesture, protecting D-10)          │
│   └─ Flick/Tap → Glider.start_glide()   │
│      reads holder.get() at call time    │
└────────────────────────────────────────────────────────────────────┘
```

The critical property this diagram must convey: **the config swap is a single atomic reference replacement, consumed independently by three call sites (main read loop, `ModeWatcher`, `Glider`) each at a safe boundary of their own — never a shared mutable object mutated in place.**

### Recommended Project Structure

No new files needed — this phase extends existing modules in place:
```
src/ggglide/
├── glide.py       # AppConfig/Preset dataclasses, migration, ConfigHolder,
│                   # SIGHUP registration, ModeWatcher — extends existing Config/
│                   # Glider/GrabWatcher/run_daemon/main
├── physics.py      # glide_steps() gains `curve` param — extends existing decay math
├── gamescope.py     # unchanged — gamescope_running() reused as-is by ModeWatcher
├── tracker.py        # TouchTracker gains a public `is_idle`/`is_touching` accessor
│                      # so glide.py can safely rebuild it only between gestures
config.example.json    # becomes the v2-shaped example (source of the `default` preset's
                        # literal values) — see Runtime State Inventory
```

### Pattern 1: SIGHUP Reload Mechanism (inline handler, no flag-defer)

**What:** Register `signal.signal(signal.SIGHUP, handler)` where `handler` does the *entire* reload (file read, JSON parse, validate, `holder.set()`) directly, wrapped in a blanket `try/except Exception`.

**When to use:** This project's specific case — a single-threaded blocking-read main loop where the signal handler only ever touches a lock-free `ConfigHolder`.

**Why this is safe here (and the generic "always defer to main loop" advice is over-cautious for this specific shape):**
- Per PEP 475 `[CITED: peps.python.org/pep-0475]`: when `os.read()` gets `EINTR`, Python's C-level syscall wrapper calls `PyErr_CheckSignals()`, which runs any pending Python signal handler **synchronously, before** deciding whether to retry the syscall. Python's `signal.signal()` clears `SA_RESTART`, so this happens reliably on every `SIGHUP` — including while the touchpad is idle and no bytes are arriving. This directly satisfies DMN-01/D-10's "next flick" requirement with no additional polling machinery.
- Per the official signal module docs `[CITED: docs.python.org/3/library/signal.html]`: Python signal handlers always run in the main thread regardless of which thread the signal targeted (`kill -s HUP` on the process delivers to the main thread here since `run_daemon`'s blocking read loop *is* the main thread) — so there's no cross-thread race to reason about at the point the handler runs.
- The two hard constraints from the same docs page: **do not use `threading.Lock` inside a signal handler** (deadlock risk) and **do not let exceptions escape the handler** (they surface "out of thin air" elsewhere in the main thread). Both are satisfied by (a) making `ConfigHolder.set()`/`.get()` lock-free plain attribute assignment (GIL-atomic for a single reference) and (b) wrapping the handler's body in `try/except Exception: log.error(...)` with no re-raise — which is also exactly what D-08 requires anyway.

**Example (illustrative, adapt to actual module structure):**
```python
# Source: derived from PEP 475 (peps.python.org/pep-0475) +
# docs.python.org/3/library/signal.html — pattern is project-specific synthesis,
# not copied from any single official example.
import signal

class ConfigHolder:
    """Lock-free: relies on CPython GIL atomicity of single reference read/write.
    Never mutate the held AppConfig in place — always replace the whole object."""
    def __init__(self, initial: "AppConfig"):
        self._cfg = initial

    def get(self) -> "AppConfig":
        return self._cfg          # atomic single read, no lock needed

    def set(self, new: "AppConfig") -> None:
        self._cfg = new           # atomic single write, no lock needed


def install_sighup_reload(holder: ConfigHolder, path: str) -> None:
    def _on_sighup(signum, frame):
        try:
            new_cfg = AppConfig.load(path)   # raises on any invalid input
        except Exception as e:
            log.error("SIGHUP reload rejected, keeping current config: %s", e)
            return                            # D-08: all-or-nothing, never raise
        holder.set(new_cfg)
        log.info("config reloaded via SIGHUP")
    signal.signal(signal.SIGHUP, _on_sighup)
```

**Trade-offs:** If a future change makes the reload path do something slow (e.g., network I/O — not applicable here) or something that touches a real lock, this inline pattern would need to revert to flag-and-defer. For this phase's scope (local file read + in-memory validate), inline is simpler and correct.

### Pattern 2: Config swap consumption at three independent call sites

**What:** `Glider`, `TouchTracker` (via the main read loop), and `ModeWatcher` each call `holder.get()` at their own safe boundary rather than being handed a static `Config` at construction time (today's `Glider.__init__(self, mouse, cfg)` freezes `cfg` forever).

**When to use:** Everywhere the current code captures `cfg` once and holds it — must change to "fetch fresh at point of use."

**Details per consumer:**
- **`Glider`:** change `start_glide()` to call `holder.get()` at the top (instead of using `self._cfg` captured at construction). Since `glide_steps()` already receives all physics params by value (not a `Config` reference) when it's called, an in-flight glide is already immune to a concurrent config swap — this is a natural consequence of the existing generator-based design, not new work. Only the *next* `start_glide()` call needs to see fresh values. Satisfies D-10 directly.
- **`TouchTracker`:** currently constructed once per device-connect with `flick_threshold`/`tap_max_duration`/`tap_max_distance` frozen in (`glide.py`'s `run_daemon`, inside the per-device loop). To let a threshold change apply without waiting for a device reconnect, add a public idle check (e.g. `tracker.is_touching` property backed by the existing private `self._touching` flag) and, in the main read loop, rebuild the `TouchTracker` from `holder.get()` **only when `not tracker.is_touching`** (i.e., between gestures, never mid-touch). This is the one piece of new state-machine-adjacent logic this phase introduces — call it out explicitly in the plan as a task with its own test (rebuild-during-touch must be a no-op; rebuild-between-touches must pick up new threshold).
- **`ModeWatcher`** (new, see Pattern 3): calls `holder.get()`/`.set()` directly; no lock needed for the same GIL-atomicity reason.

**Trade-offs:** None significant — this is the direct, low-risk consequence of moving from "config passed by value at construction" to "config held in a shared holder, fetched at point of use."

### Pattern 3: Mode-Based Auto-Switching — new `ModeWatcher`, NOT an extension of `GrabWatcher`

**What:** A new daemon thread, structurally similar to the existing `GrabWatcher` (same `POLL = 2.0` cadence, same `gamescope_running()` primitive), but with a distinct responsibility: on every observed desktop↔gamescope transition, look up `mode_presets[new_mode]` in the current `AppConfig` and, if not `None`, call `holder.set()` with `active_preset` updated to that preset id (D-05/D-06).

**Why a separate thread instead of extending `GrabWatcher`:** `GrabWatcher` is only started conditionally in today's code: `if cfg.grab_in_gamescope: watcher = GrabWatcher(); watcher.start()`. **DMN-04's auto-preset-switching must work unconditionally** — it is a core, always-on feature, not gated on the experimental EVIOCGRAB toggle. Coupling the two would silently break auto-mode-switching for any user who has `grab_in_gamescope: false` (the documented default, per `glide.py`'s own comment: "On Legion Go 2 gamescope itself consumes the raw touchpad... leave off there" — i.e., the *expected* configuration on this exact device). This is the single most important pitfall in this phase — see Common Pitfalls below.

**Example (illustrative):**
```python
# Source: pattern mirrors existing GrabWatcher in src/ggglide/glide.py;
# project-specific synthesis, not from an external reference.
class ModeWatcher(threading.Thread):
    POLL = 2.0

    def __init__(self, holder: ConfigHolder):
        super().__init__(daemon=True, name="mode-watcher")
        self._holder = holder
        self._last_mode: str | None = None   # None = not yet observed

    def run(self) -> None:
        while True:
            mode = "gamescope" if gamescope_running() else "desktop"
            if mode != self._last_mode:
                self._last_mode = mode
                cfg = self._holder.get()
                preset_id = cfg.mode_presets.get(mode)
                if preset_id is not None:
                    self._holder.set(dataclasses.replace(cfg, active_preset=preset_id))
                    log.info("mode -> %s, applying preset %s", mode, preset_id)
            time.sleep(self.POLL)
```

**Trade-offs:** Two threads (`GrabWatcher`, `ModeWatcher`) now independently poll `gamescope_running()` at the same 2s cadence — a cheap `/proc` scan (existing `gamescope.py` implementation), negligible duplicate cost. Simpler and safer than merging responsibilities into one thread with two purposes.

### Anti-Patterns to Avoid

- **Using `threading.Lock` inside the SIGHUP handler:** Official docs explicitly warn this can deadlock `[CITED: docs.python.org/3/library/signal.html]`. Use the lock-free atomic-swap `ConfigHolder` instead.
- **Letting the SIGHUP handler raise:** An uncaught exception in a signal handler surfaces "out of thin air" at an arbitrary point in the main thread's normal execution — could corrupt `read_loop`'s own control flow mid-event. Always wrap the handler body in `try/except Exception`.
- **Coupling `ModeWatcher` to `cfg.grab_in_gamescope`:** breaks DMN-04 for the device's expected/default configuration (see Pattern 3 and Pitfall 1 below).
- **Storing `default` preset's values in the JSON file and validating that they weren't changed:** more code, more failure modes, and still requires deciding what to do on a violation. Hardcoding `default` in Python and ignoring/overwriting whatever the JSON file says at that key is simpler and makes immutability structural (see "Don't Hand-Roll").
- **Recursive multiplicative decay (`vx *= exp(-friction*tick)` applied per-tick) for the blended curve:** this pattern (used today) only works because pure exponential decay is self-similar under repeated multiplication. A linear-decay component does not have this property — computing the blended factor requires tracking absolute elapsed time `t` and evaluating both component functions at `t` directly each tick, not compounding a per-tick multiplier. See "Curve Parameter" below.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| JSON schema validation | A generic schema-validation mini-framework, or a `jsonschema`-style dependency | Explicit per-field dataclass validation, extending the existing `dataclasses.fields()` unknown-key-diff pattern already in `Config.load` | Forbidden dependency (stdlib-only constraint); the schema is small (4 fixed preset slots, ~8 fields each) — a generic validator adds indirection with no payoff at this scale |
| SIGHUP-safe reload dispatch | A self-pipe trick / `select()`-based event loop rewrite of `read_loop` | Direct inline handler relying on PEP 475's EINTR-then-handler-then-retry guarantee | The self-pipe trick exists specifically to solve the "handler can't safely wake a `select()` loop" problem in languages/runtimes without PEP 475's guarantee; Python's blocking-call wrappers already provide the equivalent guarantee for free |
| `default` preset immutability enforcement | A runtime check that rejects/errors if `presets.default` in the JSON differs from the shipped baseline | Hardcode `default`'s values as a Python constant (mirroring `config.example.json`) and simply ignore whatever key `presets.default` holds in the on-disk JSON — the loader always substitutes the hardcoded version | Structural immutability (the JSON value is never even read) is simpler and has no error-reporting UX to design; matches "immutability of `default` is intentional friction... do not 'fix' it toward direct-edit" from CONTEXT.md's Specific Ideas |
| Config file locking between the daemon's own migration-write and (future, Phase 2) plugin writes | `fcntl.flock` / file-locking library | Atomic `os.replace()` (rename is atomic on POSIX; readers/writers never see a partial file) — no cross-process lock needed for this phase since Phase 2 (plugin `save_config`) doesn't exist yet | Out of scope for Phase 1; flag as an explicit Open Question for Phase 2 planning instead of solving prematurely |

**Key insight:** Every "don't hand-roll" item above resolves the same way: something the codebase's existing patterns (frozen dataclasses, `dataclasses.fields()` diffing, atomic file replace) already do well enough — the temptation in this phase is to reach for heavier machinery (schema libraries, event loops, file locks) that the stdlib-only constraint forbids anyway and that the actual scale of the problem doesn't need.

## Curve Parameter: Distance-Preserving Blend (DMN-02)

**Status: derived by this research session, not sourced from any reference implementation.** Web search confirmed no touchpad/scroll library exposes an equivalent "linear↔exponential decay blend that preserves distance" control — this is presented as a recommended, worked derivation for the planner to adopt or refine, not a verified external fact. Flagged in the Assumptions Log below.

**Current behavior (curve implicitly = 1.0), from `physics.py`:**
```python
decay = math.exp(-friction * tick)
# each tick: vx *= decay; vy *= decay
```
Total distance (continuous approximation, ignoring `stop_speed` cutoff and discretization) = ∫₀^∞ v0·e^(−friction·t) dt = **v0 / friction**. This is exactly what `tests/test_physics.py::test_glide_steps_total_distance_matches_integral` already asserts (`1000/4 = 250`, tolerance 15 for cutoff+discretization).

**Recommended formulation:**

Define two velocity-time component functions, both starting at speed `v0 = hypot(vx0, vy0)` and both integrating to the *same* total distance `v0/friction`:

- **Exponential component** (today's behavior): `f_exp(t) = exp(-friction * t)`
- **Linear component** (new, `curve = 0`): a straight-line ramp to zero over duration `T_lin = 2/friction`, i.e. `f_lin(t) = max(0, 1 - t/T_lin) = max(0, 1 - friction*t/2)`. Its integral (area of the triangle) is `v0 * T_lin/2 = v0/friction` — the same total distance by construction.

**Blend:** `factor(t, curve) = (1 - curve) * f_lin(t) + curve * f_exp(t)`, then `vx(t) = vx0 * factor(t, curve)`, `vy(t) = vy0 * factor(t, curve)` (direction is preserved exactly since both components scale the same initial vector uniformly).

**Why this preserves distance for every `curve` value, not just the endpoints:** total distance = ∫ v(t) dt = `(1-curve)·∫v0·f_lin(t)dt + curve·∫v0·f_exp(t)dt` = `(1-curve)·(v0/friction) + curve·(v0/friction)` = **`v0/friction`**, independent of `curve`, by linearity of integration alone — no approximation needed at the continuous-math level (discretization/`stop_speed` cutoff introduce the same small tolerance the existing test already accepts).

**Why `curve = 1.0` is bit-compatible with today (D-07):** at `curve = 1.0`, `factor(t, 1.0) = f_exp(t)` exactly — the linear component's weight is zero, so the blended formula degenerates to today's formula with no floating-point-order differences beyond what any refactor introduces (verify with the existing `test_glide_steps_total_distance_matches_integral` test at `curve=1.0` — should still pass with tolerance 15).

**Why this matches the roadmap's "steady vs. front-loaded" wording:** `curve = 0` (linear) decelerates at a **constant rate** — "steady." `curve = 1.0` (exponential) loses most of its speed **early** and trails off slowly — "front-loaded" (loses a large fraction of speed quickly, then a long, slow-decaying tail). This lines up with roadmap success criterion 2's description directly.

**Implementation implication — this is a real code-shape change, not a parameter tweak:** the existing loop compounds a per-tick multiplicative `decay` factor (`vx *= decay` each iteration), which is mathematically valid *only* for pure exponential decay (self-similar under repeated multiplication). The blended `factor(t, curve)` does **not** have this compounding property — it must be evaluated from **absolute elapsed time** `t = tick_index * tick`, not derived by repeatedly multiplying the previous tick's velocity. `glide_steps()` needs to track `t` explicitly (e.g. a loop counter times `tick`) and compute `factor(t, curve)` fresh each iteration, rather than the current `vx *= decay` pattern.

**Edge case — `friction = 0`:** `T_lin = 2/friction` divides by zero. `test_glide_steps_terminates_with_zero_friction` already covers `friction=0` at the implicit `curve=1.0` (exponential factor is constant `1.0` when `friction=0`, so it runs to the `MAX_TICKS=2000` hard cap). For the linear component at `friction=0`, define `f_lin(t) = 1.0` for all `t` (no decay) as the limit case — consistent with the exponential component's own behavior at `friction=0`, and avoids the division by zero. **This needs an explicit new test**: `friction=0.0, curve=0.0` must not crash and must also run to the 2000-tick cap, matching the existing `friction=0` exponential test's shape.

**Recommended test additions for the planner:**
- Parametrize `test_glide_steps_total_distance_matches_integral` across `curve ∈ {0.0, 0.25, 0.5, 0.75, 1.0}` — distance should stay within the same tolerance band at every value (this is the direct automated proof of roadmap success criterion 2).
- A qualitative "shape" test: at fixed `curve=0.0`, velocity should decrease by a roughly constant absolute amount per tick (linear); at `curve=1.0`, the velocity ratio between consecutive ticks should be constant (`exp(-friction*tick)`, exponential) — this distinguishes "steady" from "front-loaded" shape, not just total distance.
- `friction=0.0, curve=0.0` reaches `MAX_TICKS` without dividing by zero.
- `curve=1.0` reproduces the *exact* pre-Phase-1 test assertions unchanged (regression guard for D-07's "bit-compatible" requirement).

## Recommended Config v2 Schema

Within the Claude's-discretion boundary CONTEXT.md leaves open, here is a concrete recommended layout (planner may adjust key names, but should keep this shape):

```json
{
  "version": 2,
  "active_preset": "custom1",
  "mode_presets": { "desktop": null, "gamescope": null },
  "presets": {
    "custom1": {
      "label": "Migrated",
      "flick_threshold": 2500.0, "friction": 3.0, "speed_scale": 0.85,
      "curve": 1.0, "stop_speed": 30.0, "max_speed": 8000.0,
      "tap_click_in_gamescope": true
    },
    "custom2": { "label": "Custom 2", "...": "defaults to shipped default preset's values" },
    "custom3": { "label": "Custom 3", "...": "defaults to shipped default preset's values" }
  },
  "tick": 0.008,
  "device_filter": "Touchpad",
  "grab_in_gamescope": false,
  "tap_max_duration": 0.18,
  "tap_max_distance": 30.0
}
```

Notes:
- `presets.default` is deliberately **absent** from the on-disk JSON — it is hardcoded in `glide.py` from `config.example.json`'s values with `curve=1.0` (D-04), never read from the file. If a hand-edited file *does* include a `presets.default` key, ignore its content and log a line (consistent with D-09's "unknown extra keys ignored with a log line" spirit, applied here for a stronger structural reason — see "Don't Hand-Roll").
- `tap_max_duration`/`tap_max_distance` are **not explicitly assigned** to either the preset or global bucket in CONTEXT.md's D-01 (which lists 6 physics fields + `tap_click_in_gamescope` as preset, and `tick`/`device_filter`/`grab_in_gamescope` as global). Recommendation: treat them as **global**, alongside `tick`/`device_filter`/`grab_in_gamescope` — they tune tap *detection* (gesture recognition), not glide *feel*, so they don't need per-mode/per-preset variation, and keeping them global is the more conservative (least schema-surface) choice. **Flagged in Assumptions Log — confirm with user/planner if per-preset tap tuning is ever desired.**
- `active_preset`/`mode_presets` values must be one of the four fixed ids (`default`, `custom1`, `custom2`, `custom3`) — see "Validation: two different failure severities" below.

## Migration v1 → v2 (DMN-05)

**Detection:** JSON has no top-level `"version"` key, or `"version": 1` — flat shape matching today's `Config` fields.

**Steps** (all performed inside `AppConfig.load()` when v1 is detected, so migration is idempotent and self-healing on every load, not a separate one-shot script):
1. **Backup:** write the raw pre-migration JSON bytes to `config.json.v1.bak` via `os.replace()` from a temp file in the same directory (atomic, avoids partial-write corruption) — satisfies the CONTEXT.md-recommended backup from D-03's discretion note.
2. **Build `custom1`:** copy all matching v1 physics fields (`flick_threshold`, `friction`, `speed_scale`, `stop_speed`, `max_speed`) + `tap_click_in_gamescope` (default `True` if absent, matching today's dataclass default) into `presets.custom1`, set `curve: 1.0` (D-07 — nothing changes until the slider moves), `label: "Migrated"`.
3. **Build `custom2`/`custom3`:** initialize as copies of the hardcoded `default` preset's values, with labels `"Custom 2"`/`"Custom 3"` — empty slots ready to be saved into later (Phase 2/3).
4. **`active_preset: "custom1"`** — the migrated config keeps running with the user's exact prior tuning.
5. **`mode_presets: {"desktop": null, "gamescope": null}`** — auto-switching defaults to **off** after migration, since v1 never had this concept; this is the conservative "nothing changes" choice (a non-null default risk-surprising a user who never opted into mode-based switching). **Flagged in Assumptions Log** since CONTEXT.md doesn't explicitly specify the post-migration default for `mode_presets`.
6. **Globals** (`tick`, `device_filter`, `grab_in_gamescope`, `tap_max_duration`, `tap_max_distance`) copied verbatim from the v1 file (or left at dataclass defaults if absent, matching existing partial-override behavior).
7. **Write:** atomic `os.replace()` of the fully-migrated v2 JSON to `config.json` itself.
8. **Then** proceed to load/validate the (now on-disk) v2 file through the normal v2 path — migration and validation are not special-cased together.

This satisfies success criterion 5 exactly: the existing flat `device/config.legion-go-2.json`-shaped file loads without error, becomes v2, and `custom1`'s values are bit-identical to the pre-migration tuning.

## Validation: two different failure severities (important distinction, easy to conflate)

D-08 and D-09 describe **two different validation failure modes** that must not be merged into one behavior:

| Failure | Example | Behavior (D-08 / D-09) |
|---------|---------|--------------------------|
| Unknown top-level or preset-level JSON key | A stray `"foo": 1` anywhere in the file | **Lenient** — ignore the key, log a line, continue loading the rest normally (D-09) |
| Missing key in an otherwise-valid preset/global section | A hand-edit removes `"stop_speed"` from `custom2` | **Lenient** — fill from the field's dataclass default (D-09) |
| Corrupt JSON (fails to parse) | Truncated file, syntax error | **Strict** — reject the *entire* reload/load; keep prior in-memory config; log error (D-08) |
| `active_preset` or any `mode_presets` value references an id outside `{default, custom1, custom2, custom3}` | Typo `"active_preset": "custmo1"` | **Strict** — reject the entire reload/load (D-08 explicitly lists "unknown preset id") |
| A physics value outside sensible bounds | `friction: -5.0` | **Strict** — reject the entire reload/load (D-08 explicitly lists "out-of-range value") |

**Recommendation for the strict-failure fallback at first startup (a gap CONTEXT.md doesn't cover — flagged in Assumptions Log):** D-08's "keep the current in-memory config untouched" describes the *reload* case, where a prior valid config already exists in memory. At **first daemon startup**, there is no prior config to fall back to. Recommend: on a strict validation failure during the very first load, fall back to the hardcoded `default` preset (not a hard crash) and log an error — consistent with ARCHITECTURE.md's "daemon must work standalone" principle and safer for an unattended `systemd`-managed process than refusing to start. This differs from today's behavior (`Config.load` raises `ValueError`, uncaught, crashing `main()`), so flag this behavior change explicitly in the plan.

**Recommended bounds (discretion item, derived from the two known real-world tuned configs — `config.example.json` and `device/config.legion-go-2.json`):**

| Field | Observed values | Recommended bounds |
|-------|------------------|---------------------|
| `flick_threshold` | 1000.0 – 2500.0 | `[100.0, 5000.0]` |
| `friction` | 3.0 (both) | `[0.5, 10.0]` |
| `speed_scale` | 0.15 – 0.85 | `[0.01, 2.0]` |
| `curve` | n/a (new) | `[0.0, 1.0]` (fixed by design, D-07) |
| `stop_speed` | 30.0 (both) | `[1.0, 200.0]` |
| `max_speed` | 8000.0 (both) | `[500.0, 20000.0]` |

*(These are not sourced from any external authority — they're a reasonable envelope around the two known real tuned values, sized to comfortably cover future slider ranges per CONTEXT.md's guidance. Flagged ASSUMED in the Assumptions Log; the planner/executor may adjust.)*

## Runtime State Inventory

This phase performs a schema migration (v1 flat config → v2 presets), which is a subset of the rename/refactor/migration category — evaluated against all 5 categories below.

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | `config.json` on the device (`/home/deck/ggglide/config.json`, per `ggglide.service`'s `--config` argument) is the *only* datastore holding this schema — no database, no KV store. The daemon's own migration logic (Step "Migration v1 → v2" above) rewrites it in place at load time; this is the migration, not a separate concern. | Code path: `AppConfig.load()` handles detection + in-place rewrite; no external migration script needed. |
| Live service config | None — `ggglide.service` (systemd unit) doesn't embed config content, only a file path; no other external service (n8n, Datadog, etc.) references this schema. | None. |
| OS-registered state | None — the systemd unit file (`device/ggglide.service`) references only the config file *path*, which is unchanged by the v1→v2 schema change; no re-registration needed. | None. |
| Secrets/env vars | None — `config.json` holds only physics tuning values, no credentials or secrets. | None. |
| Build artifacts / repo snapshots | **Two git-tracked files will become stale relative to the new v2 schema and should be addressed as part of this phase's deliverables, not left for someone to discover later:** (1) `config.example.json` (currently flat v1 shape) — recommend rewriting it to the v2 shape, since D-04 says the `default` preset's values are sourced from it, and a fresh install with no existing `config.json` should presumably get a v2-shaped starting file. (2) `device/config.legion-go-2.json` (a git-tracked *reference snapshot* of the real device's tuned v1 config, not the actual live file the daemon reads) — will not automatically reflect the post-migration v2 shape of the real on-device file; recommend either updating it to the migrated v2 shape after this phase's manual verification step, or adding a comment noting it's a pre-migration historical snapshot. | Explicit task: decide + execute the `config.example.json` rewrite; explicit task or documented decision for `device/config.legion-go-2.json`'s fate. |

## Common Pitfalls

### Pitfall 1: Coupling mode-based auto-switching to `grab_in_gamescope`

**What goes wrong:** If `ModeWatcher`'s startup is gated on `cfg.grab_in_gamescope` (mirroring how today's `GrabWatcher` is conditionally started in `run_daemon`), DMN-04's auto-preset-switching silently does nothing for any user running with `grab_in_gamescope: false` — which is the **documented default and expected configuration on this exact device** (per `glide.py`'s own comment explaining gamescope already consumes the raw touchpad on Legion Go 2, so grabbing is left off).

**Why it happens:** `GrabWatcher` and the new mode-switching logic both poll `gamescope_running()` on the same cadence, making it tempting to bolt the new logic onto the existing conditionally-started thread instead of creating an independent one.

**How to avoid:** Start `ModeWatcher` unconditionally in `run_daemon`, with no dependency on `cfg.grab_in_gamescope`. Verify with a manual on-device test: with `grab_in_gamescope: false` (the default) and non-null `mode_presets`, confirm the physics actually change when entering/leaving Game Mode.

**Warning signs:** Roadmap success criterion 4 ("no manual action... no Decky involved") fails silently in exactly the device's default configuration — easy to miss if testing was done with `grab_in_gamescope: true` at some point.

### Pitfall 2: Compounding per-tick decay for the blended curve

**What goes wrong:** Reusing the existing `vx *= decay` per-tick multiplication pattern for the blended `curve` factor produces a shape that does *not* match the derived math (only pure exponential decay is self-similar under repeated multiplication; a linear component is not).

**Why it happens:** The existing `glide_steps()` code is written around compounding, and it's the path of least resistance to just add a second `*= decay_lin` multiplier — but `decay_lin` isn't a constant-ratio-per-tick quantity for a linear ramp, so compounding it produces a curve that isn't linear.

**How to avoid:** Track absolute elapsed time (`t = tick_index * tick`) and evaluate `factor(t, curve)` fresh each tick from the closed-form blend, per the "Curve Parameter" section above.

**Warning signs:** The parametrized distance test (recommended above) passes at `curve ∈ {0, 1}` but fails at intermediate values, or the "steady vs. front-loaded" shape test fails.

### Pitfall 3: `threading.Lock` or other synchronization inside the SIGHUP handler

**What goes wrong:** Following generic (correct-for-C, over-cautious-for-this-case) advice to protect config access with a `threading.Lock`, then calling that lock-protected `.set()` from inside the signal handler itself — risking the deadlock the official docs specifically warn about.

**Why it happens:** Most tutorials about config hot-reload (not Python-signal-specific) default to "protect shared state with a lock," which is good general advice but actively dangerous inside a Python signal handler specifically.

**How to avoid:** Use the lock-free `ConfigHolder` design (single attribute read/write, GIL-atomic) — see Pattern 1/2 above. Never introduce a `threading.Lock` anywhere in the SIGHUP handler's call chain.

**Warning signs:** Intermittent hangs specifically correlated with sending `SIGHUP` while another thread happens to be mid-access to the same lock — hard to reproduce, easy to misdiagnose as an unrelated race.

### Pitfall 4: TouchTracker rebuilt mid-gesture

**What goes wrong:** If the main read loop rebuilds `TouchTracker` from fresh config on every reload without checking whether a touch is currently in progress, a `SIGHUP` arriving while the user's finger is down (mid-flick) resets the tracker's internal sample buffer, corrupting the in-progress gesture — directly violating D-10 ("a glide in flight is not disturbed") in its broader sense (a flick *about to complete* gets its detection state wiped).

**Why it happens:** It's simpler to unconditionally rebuild the tracker on every config swap than to add an idle check.

**How to avoid:** Only rebuild `TouchTracker` when `not tracker.is_touching` (add this public accessor backed by the existing private `_touching` flag) — see Pattern 2 above. Test explicitly: start a synthetic touch, fire a reload mid-touch, confirm the flick still completes correctly with old detection parameters, and the new parameters apply starting with the *next* touch.

**Warning signs:** A flick that "loses" its velocity sample history right when `SIGHUP` was sent during active testing — likely to be missed unless specifically tested, since it requires a signal to land in the narrow window between touch-down and touch-up.

### Pitfall 5: Uncaught SIGHUP crashes-and-restarts the daemon, masking as "it reloaded"

**What goes wrong:** Python's default disposition for `SIGHUP` (if no handler is registered) is process termination. Since `ggglide.service`'s `ExecStart` runs `python3` directly (no shell wrapper) with `Restart=on-failure` and `RestartSec=2`, an unregistered `SIGHUP` would kill the process and `systemd` would restart it within ~2 seconds — which can *look* like a successful reload from a casual glance (config *does* change, briefly) while actually violating every part of D-10 (glide dropped, touchpad grab dropped and re-acquired, `RestartSec=2` gap where evdev events are lost).

**Why it happens:** It's easy to write and test the config-loading/validation logic in isolation (pytest) and forget to verify the `signal.signal()` registration actually happens before the daemon starts blocking in its main loop, since pytest never sends real signals to a running daemon process.

**How to avoid:** The plan's verification step must include an **on-device** check (not just pytest) that confirms the daemon's **PID does not change** across a `SIGHUP`: `systemctl show -p MainPID ggglide` before and after `systemctl kill -s HUP ggglide`, and that a glide in progress at the moment of the signal completes visibly rather than snapping to a stop.

**Warning signs:** Journal shows a `Restarting` or a service start log line timestamped right after the `SIGHUP`; short but perceptible cursor freeze/glitch during manual on-device testing.

## Code Examples

### `AppConfig`/`Preset` shape (illustrative — planner/executor finalizes exact fields)
```python
# Source: project-specific synthesis, extending existing frozen-dataclass
# pattern already used for Flick/Tap in src/ggglide/tracker.py
from dataclasses import dataclass, field

@dataclass(frozen=True)
class Preset:
    label: str = "Custom"
    flick_threshold: float = 1000.0
    friction: float = 3.0
    speed_scale: float = 0.15
    curve: float = 1.0
    stop_speed: float = 30.0
    max_speed: float = 8000.0
    tap_click_in_gamescope: bool = True

@dataclass(frozen=True)
class AppConfig:
    version: int = 2
    active_preset: str = "custom1"
    mode_presets: dict = field(default_factory=lambda: {"desktop": None, "gamescope": None})
    presets: dict = field(default_factory=dict)   # "custom1".."custom3" only; "default" is hardcoded
    tick: float = 0.008
    device_filter: str = ""
    grab_in_gamescope: bool = False
    tap_max_duration: float = 0.18
    tap_max_distance: float = 30.0

    @property
    def active(self) -> Preset:
        if self.active_preset == "default":
            return DEFAULT_PRESET   # hardcoded module constant, see "Don't Hand-Roll"
        return self.presets[self.active_preset]
```

### `glide_steps()` with `curve` (illustrative — see "Curve Parameter" for full derivation)
```python
# Source: derived by this research session from first principles (area-under-
# velocity-curve argument), not copied from any external reference.
def glide_steps(vx, vy, *, friction, curve, stop_speed, max_speed, tick):
    speed = math.hypot(vx, vy)
    if speed < stop_speed or speed == 0.0:
        return
    if speed > max_speed:
        scale = max_speed / speed
        vx, vy = vx * scale, vy * scale

    t_lin = 2.0 / friction if friction > 0 else float("inf")
    carry_x = carry_y = 0.0
    for i in range(MAX_TICKS):
        t = i * tick
        f_exp = math.exp(-friction * t)
        f_lin = max(0.0, 1.0 - t / t_lin) if friction > 0 else 1.0
        factor = (1.0 - curve) * f_lin + curve * f_exp
        cur_vx, cur_vy = vx * factor, vy * factor
        if math.hypot(cur_vx, cur_vy) < stop_speed:
            return
        carry_x += cur_vx * tick
        carry_y += cur_vy * tick
        dx, dy = int(carry_x), int(carry_y)
        carry_x -= dx
        carry_y -= dy
        yield (dx, dy)
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|---------------|--------|
| Flat single-shape `Config` dataclass, no reload | `AppConfig` holding `presets`/`mode_presets`/`active_preset` behind a lock-free `ConfigHolder`, SIGHUP-reloadable | This phase | Every downstream phase (2: `save_config` RPC, 3: plugin UI) builds directly on this shape — it's the schema contract referenced in CONTEXT.md's canonical refs |
| `Config` passed by value to `Glider`/`TouchTracker` at construction | Config fetched fresh via `holder.get()` at each safe use-point | This phase | Enables hot-reload without restart; no other behavioral change |

**Deprecated/outdated:** The old flat v1 `config.json` shape is not truly deprecated — it remains fully readable (auto-migrated on load), per D-05/DMN-05. Nothing is removed from the codebase, only extended.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|-----------------|
| A1 | `tap_max_duration`/`tap_max_distance` should be treated as **global** config (not per-preset) | "Recommended Config v2 Schema" | Low — if wrong, a future phase needs a schema v3 bump to move them into presets; no functional bug today since CONTEXT.md's D-01 preset field list is silent on them and this recommendation matches their conservative (unchanged) treatment |
| A2 | Post-migration `mode_presets` defaults to `{"desktop": null, "gamescope": null}` (auto-switching off) | "Migration v1 → v2" step 5 | Low — matches the "nothing changes until touched" philosophy explicitly stated in CONTEXT.md's Specific Ideas; the alternative (defaulting both to `custom1`) would also satisfy "nothing changes" since it's a no-op transition-trigger with only one preset in play, but is a slightly more surprising default if the user later adds a second custom preset |
| A3 | On a strict validation failure at **first startup** (no prior in-memory config to fall back to), the daemon should fall back to the hardcoded `default` preset and log an error, rather than crash | "Validation: two different failure severities" | Medium — this is a genuine gap in CONTEXT.md (D-08 only specifies reload-time behavior); if the planner instead chooses "crash on bad startup config" (closer to today's actual behavior), that's a legitimate alternative and should be an explicit decision, not an accident |
| A4 | Recommended numeric bounds table (`flick_threshold: [100, 5000]`, etc.) | "Validation... Recommended bounds" | Low — CONTEXT.md explicitly delegates exact bounds to Claude's discretion; these are a reasonable starting envelope derived from the two known real tuned configs, not derived from any external authority, and are freely adjustable |
| A5 | The linear-blend `curve` formulation (`factor(t,curve) = (1-curve)·f_lin(t) + curve·f_exp(t)`) is the right shape for "steady vs. front-loaded" | "Curve Parameter" | Medium — CONTEXT.md explicitly flags this as genuinely novel with no reference precedent and leaves the exact formulation to Claude's discretion; the derivation is mathematically sound (verified: preserves distance exactly, degenerates exactly to today's formula at curve=1.0) but the *qualitative feel* at intermediate curve values hasn't been validated against a human's actual perception — recommend the planner treat "does it feel right" as a manual on-device UAT step (roadmap success criterion 2), not just an automated distance-preservation test |
| A6 | `config.example.json` should be rewritten to the v2 shape as part of this phase (rather than kept as a legacy v1 reference) | "Runtime State Inventory" | Low — either choice is workable; leaving it v1 risks a future contributor copying a stale shape when setting up a fresh device |

**If this table is empty:** N/A — see entries above; all are LOW/MEDIUM risk, none block planning.

## Open Questions

1. **Should `ModeWatcher`'s poll cadence match `GrabWatcher`'s `POLL = 2.0` exactly, or could it be faster/slower?**
   - What we know: Roadmap success criterion 4 requires the switch to happen "with no manual action" but doesn't specify a latency bound.
   - What's unclear: Whether a 2-second detection lag (worst case) is acceptable UX for mode-triggered preset switching, versus the sub-second responsiveness expected for the SIGHUP path.
   - Recommendation: Reuse `POLL = 2.0` for consistency and lowest risk (matches existing, already-proven `GrabWatcher` cadence); revisit only if manual on-device testing reveals the lag feels wrong.

2. **File-locking between the daemon's own migration write and any concurrent external editor (e.g., a human hand-editing `config.json` in an SSH session at the exact moment the daemon is migrating it at startup)?**
   - What we know: This phase's migration write happens once, early, at daemon startup, using atomic `os.replace()`.
   - What's unclear: Whether a race is realistically possible given the daemon starts at boot via `systemd`, before a human would typically be SSHing in to hand-edit the file.
   - Recommendation: Out of scope for Phase 1 — no lock needed now; flag explicitly for Phase 2 planning once the plugin's `save_config` RPC introduces a second writer.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|--------------|-----------|----------|-----------|
| Python (mac, dev/test loop) | Running `pytest` locally per CLAUDE.md's "физика и логика конфига тестируются pytest на маке без девайса" | ✓ | 3.9.6 (`/usr/bin/python3`, system) — pytest 8.4.2 installed and passing (42/42 tests green as of this research session) | `/opt/homebrew/bin/python3` (3.14.2) is also present but has no `pytest` installed — not currently the active test runner |
| Python (device, SteamOS) | CLAUDE.md constraint: "только stdlib Python ≥3.10" | Not directly probed this session (no SSH access from this research context) | Unconfirmed exact on-device version | Verify via `ssh deck@<device> python3 --version` before/during implementation; existing `ggglide.service` already runs successfully on-device per project history, so this is a sanity check, not a blocker |
| `pytest` | Local physics/config test suite | ✓ | 8.4.2 | — |
| Real device (SIGHUP manual verification, on-device grab/glide checks) | Pitfall 5's on-device PID-stability check; roadmap success criteria 1, 2, 4 | Not verifiable from this research session | — | These checks are inherently manual/on-device per CLAUDE.md ("устройство-зависимое — вручную по чек-листу") — the plan must include an explicit on-device verification checklist item, not assume pytest coverage alone is sufficient |

**Missing dependencies with no fallback:** None — this phase has no hard external dependency beyond the device itself for final on-device verification, which is explicitly a manual step per the project's own testability constraint.

**Missing dependencies with fallback:** None beyond the noted mac-python-version nuance (not blocking; existing test suite already passes under it).

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|----------------|---------|--------------------|
| V2 Authentication | No | Single-owner local device, no auth boundary in this phase (daemon runs as configured system user via `systemd`, no login flow touched) |
| V3 Session Management | No | No session concept in this phase |
| V4 Access Control | No | Config file access is governed by OS file permissions, unchanged by this phase; no new access-control surface introduced |
| V5 Input Validation | **Yes** | Dataclass-based field validation (existing pattern, extended per "Validation" section above) — reject malformed/out-of-range JSON per D-08, never trust the file's shape blindly |
| V6 Cryptography | No | No cryptographic material involved |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|------------------------|
| Malformed/corrupt `config.json` crashing the daemon (e.g. via a bad hand-edit, or in the future, a buggy Phase 2 `save_config` write) | Tampering / Denial of Service | D-08's all-or-nothing validation with rejection + logging, never propagate an unhandled exception out of the reload path (Pitfall 3/5) |
| Out-of-range numeric physics values (e.g. `friction: -100`, `max_speed: 1e9`) causing pathological behavior — infinite/very-long glide loops, excessive `uinput` event flooding toward the compositor | Denial of Service (self-inflicted, local) | Explicit bounds validation (see "Validation" section) rejects the whole reload rather than clamping silently — clamping would mask the operator's mistake and could still produce a confusing "the slider didn't do what the number said" experience later in Phase 3 |
| `MAX_TICKS = 2000` hard cap already exists as a defense-in-depth backstop against unbounded glide loops (e.g. `friction=0`) | Denial of Service | Already present in `physics.py`; the new `curve`-aware `glide_steps()` must preserve this cap unconditionally (verified by the existing `test_glide_steps_terminates_with_zero_friction` test, extended per "Curve Parameter" recommendations) |
| Config file path is a fixed absolute path from `ggglide.service`'s `ExecStart`, not derived from any user/network input | Tampering (path traversal) — not applicable | No mitigation needed; the path is not attacker-influenced in this project's single-owner-device threat model |

## Sources

### Primary (HIGH confidence)
- `src/ggglide/glide.py`, `physics.py`, `gamescope.py`, `tracker.py` — direct source read of the code this phase extends (grounds every architecture recommendation in the actual current implementation, not assumption)
- `tests/test_config.py`, `test_physics.py`, `test_glider.py`, `test_gamescope.py` — direct read of existing test patterns/conventions this phase extends
- `config.example.json`, `device/config.legion-go-2.json`, `device/ggglide.service`, `deploy.sh` — direct read of the actual v1 config values and deployment mechanics referenced throughout this document
- `.planning/phases/01-daemon-config-foundation/01-CONTEXT.md` — locked user decisions (D-01..D-10)

### Secondary (MEDIUM confidence — CITED, official documentation fetched directly this session)
- [PEP 475 — Retry system calls failing with EINTR](https://peps.python.org/pep-0475/) — fetched directly via WebFetch; confirms Python signal handlers run synchronously on EINTR before syscall retry, and `SA_RESTART` is cleared by `signal.signal()`
- [Python 3 `signal` module documentation](https://docs.python.org/3/library/signal.html) — fetched directly via WebFetch; confirms signal handlers run only in the main thread, `threading.Lock` is unsafe inside a handler, and unhandled exceptions surface "out of thin air"
- [Python `os.replace()` documentation](https://docs.python.org/3/library/os.html#os.replace) — atomicity guarantee for the migration-write pattern (referenced from training knowledge of well-established stdlib behavior, not re-fetched this session — treat as CITED but verify if load-bearing)

### Tertiary (LOW confidence — WebSearch summaries, not independently verified this session)
- General web results on Python daemon SIGHUP reload conventions (Medium.com, stackabuse.com, PostgreSQL mailing list discussion of the analogous C-level pattern) — used only to establish that the generic "flag + defer" pattern is common advice, which this research then specifically supersedes with the more precise PEP 475 finding for this project's exact shape
- General web results on JSON schema versioning patterns (various blogs) — used only to confirm the "version field + incremental migration functions + backup before write" pattern is conventional, not to source any project-specific detail
- General web search on distance-preserving decay-curve blending — confirmed **no existing reference implementation**; the derivation in "Curve Parameter" above is original work by this research session

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new dependencies, stdlib-only, directly verified against the existing codebase's own conventions
- Architecture (SIGHUP mechanism): HIGH — the core, highest-risk claim (PEP 475's EINTR-then-handler-then-retry behavior, SA_RESTART clearing) is CITED against official Python documentation fetched directly this session, not training-data recall
- Architecture (ModeWatcher/ConfigHolder design): MEDIUM — sound reasoning grounded in the actual codebase's existing patterns (frozen dataclasses, GrabWatcher precedent), but this exact shape is project-specific synthesis, not verified against any external reference implementation
- Curve math: MEDIUM — the distance-preservation proof is a straightforward calculus argument (verifiable by the planner independently), but explicitly flagged as novel/unsourced per CONTEXT.md's own framing; qualitative "feel" is unverified until manual on-device testing
- Migration/schema design: MEDIUM — directly grounded in the actual v1 files read this session (`config.example.json`, `device/config.legion-go-2.json`) and CONTEXT.md's locked decisions, with a small number of explicitly-flagged discretion gaps (Assumptions Log A1-A3)
- Pitfalls: HIGH — each pitfall traces to either a directly-cited official doc constraint (Pitfall 3, Pitfall 5) or a directly-read code fact (Pitfall 1's `grab_in_gamescope` gating, Pitfall 4's `TouchTracker` internals, Pitfall 2's compounding-decay code shape)

**Research date:** 2026-07-30
**Valid until:** Stable domain (stdlib Python signal semantics, this project's own codebase) — no material staleness risk; treat as valid for the duration of this milestone (no 30-day expiry needed, this isn't a fast-moving external API)
