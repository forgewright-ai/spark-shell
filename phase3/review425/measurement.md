# Tray verification at da908ac1

The pinned Debian 12 release in build.txt ran through the real shell, Sway 1.10.1 and private buses. The tablet smoke runs used a separate offline release build of all three local components from the same source. The smoke backend was headless. No tablet hardware was involved.

## Activation latency

All entries are milliseconds from issuing button release to reading the app callback, measured on the same test process clock. Each row contains 30 trials after two warmups. p95 uses nearest rank. These are scheduling observations on a shared VM.

| Build and run | CPU loops | Native median / p95 / max | Integrated median / p95 / max |
|---|---:|---:|---:|
| 3a675a08 | 0 | 0.31 / 0.50 / 0.67 | 1.73 / 110.67 / 142.70 |
| 3a675a08 | 2 | 0.84 / 4.62 / 5.17 | 162.78 / 351.31 / 383.43 |
| da908ac1 during offline build | 0 | 0.45 / 1.68 / 4.43 | 2.41 / 9.95 / 14.17 |
| da908ac1 during offline build | 2 | 1.52 / 8.78 / 17.07 | 4.71 / 13.33 / 14.36 |
| da908ac1 repeat | 0 | 0.39 / 0.83 / 1.81 | 2.64 / 8.05 / 10.85 |
| da908ac1 repeat | 2 | 0.30 / 10.93 / 34.72 | 4.59 / 13.88 / 25.81 |

The harness pins itself and descendants to two CPUs. Each trial emits 32 NewIcon signals for chromium, waits 120 ms, moves the virtual pointer, waits 80 ms, presses for 40 ms and releases. The raw sample columns after host and load are motion to callback, release to callback, then the duration of the longest overlapping icon helper already logged 180 ms later. Zero in that last column means no completed overlap was observed. Helpers counts are cumulative. Runs are bench-old, bench-review and bench-repeat respectively. The independent unpinned concurrent burst sample in burst.txt took 283 ms integrated and 131 ms native from initial motion, including the scheduled sleeps. That single sample cannot attribute delay to dispatch versus scheduling.

The old worker waited for the helper. The loaded median of the recorded overlap column was 283 ms previously and 295 ms on repeat. The helper still costs CPU. In stall.txt a deliberately sleeping helper was alive both before and after another app activated. Owner loss reaped it within 336 ms. A live owner's timeout took 2.002 seconds and the fallback pixmap activated. The two seconds bound a single active lookup, not the time to drain a queue of different apps.

## Reproduction

Use a disposable Linux desktop proof environment and a clean checkout of the indicated commit. Copy the additional fixtures here beside the existing phase3/async/fixtures scripts. Use the existing bar proof fence with private HOME, XDG_RUNTIME_DIR, TMPDIR and SPARK_SHELL_PTS_DIR, SPARK_SHELL_FENCE=prove, SPARK_SHELL_NO_APPLY=1, SPARK_SHELL_SEMANTIC_URL=none, SPARK_SHELL_BAR and SPARK_SHELL_WINPAD pointing at the local builds. FIXTURE_PYTHON selects a Python with dbus and GI. The benchmark needs the installed Chromium 32 px hicolor icon and two allowed cores. Run from the source root.

    taskset -c 0,1 python3 -I "$fixtures/bench.py" repeat
    python3 -I "$fixtures/stall.py"
    python3 -I "$fixtures/outage.py"
    python3 -I "$fixtures/png425.py"

The prior twelve scenarios use the existing fixture set. The new build omits verbose per-registration logging, so ignore the old diagnostic count in burst.py. The outage case restarts the session bus and uses a fresh test app. Existing-process handoff with a healthy bus is covered separately in cmb.txt and cutover.txt.

## Separate cutover rehearsal

cutover.patch is a proposal outside the PR. Only cutover.txt and its three screenshots use a second source copy with that shell-only patch. The Rust executable is identical. A caller-only environment variable failed because Sway launches the bar with its own environment. The replacement uses a shared runtime marker. With the tray already enabled, the fixture selected the host, cycled the test tray, checked the actual Home rows and invoked the same live client at each step. The default, opt-in and rollback counts were one, zero and one native companions. Saved preferences matched after each cycle.

Do not apply the patch to an ordinary session during review. After acceptance, a controlled rollout can stage it as a separate commit. Create the per-session spark-shell-bar.integrated marker in XDG_RUNTIME_DIR before desktop startup to opt in. Omit it on the next start to return to native. The native failure latch takes precedence. Reverting the patch removes the opt-in without changing the bar, Winpad, preference schema or binary.
