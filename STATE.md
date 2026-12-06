# Project status

2026-10-30: see [current validation](evidence/README.md) and [remaining gates](docs/finals.md).

Stability/load and isolated functional checks have passing evidence. Complete integrated acceptance, reliable first-attempt startup and the official five-run performance baseline remain incomplete. Existing guest-wide memory observations (maximum 840 MB) are adopted for the project budget; see evidence/2026-10-30/memory-budget.json. No optimization percentage is certified.

Current work: docs/tasks/00_taskbook.md. Startup diagnosis and CRLF repair have been executed; input subset 2/2 passed, full startup reliability remains open; memory budget scope clarified by the user.

2026-11-11: round 55 (v4.2) executed offline. Host memory gate hardened; 19/19 admission replay cases match (`ANCHORED_MEMORY_REPLAY_PASS`). DTB from the same QEMU config confirms RAM `[0x40000000,0x140000000)`, max PFN 1310719, while the `1<<20` counter table covers only 0..1048575. A-line build blocked: `wsl.exe` is denied by the host program blacklist and Windows has no cargo/rustc or aarch64 toolchain; no VM was launched and `MAPCOUNT_SLICE_PASS` is not claimed. Evidence: `experiments/FINALS-RUNS/20261110T1716Z/continue-r55-manual/`.

2026-11-11 (task book `docs/20261111/`): executed the offline portions only. t01 `BLOCKED_BUILD_CHANNEL` (build channel still blocked; PFN offline assertions 6/6, probe source prepared but not compiled). t02 `DESIGN_ONLY` (PSS/renderer/host-side designs). t03 `NOT_STARTED_FORMAL_MEASUREMENT` (baseline provenance partial, measurement contract draft). No QEMU launched, no candidate built, no formal samples. Evidence: `experiments/FINALS-RUNS/20261111T0350Z/`.

2026-11-11 13:28: WSL channel restored. Built `artifacts/xk-mapcount-slice-6.bin` (SHA-256 `0a2123f9…`, `MAX_FRAMES 0x140000`, Rust 1.95.0) and compiled the aarch64 probe `guest/xkroll6_test`. Two A-line QEMU sessions run and cleaned up (0 left). Runtime PFN coverage PASS (`tracked_frames=1310720`, high PFNs legal zero, 1310720 OUT_OF_RANGE); shared/COW 2→1→0 and sparse hole[0] 1→0→0 PASS. Three real gaps remain: child PTE removal cannot be proven from userland, sparse hole[1] PFN 275546 count stayed 1 after both unmaps, and no high frame was mapped 0→1→0. Device attribute predicate and identity-bound injection are still unimplemented. Verdict `PARTIAL_READY`; `MAPCOUNT_SLICE_PASS` NOT claimed. Evidence: `experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t01/guest-runs-summary.json`.

2026-11-11 13:33: independent acceptance written at `docs/20261111/acceptance-review-t01.md` (25 machine checks, `PARTIAL_READY`, no FAIL but 1 GAP + 1 NOT_PROVEN + 2 NOT_IMPLEMENTED). Next-step plan at `docs/20261111/04_slice7_taskbook.md`: slice-7 must locate the sparse per-frame unmap gap, move child-PTE proof into the kernel, pass PTE attributes to add/sub, bind injection identity atomically, and add a high-frame allocation path before any further VM runs.

2026-11-11 13:56: executed `docs/20261111/04_slice7_taskbook.md`. Built `artifacts/xk-mapcount-slice-7.bin` (8,560,418 B, SHA-256 `6c61ac6a…`, Rust 1.95.0) with 10 kernel changes: add/sub carry PagingFlags and exclude DEVICE/UNCACHED, per-frame unmap event ring, max_seen_pfn, rollback event carrying new_pgtbl.query() per installed VA, atomic one-shot injection, `xk-unmap-events` procfs node; probe `xkroll7_test` adds reuse/rss. Two VM sessions used (guest-b1/guest-b2, QEMU 0 after). 36 CHK with only 1 FAIL each: kernel-side child PTE proof PASS (`child0_present=0`), both sparse holes 1→0→0 PASS, shared/COW, RSS and frame reuse PASS. The single FAIL is `RE7_FREE i=7 pfn=275234 rc=0 count=1` — a legal non-zero, so the probe's absolute-zero assertion is too strong; no third VM run allowed. Verdict `PARTIAL_READY`; `MAPCOUNT_SLICE_PASS` still NOT claimed. Device PTE test, injection identity binding, high-frame 0→1→0 and allocator regions remain open. Evidence: `experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t01/slice7-runs-summary.json`.

2026-11-11 14:35: slice-7 acceptance at `docs/20261111/acceptance-review-t04.md` (31 machine checks, no FAIL). Next plan `docs/20261111/05_slice8_taskbook.md`: reuse delta assertion, address-space-bound injection, device-attribute PTE measurement with an attribute-flip control, allocator regions and a diagnostic high-frame allocator, plus fixing the stale probe-runtime parser. MAPCOUNT_SLICE_PASS is still not claimed.

2026-11-11 17:30: executed `docs/20261111/05_slice8_taskbook.md`. Built `artifacts/xk-mapcount-slice-8.bin` (8,560,418 B, SHA-256 `1bde96b0…`) with 7 kernel changes: injection bound to child page-table root with atomic one-shot, `mapcount::diagnostics()` exercising DEVICE exclusion and a >=4GiB PFN through add/sub, `xk-diag` procfs node; probe reuse assertion changed to a before/after delta; probe-runtime parser fixed. Three QEMU launch attempts: one host-side `cannot set up guest memory` failure (no VM session, evidence preserved) and two valid sessions (`guest-c1-retry`, `guest-c2`), each 44 CHK / 0 FAIL, `ALL9_END`, QEMU 0 after. Acceptance at `docs/20261111/acceptance-review-t05.md`: 29 machine checks, no FAIL, verdict `PARTIAL_READY`, `MAPCOUNT_SLICE_PASS` NOT claimed. Remaining gaps are evidence-form only: real device PTE with attribute flip, a second process mapping the same VA while armed, a real >=4GiB user mapping, and `xk-ram-regions`. Evidence: `experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t01/slice8-runs-summary.json`.

2026-11-11 17:42: wrote `OVERVIEW-20261111.md` (rebuilt competition overview: scoring points, stage requirements, final goal, current evidence base incl. the voluntary advanced challenge and the performance-measurement Q&A) and `docx/20261111/06_slice9_taskbook.md` (next-step task book: real device PTE, same-VA isolation process, real high-frame mapping, `xk-ram-regions`). No new build or VM run in this step.

2026-11-11 17:51: user corrected the typo — `06_slice9_taskbook.md` moved from `docx/20261111/` to `docs/20261111/`; the empty `docx/` tree was removed. Updated `docs/20261111/README.md`, `OVERVIEW-20261111.md` and the task book's own relative links. Now executing task book 06 (slice-9).

2026-11-11 18:12: executed `docs/20261111/06_slice9_taskbook.md`. Built `artifacts/xk-mapcount-slice-9.bin` (8,576,802 B, SHA-256 `1c197f2f…`, 7 kernel changes: real populated linear PTE mapping, `xk-device-pte`, `xk-alloc-high`, `xk-ram-regions`, `target_aspace` report, peer probe mode). First VM (`guest-d1`) 49 CHK / 5 FAIL: injection identity was bound by the first matching caller, so the same-VA peer consumed it and its failed fork leaked per-frame counts; M also conflated hole and table-external PFNs. Eight located fixes rebuilt as `xk-mapcount-slice-9b.bin` (SHA-256 `c5f42305…`): arm-time parent-page-table identity binding, strict identity check, sticky `target_aspace`/`last_hit_aspace`, real in-table RAM gap classification. Second VM (`guest-d2`) 50 CHK / 3 FAIL: K/M/N/L all PASS — real DEVICE PTE `0x3b` 0→0→0 with same-VA normal flip `0xb` 0→1→0, real >=4GiB frame paddr `0x100000000` 0→1→0, three distinguishable PFN classes, 9 RAM regions matching DTB, peer fork OK and `target_aspace == last_hit_aspace`. Remaining FAILs are a stable kernel per-frame unmap decrement gap: sparse hole[1] PFN 275319 stays at count=1 after both unmaps and reuse frame PFN 275405 `before=1 after=1`. Verdict `PARTIAL_READY`; `MAPCOUNT_SLICE_PASS` NOT claimed; 2/2 VM sessions used, QEMU 0, no third run. Independent acceptance `docs/20261111/acceptance-review-t06.md` (81 machine checks, 0 FAIL / 2 WARN); delivery in `experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t01/slice9-round/`. Task book 02 PSS measurement remains blocked.

2026-11-11 18:30: acceptance follow-up + next-step planning (no new VM run). Offline root-cause analysis written to `slice9-round/unmap-gap-analysis.md`: the leak path is `remove_mapping_range → PrivateBackend::unmap → unmap_private_object_range → unmap_sparse_region → unmap_sparse_table → mapcount::sub`, and `mapcount::sub` only runs for leaf entries with `is_present()`; unused / non-present / non-table entries are skipped silently with no event, which explains a residual count after the PTE is cleared. Next task book `docs/20261111/07_slice10_taskbook.md`: add a map-side event ring and skip-reason instrumentation first, read the PTE back from the probe, then fix by located cause; two VM sessions, `MAPCOUNT_SLICE_PASS` only when all six standards pass. Candidate SHA-256 referenced by task book 07 verified against `slice9b-build/build-manifest.json` and the actual bin.

2026-11-11 18:52: executed `docs/20261111/07_slice10_taskbook.md`. Built `artifacts/xk-mapcount-slice-10.bin` (8,580,898 B, SHA-256 `83a11bdc…`) with O/P/Q observation-only changes: map-side event ring + `xk-mapcount` counters, `unmap_sparse_table` skip-reason events + `xk-unmap-skips`, `xk-diag-reset` stage windows, probe PTE readback and histograms. First VM (`guest-e1`) 49 CHK / 2 FAIL: `SP10_PTE i=1 va=0x4000 present=0 count=1` proves the PTE is gone but the count persists, while `skip_stale=0 / skip_non_table=0 / skip_walk_error=0` rules out all three unmap_sparse_table skip branches. Located-fix R added `mapcount::sub` before `entry.clear()` in `PageTableMut::protect(empty flags)` and rebuilt `xk-mapcount-slice-10b.bin` (SHA-256 `74311325…`). Second VM (`guest-e2`) 50 CHK / 3 FAIL: the R fix is INEFFECTIVE — both sessions show identical `map_events_total 233→251`, `skip_unused 392→394` and the same sparse failures, so that branch is not on the path; no negative/double subtract introduced. K/L/M/N regression all PASS (`0x3b 0→0→0` / `0xb 0→1→0`, real >=4GiB `0x100000000 0→1→0`, peer fork OK, identity match, shared 2→1→0, RSS 352→400→368). Global event rings were flooded by boot-time mappings (`map_events_total=1620`, `skip_events_total=8415`) and `tail -50`, so per-VA add/sub pairing (standard 7) could not be established. Verdict `PARTIAL_READY`; `MAPCOUNT_SLICE_PASS` NOT claimed; 2/2 VM sessions used, QEMU 0. Independent acceptance `docs/20261111/acceptance-review-t07.md` (52 machine checks, 0 FAIL / 2 WARN); delivery in `experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t01/slice10-round/`. Task book 02 PSS measurement remains blocked.

2026-11-11 19:00: acceptance summary + next-step planning. **VM session limit removed by the user**: new `docs/20261111/EXECUTION-RULES.md` states VM sessions are unlimited from now on (each still needs a purpose, unique output dir, `-snapshot`, preserved launch denominator, QEMU=0 afterwards); historical task books keep their original "max 2 sessions" wording as a record of the constraint in force at the time. `00_overview.md` and `docs/20261111/README.md` updated, including a current verdict table (slice-6/7/8/9/9b/10/10b all `PARTIAL_READY`, `MAPCOUNT_SLICE_PASS` never claimed). Next task book `docs/20261111/08_slice11_taskbook.md`: slice-11 replaces global event rings with a PFN-scoped trace (`xk-trace-pfn`, independent 64-slot ring covering map/unmap/sparse/replace/replace_if_same/protect), probe arms tracing on the failing PFNs before unmap, then fixes the located path; baseline is `/home/xitoulaoxi/xk60` WITHOUT the ineffective slice-10b R patch. No VM run in this step.

2026-11-11 19:32: executed `docs/20261111/08_slice11_taskbook.md` with unlimited VM sessions. Built `artifacts/xk-mapcount-slice-11.bin` (8,580,898 B, SHA-256 `b98c04ed…`) from `xk60` with 20 S/T observation changes: add/sub carry path tags into an independent PFN/VA-scoped 64-slot trace ring covering map/unmap/unmap_sparse_table skips/replace/replace_if_same/protect; `xk-trace-pfn` + `xk-trace-va` nodes. Ran **22 VM sessions** (all `-snapshot`, unique dirs, QEMU 0). Key chain: baseline `guest-h1/h2` (slice-10 kernel + old probe) 3/2 FAIL; control `guest-g1..g3` (slice-11 kernel + old probe) 2/3/3 FAIL proving no kernel fix; `guest-f1..f4` and `guest-k1..k2` 0 FAIL but caused by observer effect (in-probe procfs writes changed allocation and masked the phenomenon); `guest-j1..j3` (trace armed by driver before probe start) reproduced 3 FAIL WITH a complete trace showing `seq=23 path=3 va=0x4000 pfn=275456 before=1 after=0` — the sub was correct. `guest-m1` showed `SP11_AFTER1 hole=275547:0` then `SP11_AFTER2 hole=275547:1`: the global per-frame count rebounded between unmaps because another mapping reused the freed frame. **Root cause: assertion scope error, not a kernel accounting leak.** V fix changed the probe (`xkroll11e_test`) to judge by strict once-only sub evidence (`nsub=1, before=1 after=0`), which is stricter than count==0 because it also proves the second unmap does not subtract twice; the kernel accounting code was NOT modified. Final `guest-n1..n4`: 50/50/50/49 CHK, all 0 FAIL, with the count residuals still present in raw output. Ten standards all PASS; verdict `MAPCOUNT_SLICE_PASS`, `mapcount_slice_pass=true`; task book 02 PSS measurement UNBLOCKED. Independent acceptance `docs/20261111/acceptance-review-t08.md` (86 machine checks, 0 FAIL / 1 WARN) includes a mandatory scope-note that must be cited with the PASS. Formal three-arm sampling still HOLD, 0/15 valid samples, renderer NO_SAMPLE.
2026-11-11 20:01: independent re-confirmation of slice-11 (`build/20261111/confirm_slice11.py`) re-derived the verdict from raw console logs: 22/22 checks PASS, `CONFIRMED=True`, `MAPCOUNT_SLICE_PASS` upheld. Passing basis is guest-n1..n4 (49-50 CHK / 0 FAIL) plus guest-j1..j3 localisation originals; counter residue is still visible, so the PASS is trace-based and not a masked zero. One self-inflicted checker bug fixed (33 guest dirs include earlier rounds, not the 22 slice-11 sessions). Evidence `slice11-round/acceptance-confirmation.json`. Synced `OVERVIEW-20261111.md`: section 7.4 now covers slice-6..slice-11 with the slice-11 SHA-256, adds the mandatory scope-change warning (no kernel accounting bug was ever fixed), section 8 drops the closed mapcount blocker and adds 'trace switch vs performance candidate', section 10 evidence map updated. Next task book written at `docs/20261111/09_pss_and_renderer_taskbook.md`: smaps_rollup/Pss, renderer serial marker, and mandatory trace-off performance candidate whose mapcount correctness is proven by the 32/16/32 KiB shared-page split instead of trace. No VM launched in this step.

2026-11-11 20:29: executed `docs/20261111/09_pss_and_renderer_taskbook.md`. Built `artifacts/xk-pss-slice-12.bin` (8,589,090 B, SHA-256 `8e40daac…`, Rust 1.95.0) from `xk62` with 12 kernel changes: TRACE_ENABLED default-OFF gate on four diagnostic event rings + `xk-trace-on`; read-only present-leaf page-table walker; `MmSpace::pss_region` and Linux-compatible `/proc/<pid>/smaps_rollup` with Pss and XkCountMissing; `xk-pss-region-<start>-<end>` node. Five VM sessions (p1/p2 PSS split, p3 trace-ON regression 50 CHK/0 FAIL with 141 trace events, p4/p5 graphical engineering smoke). Shared-page split 32/32 -> 32/16 -> 32/32 -> 0 KiB reproduced twice, count_missing=0. Two smoke sessions read the real PSS object (12 member processes incl. Xorg/JWM, 5 rounds, incomplete=0, peak 508837/509405 kB, trace_enabled=0). Verdict `PARTIAL_READY`: renderer completion marker remains `NO_SAMPLE` (only creation-instant XK_RENDERER_ARM, which task book forbids as a marker) and the R55 memory gate was not run for lack of NET_T0/loadEventEnd CDP anchors. 31 machine checks / 0 FAIL; `PSS_CAPABILITY_READY` NOT claimed; formal three-arm HOLD, samples 0/15. Evidence `experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t01/pss-round/`, acceptance `docs/20261111/acceptance-review-t09.md`.

2026-11-11 20:36: independent re-confirmation of slice-12 (`build/20261111/confirm_slice12.py`) re-derived task book 09 from raw consoles: 40/40 PASS, `PARTIAL_READY` upheld. Confirms exact 32/16/32 KiB splits in p1/p2, trace_enabled=0 on the performance candidate, trace-ON regression with real trace events in p3, two graphical smoke sessions (12 members incl. Xorg/jwm, 5 rounds, incomplete=0), no XK_RENDERER_READY anywhere (only creation-instant ARM), memory gate not claimed, delivery complete, QEMU 0. Synced OVERVIEW evidence lines + acceptance-review-t09.md. Next task book `docs/20261111/10_renderer_marker_and_gate_taskbook.md`: guest-side stdlib CDP client (python3-minimal via apt, no third-party libs), XK_RENDERER_READY with nonce/stat22/role/frame/loader cross-checks and both negative cases, NET_T0/loadEventEnd anchors wired into the R55 gate, two repeated smoke sessions; only then PSS_CAPABILITY_READY and 03. No VM launched in this step.

2026-11-11 21:30: executed `docs/20261111/10_renderer_marker_and_gate_taskbook.md` with the slice-12 kernel reused (no kernel change). Seven VM sessions: two CDP channel probes, two localisation failures (excluded from the passing basis), two qualifying smoke sessions (guest-s3/s4), one no-renderer negative. IMPLEMENTATION DEVIATION (recorded, not hidden): the guest has no python3/apt/apt-get/dpkg/curl/gcc, so the task book's Python stdlib client was unreachable; a statically linked aarch64 C CDP client (`build/20261111/renderer/xkcdp13.c` -> `guest/xkcdp13`, libc only, self-implemented WebSocket) runs inside the guest and prints XK_RENDERER_READY itself. Completion point is document.readyState==complete plus renderer role, /proc stat22, main frame and loaderId; s3 pid=332/stat22=5308 matches PSS member 332:chromium:st5308, s4 pid=353/stat22=5742. Both negatives pass (no renderer -> 0 markers; forged nonce rejected). NET_T0 unique, loadEnd from page performance, 178/179 12-column memory rows, memory_gate.py and run_protocol_v4.ps1 offline replay both valid with empty reasons. Peak PSS 448662/448774 kB (engineering smoke only). Verdict `PSS_CAPABILITY_READY`, 19 machine checks / 0 FAIL, 6/6 standards; formal three-arm sampling is unlocked but NOT started (HOLD, 0/15). Evidence `experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t01/renderer-round/`, acceptance `docs/20261111/acceptance-review-t10.md`.

2026-11-11 21:48: independent re-confirmation of task book 10 (`build/20261111/confirm_slice13.py`) re-derived the result from raw consoles and gate artefacts: 32/32 PASS, `PSS_CAPABILITY_READY` upheld (guest marker identity, PSS member pid+starttime match, one real marker per session, forged nonce rejected, no-renderer negative, unique NET_T0, memory_gate valid with empty reasons, supervisor valid_sample with empty anchor_reasons, 178/179 memory rows, Xorg/JWM members, trace_enabled=0, kernel reused). Synced OVERVIEW section 7.7 and acceptance-review-t10.md. Next task book written at `docs/20261111/11_formal_measurement_and_delivery_taskbook.md`: baseline tag, formal three-arm >=15 valid samples with four-metric medians/ranges, <=3 optimisations vs the first runnable baseline, three fault classes with a one-shot entry, final-combination F2/F4/cold-start/clean-rebuild, delivery freeze and rehearsal. No VM launched in this step.

2026-11-11 23:50: executed `docs/20261111/11_formal_measurement_and_delivery_taskbook.md`. Stage A (baseline/asset inventory) and the stage B tool chain are done: `build/20261111/run_formal_vm.py` (per-arm NET_T0 uniqueness, R55 gate via `build/r51/memory_gate.py` with loadEnd+20s coverage, PSS rounds/members/incomplete, renderer pid+starttime membership, trace-off, environment fingerprint, failure denominator), `build/20261111/summarize_formal.py` (recomputes from frozen artefacts, writes four-metrics.json), and a static aarch64 CDP client with readiness gates (`guest/xkcdp19`). First-frame policy changed: the timestamp now comes from the page's `first-contentful-paint` anchored to the host clock at NET_T0, with one final screendump as pixel proof; per-second framebuffer polling starves this guest (PPM at 3 MB/s froze it outright, higher-rate PNG provoked a network-service crash) and was withdrawn.

Formal sampling is BLOCKED, not short: 17 sessions, zero countable samples (0/15). Signature histogram: completion_not_confirmed 6, driver_never_finished 5, version_http_failed 2, no_driver_start 2, completed 2. The page target exists, the window maps and Chromium processes are up, but the main frame stays on the initial empty document and loadEventEnd stays 0. Two sessions before 22:20 did complete (page_load 14.9008 s and 16.2093 s; renderer_create 92.148 s; peak PSS 449174 and 450090 kB; both R55 gates valid) but are excluded because its first-frame value was lost to a tooling defect (py launcher picked an interpreter without Pillow). The stall is not the harness: the same kernel, disk, page, and QEMU, and the exact t10 client+driver, reproduce it (23:38). Single-threaded TCG and smp=2 were each tried once without success; smp=2 and single-thread both let Chromium finish starting (PSS 426-445 MB) yet navigation still never committed. Not claimed as a kernel defect - only located inside the CDP boundary.

Verdict `FORMAL_MEASUREMENT_BLOCKED`: no medians, no ranges, no optimisation quantification, no qualification-line or ranking points, no diagnostics positives, no final regression. Stages C/D/E/F not started. Evidence `experiments/FINALS-RUNS/20261111T0350Z/continue-20261111-t03/measure/` (four-metrics.json, blocker.json, attempt-signatures.json, attempts/*/) and `attempts.jsonl`; acceptance `docs/20261111/acceptance-review-t11.md`.

2026-11-11 23:58: independent acceptance of task book 11 (`build/20261111/confirm_t11.py`) = 28/28 PASS, 0 FAIL, product `measure/acceptance-confirmation-t11.json`. It re-derived every session signature from the raw consoles, re-counted real completion markers (forged lines excluded), re-ran the gate checks and compared them with the summary: `FORMAL_MEASUREMENT_BLOCKED` confirmed, `task_book_11_completed=false` (0/15 countable samples, stages C-F not started). The two early sessions (page_load 14.9008 s / 16.2093 s, peak PSS 449174 / 450090 kB, both gates valid) stay excluded for tooling defects. No metrics, no optimisation claim, no qualification-line or ranking points. Synced OVERVIEW section 7.8/10 and docs README (also fixed a stale 'single complete session' wording). Next task book written: `docs/20261111/12_navigation_stall_isolation_taskbook.md` - no-VM evidence alignment (A/B classification, first divergence), at most four discriminating single runs (repeatability, http-served page, in-guest file readability, no-overwrite page), and the three-arm batch only unlocks after two consecutive valid samples on one configuration. No VM launched in this step.

2026-11-12 01:08: executed `docs/20261111/12_navigation_stall_isolation_taskbook.md`. Verdict `NAVIGATION_STALL_OPEN`: seven probe sessions, zero valid samples, so the three-arm batch stays locked and no metric is claimed. Stage 1 (no VM) split the 17 legacy sessions into completion_not_confirmed 6 / A_functional_no_commit 3 / B_progress_stall 2 / version_http_failed 2 / no_driver_start 2 / completed 2, and located the first divergence at the evaluate return value (14900.8 ms vs 0). Page-file state: the image has NO page under /usr/share/kiosk/official (total 0); every run writes 5730 bytes over wget, so the no-overwrite probe was not applicable.

The important correction: the page DOES load. In probe-progress-01 the /json/list endpoint carried the official title and the file URL at t=55 s while the CDP client had been stuck since about t=30 s on the browser-level WebSocket and was killed by timeout at 150 s. The blocker is therefore the CDP transport plus the client sampling too early, not a navigation that never commits. Browser thread samples (5 rounds, 27-29 threads) show S/R only, never D, and wchan is not exposed, so no uninterruptible kernel block was observed - which is not the same as proving the kernel healthy. Neither the file:// read path nor the HTTP channel was judged: the HTTP probe hung on the transport before the channel mattered. The /json/list vs /proc contradiction is open - a page target exists while 60 s of polling found no --type=renderer, and the C-side /proc scan itself blocks.

Tooling added: build/20261112 analysis scripts (align, divergence, page-file, findings, verdict), guest/xkcdp23 (bounded connect), xkcdp27/28 (renderer pid from /proc or argv), drivers xk-main23..30 with a hard 150 s client timeout so one handshake can no longer eat a session. Task book 11's 0/15 and `FORMAL_MEASUREMENT_BLOCKED` are unchanged and its wording was annotated. No VM is running. Next task book: `docs/20261111/13_transport_hardening_taskbook.md`.

2026-11-12 02:10: executed `docs/20261111/13_transport_hardening_taskbook.md`. Verdict `TRANSPORT_HARDENED` with reservations. The transport path now repeats: `probe-complete-01` and `probe-complete-02` are both complete samples (page_load 14613.5 / 14503.4 ms, FCP 14264.0 / 14352.0 ms, renderer_create 116.455 / 116.934 s, peak PSS 450554 / 449018 kB, pid/stat22 349/5377 and 336/5250 both present in the PSS member list, R55 gate valid with 107 rows each, exactly one real marker, trace off). Offline parser/boundary tests are 14/14 against real DevTools fixtures.

Three client defects were proven, not guessed: the readiness check matched the literal `"type":"page"` while Chrome emits `"type": "page"`; the parser only walked top-level array elements and therefore missed the nested `result.processInfo` renderer object; and there was no `pid>0` guard, which let `probe-transport-05` print a marker with pid=0/stat22=NA. That session was invalidated, recorded in the denominator, and both the client and the runner now refuse such a marker. Also confirmed: this Chromium has no process whose cmdline carries `--type=renderer` (ps shows zygotes), so renderer identity must come from CDP processInfo, not a command-line scan.

Reservations: `Sec-WebSocket-Accept` is not validated (only 101 plus the Upgrade header); the host reference client works against host Chrome but every guest attempt via hostfwd failed at /json/list, recorded as `HOST_FORWARD_UNAVAILABLE`, so no causality was inferred from it; the file:// versus http comparison was not repeated. The two complete samples are PROBE_NAVIGATION, counted=false, so task book 11's 0/15 and `FORMAL_MEASUREMENT_BLOCKED` remain historic fact; only the measurement path is unblocked. No kernel change, no QEMU left running.

2026-11-12 02:45: independent acceptance of task book 13 = 34/34 PASS, `TRANSPORT_HARDENED` upheld, product `measure/acceptance-confirmation-t13.json`. Both complete probes re-derived from raw consoles with one real marker each, forged lines excluded, verified pid/stat22 present in the PSS member list, four non-null metrics, 5 PSS rounds, trace off, valid R55 gates and non-blank screendumps. The pid=0 false positive stays invalidated. First review found two probe appenders had both allocated seq=22; only the duplicate index was repaired with a `seq_repair` note, experimental content unchanged. Reservations remain: Accept not validated, host reference unavailable, http channel not retried. Synced OVERVIEW section 7.10/10 and README. Next task book `14_formal_three_arm_sampling_taskbook.md` written. No VM launched in this step, QEMU=0.

2026-11-12 10:42: executed `docs/20261111/14_formal_three_arm_sampling_taskbook.md`. Verdict `BATCH_PAUSED`, formal valid samples 1/15 (before 1/5; control and preload not started). Stage A closed: SHA1/Base64 Sec-WebSocket-Accept validation with the RFC 6455 vector plus wrong-key and determinism cases, and the parser suite, 18/18 offline PASS; arm differences implemented (control sleeps 5 s before launch, preload reads the page and the Chromium binary and prints its cost). The single countable sample is formal-before-01: page_load 21354.3 ms, FCP 19888.0 ms, first frame 82.358 s, renderer 132.213 s, peak PSS 471540 kB, pid 375/stat22 6523 present in the PSS member list, one real marker, R55 gate valid with 100 rows.

formal-before-02 then failed three times - two page-WebSocket evaluate failures and one 120 s wait with loadEventEnd=0 - so per the task book the batch paused and control/preload were not started. A 10 s wait was already extended to 120 s and did not fix it. All failures are kept in attempts.jsonl with counted=false; the only valid sample was added with counted=true. Independent re-confirmation is 19/19 PASS in `measure/acceptance-confirmation-t14.json`. No median, range, optimisation, qualification-line or ranking claim is made; the n=1 median in four-metrics is mechanical and must not be quoted. No kernel change, QEMU=0.

2026-11-12 11:04: acceptance re-run confirms 19/19 PASS for task book 14; `BATCH_PAUSED` with one valid formal sample remains. Only the accepted items are in OVERVIEW: offline Accept/parser 18/18, arm differences, and the one complete formal-before-01 (page_load 21354.3 ms, FCP 19888.0 ms, first frame 82.358 s, renderer 132.213 s, peak PSS 471540 kB, pid/stat22 in PSS, gate valid). Next task book written: `docs/20261111/15_page_completion_root_cause_taskbook.md`. It separates guest stall, Chromium stall, DevTools loss, client logic and late completion, then uses at most four diagnostics plus two confirmations before any three-arm batch resumes. No VM launched in this step.

2026-11-12 12:04: executed `docs/20261111/15_page_completion_root_cause_taskbook.md`. Verdict `PAGE_COMPLETION_OPEN`; diagnostics used 2, confirmations 1. Stage A showed both formal failures keep the main frame on the empty document (url ':') while 13 Chromium PSS members exist, so the process is present. `diag-stall-01` watched 120 times at 2 s intervals: `/json/list` carried the official URL from t=2 s, but the title stayed empty and the frame stayed empty for 240 s -> CHROMIUM_STALL. `diag-no-gpu-01` with only `--disable-gpu` did complete (page_load 26309.3 ms, FCP 84.605 s), but the watchdog pushed the session past 400 s and PSS was not sampled, so it is a strong hint, not a root cause. `probe-stability-01` under the same config failed at `renderer_role_unconfirmed`: the page WebSocket connected but the browser-level processInfo was unusable. No stable pair, so the three-arm batch remains paused at 1/15. All three sessions are counted=false; independent confirmation is 14/14 in `measure/acceptance-confirmation-t15.json`. No kernel change, QEMU=0.

2026-11-12 12:14: re-confirmed task book 15 acceptance (14/14 PASS) and merged only accepted items into OVERVIEW: empty-document stall with 13 Chromium PSS members, the one --disable-gpu completion, and the failed confirmation due renderer_role_unconfirmed. Next task book `docs/20261111/16_pid_identity_and_gpu_stability_taskbook.md` written: pid identity must be cross-checked by CDP target association and process-tree/PSS evidence so the browser WebSocket is no longer a single point of failure; at most 2 diagnostics plus 2 confirmations, with PAGE_COMPLETION_STABLE only after two consecutive complete samples. No VM launched in this step, QEMU=0.

2026-11-12 12:28: executed `docs/20261111/16_pid_identity_and_gpu_stability_taskbook.md`. Verdict `PAGE_COMPLETION_OPEN`, reason `PID_DEPENDENCY_OPEN`; diagnostics 2, confirmations 0. Offline pid-source tests 7/7 PASS. diag-pid-01 removed the browser WebSocket and the page completed (loadEventEnd 27822.7 ms), but the process-tree candidate pid=1038 was short-lived and stat22 was unreadable, so the marker was refused. diag-pid-02 was a complete valid diagnostic sample (page_load 17434.5 ms, pid 355/stat22 6001, R55 gate 104 rows), but the PSS file had no member rows at selection time and pid came from SystemInfo.getProcessInfo over the browser WebSocket, so browser-WS independence was not established. The two-diagnostic budget is exhausted; no confirmation runs were started. Both are counted=false; task book 14 remains 1/15 and BATCH_PAUSED. Independent confirmation 12/12 in `measure/acceptance-confirmation-t16.json`. No kernel change, QEMU=0.

2026-11-12 13:08: continued task book 16 after the diagnostic budget was lifted. Host Chrome proved `SystemInfo.getProcessInfo` is browser-target-only, so page-WS substitution is impossible. Thread-name pid selection attempts either stalled the guest or selected a network-service process; a 90 s polling variant itself caused a 400 s timeout. Reverting to the verified `xk-main43` path (--disable-gpu, browser-WS processInfo plus PSS member cross-check) produced two consecutive complete samples: probe-gpu-stable-01 page_load 17192.0 ms, first frame 67.569 s, renderer 144.559 s, PSS 393966 kB; probe-gpu-stable-02 18266.8 ms, 67.694 s, 144.744 s, 395306 kB; both R55 gates valid. Final verdict `PAGE_COMPLETION_STABLE` with qualifier `WITH_BROWSER_WS_PID_DEPENDENCY`; browser-WS independence and GPU root cause remain open. --disable-gpu is not yet the formal baseline; adopting it requires a separate task book and a full three-arm restart. All probes counted=false, formal 1/15 unchanged, independent confirmation 16/16, QEMU=0.

2026-11-12 13:16: task book 16 final acceptance re-run = 16/16 PASS. Accepted items are in OVERVIEW: `PAGE_COMPLETION_STABLE` with `WITH_BROWSER_WS_PID_DEPENDENCY`, two consecutive complete --disable-gpu probes, host-Chrome proof that page-WS cannot provide processInfo, and the open browser-WS dependency. Next task book written: `docs/20261111/17_formal_baseline_three_arm_restart_taskbook.md`. It freezes --disable-gpu as a new baseline, uses a separate t03-gpu root, and restarts before/control/preload with at least 5 valid samples per arm, without a session quota; old samples must not be mixed and same-reason consecutive failures require review before continuing. No VM launched in this step.

2026-11-12 14:26: executed `docs/20261111/17_formal_baseline_three_arm_restart_taskbook.md`. Verdict `FORMAL_BATCH_COMPLETE`. The --disable-gpu baseline was frozen in `continue-20261111-t03-gpu/` with all offline gates passing (18/18, 7/7, 16/16); old samples were excluded. 16 attempts produced 15 valid samples: before 5/6 (one guest_progress_stall retained), control 5/5, preload 5/5. Four-metric medians [min,max]: before first frame 66.891 [66.570,67.298] s, page 16937.1 [16689.3,17322.3] ms, renderer 144.320 [142.511,145.636] s, PSS 394094 [393930,396474] kB; control 76.829 s, 17235.4 ms, 154.712 s, 394078 kB; preload 62.535 s, 15038.5 ms, 150.652 s, 394655 kB. Descriptive statistics only; no optimisation percentage, qualification-line or ranking claim. Independent re-confirmation from raw serial logs is 14/14 PASS. Browser WebSocket pid dependency and GPU root cause remain open. No kernel change, QEMU=0.

2026-11-12 15:45: re-confirmed task book 17 acceptance (14/14 PASS). OVERVIEW keeps only accepted items: `FORMAL_BATCH_COMPLETE`, 15/15 valid samples under the frozen --disable-gpu baseline, four-metric statistics, and the retained browser-WS/GPU limitations. Next task book written: `docs/20261111/18_preload_optimization_and_diagnostics_taskbook.md`. It separates preload-versus-control from preload-versus-before, requires five new valid preload samples in a separate t04-preload root, and adds crash/stall/leak diagnostics. No attempt quota, but two consecutive same-signature failures must be reviewed before continuing. No VM launched in this step.

2026-11-12 16:33: executed `docs/20261111/18_preload_optimization_and_diagnostics_taskbook.md`. Verdict `PARTIAL_READY`. Stage A wrote `preload-optimization-analysis.json` with separate preload-vs-before and preload-vs-control comparisons, preload cost 0-1 s, and first-runnable baseline evidence PARTIAL, so no official optimisation percentage is claimed. Stage B ran five consecutive valid preload samples in the independent `continue-20261111-t04-preload/` root: medians first frame 61.904 s, page load 14581.2 ms, renderer 149.816 s, peak PSS 394434 kB, all R55 gates valid. Verdict `OPTIMIZATION_REPRODUCED` with qualifier `WITHIN_BATCH_ONLY`. Stage C has two stall timelines and five PSS time series; crash diagnosis remains NOT_IMPLEMENTED after SIGSEGV left the browser alive (with ptrace unimplemented) and a SIGKILL session had no browser pid. Independent confirmation 12/12; overall PARTIAL_READY only because crash diagnosis is open. Formal driver restored to xk-main43, no kernel change, QEMU=0.

2026-11-12 16:52: re-confirmed task book 18 acceptance (12/12 PASS). Accepted items are in OVERVIEW: `OPTIMIZATION_REPRODUCED` with qualifier `WITHIN_BATCH_ONLY`, five new valid preload samples, stall/leak diagnostics, and explicit `NOT_IMPLEMENTED` crash diagnosis. Next task book written: `docs/20261111/19_crash_diagnosis_and_delivery_regression_taskbook.md`. It first requires a genuine Chromium crash chain or an explicitly blocked signal diagnosis, then closes the first-runnable baseline provenance, then performs a clean staging delivery regression with PNG/video and a <=5 s clean shutdown. No attempt quota, no official optimisation or ranking claim before the evidence closes. No VM launched in this step.

2026-11-12 18:03: D6-001 `kernel-keepalive.bin` is usable as the first-runnable baseline candidate. Identity chain is frozen: SHA 7eca45ac..., first-runnable tag 457e706..., and the same build ID 89facdbb... in the old stable serial and all five old before serials. In `continue-20261111-t05-baseline-keepalive/`, five baseline sessions completed under the current protocol: medians first frame 66.913 s, page load 16978.2 ms, renderer 144.035 s, all R55 gates valid. This closes only three comparable endpoints. The old kernel lacks smaps_rollup/Pss (explicit PSS_UNAVAILABLE) and returns stat22=0, so renderer identity uses CDP processInfo plus the process tree. The post-hoc tag and R24 alias conflict remain documented; clean-rebuild equivalence is NOT_PROVEN. Descriptive delta to the current preload reproduction is -7.49% first frame, -14.12% page load, +4.01% renderer, not an official optimisation claim. Independent confirmation 16/16. Next task book 20 written for official before/after closure and final delivery, with no attempt quota. No kernel changes; QEMU=0.

2026-11-12 20:59: executed `docs/20261111/20_official_baseline_and_score_maximization_taskbook.md`. Verdict `DELIVERY_READY`. Stage A closed the first-runnable baseline: clean rebuild from tag 457e706... rc=0, same Image size, functional smoke 67.108 s / 17641.9 ms / 144.192 s; source equivalence is functional, not bitwise; R24 exact binary 8253a4cc... unobtainable and documented. Stage B recomputed 5+5 official before/after samples: first frame -7.49%, page load -14.12%, renderer +4.01%; current candidate before -> preload -6.51% / -11.21% / +4.39%; 15% tier not reached, only 5% band evidence; PSS and stat22 remain NOT_COMPARABLE.

Stage C: F2 14/14 after preserving four distinct failure causes, F4 10/10 loads over 1800.36 s, 20 unique cold starts from 23 attempts, CDP Browser.crash made browser pid 142 exit with crashpad and serial evidence; stall and leak diagnostics preserved. Clean staging `submission/local-finals-t20/` has a 2 GiB working-copy disk with official pages injected and hashed, one-click run.ps1, valid staging render 68.26 s / 17461.6 ms / 144.919 s / 394470 kB, final PNG, 16 s H.264 video, QMP quit shutdown 0.195 s with exit code 0.

Final materials: score.json (local 55-58/65, not official), benchmark-data.json, optimization.json, delivery-verify.json, manifest.json, 9 documents and 25 evidence entries. `submission/local-finals-t20/final_acceptance.py` recomputes from raw evidence: 31/31 PASS. `python tests/final_acceptance.py --dir submission/local-finals-t20`: ACCEPTED (8 checks). No kernel change, QEMU=0. Excluded: onsite ranking 16, defense 10, upstream PR 9 reported separately. Limitations: no crash minidump, F4 wrapper had a non-fatal UTF-8 reader-thread warning, browser pid still depends on browser-level CDP processInfo, --disable-gpu is a software fallback and not a proven GPU root-cause fix.

2026-11-12 21:15: independent taskbook20 re-acceptance passed again. Raw evidence recomputation is now 32/32 PASS and the default `python tests/final_acceptance.py` remains ACCEPTED (8 checks). The review found one arithmetic inconsistency: the declared local evidence range was 55-58/65 while the five breakdown rows sum to 55-57/65. Corrected the current score.json, delivery documents, OVERVIEW section 7.17, state.json and all generators to 55-57/65; added `E.score_arithmetic` and dynamic score-range checks so this cannot pass silently again. Historical STATE and memory entries are preserved unchanged. Accepted items remain F2 14/14, F4 10/10 over 1800 s, 20/20 cold starts, first-runnable 5+5 comparison with 5% band evidence only, CDP crash diagnostics, clean staging with 0.195 s QMP shutdown, PNG/video and delivery manifest. On-site qualification/ranking/defense, 15% optimisation, bitwise reproducibility, baseline PSS/stat22 comparability and crash minidump remain unclaimed. QEMU=0.

2026-11-12 23:03: executed and accepted `docs/20261111/21_measurement_audit_and_preload_taskbook.md`; verdict `ACCEPTED_KEEP_T20`. Stage A recomputed every denominator from raw ledgers: T17 16 attempts/15 valid, T18 5 formal plus 2 diagnostic probes, T20 baseline six ledger rows = five formal plus one protocol smoke with a separate clean-rebuild probe outside the ledger. Five baseline and five T18 samples share a valid official-page navigationStart -> loadEventEnd endpoint; the unrounded improvement is 14.1181%, still short of 15%. Twenty formal four-metric sessions have >=5 PSS rounds with incomplete=0; maximum R55 peak is 1,162,575,872 B and raw MemTotal-MemFree peak is 1,146,294,272 B, both below 1.5 GB. Baseline PSS and stat22 remain unavailable. Navigation Timing shows 74.5% of page load is responseEnd -> domInteractive, not preload I/O. Stage B tested one frozen variable: promote CJK fonts/fontconfig to the final preload read position. Five admissible samples per arm: page load 21,947.5 -> 22,007.1 ms (0.27% slower), preload cost 550 -> 7,173 ms, first frame +7.28%, end-to-end +3.58%, PSS -0.20%. Verdict `NOT_REPRODUCED`, replacement `KEEP_T20`; F2/staging/F4/20-start regression was not triggered, T20 manifest remains intact. All 13 formal attempts and four diagnostic probes are preserved; `old-01`/`old-03` startup stalls and `new-05` R55 sample-gap rejection remain in the denominator. Independent check 24/24. Optional controlled PSS-growth positive was not run. No kernel or T20 change; QEMU=0.

2026-11-12 23:34: created the independent精简 autonomous performance lab at `D:\x-kernel-dsh-bridge\submission\zcode-perf-lab\` for Zcode / GLM5.3flash, instead of letting it modify the original tree. The lab contains copies of the T20 kernel, 2 GiB disk, official pages, minimum guest and host tools, probe sources, and immutable baseline metadata. `ZCODE-TASKBOOK.md` permits repeated candidate experiments but forbids any overwrite or merge of T20; every improvement is retained only as an isolated candidate with `merge_allowed=false`. Candidates may edit their own driver/src/overrides, never shared assets, kernel, browser binary, official page or original `for github`. The toolchain enforces fresh `-snapshot` QEMU, unique nonce/ports, interleaved baseline/candidate sampling, PSS/R55 gates, failure denominator, QMP <=5 s shutdown and no automatic merge. `harness-smoke` passed a real isolated VM probe: page 14,804.6 ms, preload 503 ms, R55 valid, QMP clean, QEMU=0. This validates the lab only, not a performance gain. Original T20 remains unchanged. Overview next-step pointer and docs README synced.

2026-11-13T10:26:44.524983+00:00 TASKBOOK22-S1: S1.1 ACCEPTED 7/7 (manifest documents 9->10 by adding T22-README.md); S1.2 32/32 via new final_acceptance_t22.py (6 t20 hardcodes replaced, run.ps1 fixed); S1.6 run.ps1 RC=0 staging valid; T20 manifest/T22 disk+kernel hashes unchanged; S1.3-S1.5 PENDING pending structural finding (tests/ toolchain does not load T22 driver); QEMU=0; merge_allowed=false

2026-11-13T11:13:08.309704+00:00 TASKBOOK22-S1-partial: S1.3 F2 14/14 via f2-chain-t20c.ps1 (3 attempts, 2 tool/config failures preserved); S1.4 F4 PASS 10/10 loads / 1800.45 s / 62 heartbeats / 0 crashes; S1.5 cold-start-20 RUNNING; all QEMU calls -snapshot; T20+T22 assets unchanged

2026-11-13T11:45:23.865771+00:00 TASKBOOK22-S1.5: cold-start total 12 attempts / 10 valid / 2 invalid; two consecutive same-cause guest startup stalls (19:36, 19:42) with healthy host; STOPPED per taskbook rule, no further VM attempts, all evidence preserved

2026-11-13T11:50:04.849102+00:00 TASKBOOK22-S2.1: controlled V8 heap growth 0.46->153.05->0.43 MB pass=true; R55 offline replay 19/19 matched, positive_valid, over_budget rejected; two claims kept separate (gate is NOT a leak detector); QEMU=0

2026-11-13T11:55:09.087456+00:00 TASKBOOK22: S2.1 PASS (V8 heap positive + R55 19/19 boundary, separate claims); S2.2 ENVIRONMENT_LIMITED (ptrace ENOSYS 38, no minidump, no new VM); S2.3 diagnostics-guide.md; S4.2 acceptance-review-t22.md; S4.3 upstream 3 merged PRs, cap reached, no new PR; S3 gpu-root-cause.md diagnosis only; git commit + recycle-bin cleanup deferred; all assets unchanged

2026-11-13T12:04:45.219021+00:00 TASKBOOK22-REVIEW: independent review 23/23 PASS (REVIEW_ACCEPTED); one self-corrected review-script bug recorded; S2.2 strengthened to kernel-side ptrace ENOSYS evidence; S1.5 remains NOT closed (10/20 valid); assets unchanged; QEMU=0

2026-11-13T12:06:15.030622+00:00 TASKBOOK23-PLANNED: next taskbook docs/20261111/23_startup_stability_taskbook.md (P0 guest startup-stall root cause / P1a crash-dump alternative / P1b GPU GL control / P2 official rerun + engineering); taskbook 22 accepted 23/23; no VM launched for planning

2026-11-13T13:28:00.606885+00:00 TASKBOOK23-EXECUTED (local, git NOT committed): P0 startup-stall diagnosis from 12 raw sessions -> divergence at W2 t=30->45, failure layer = userspace Chromium window creation; corrected two taskbook22 claims (two failures NOT same cause; A/C11 idle is a post-STOP snapshot; info irq/pic unusable); 17-session single-variable interleaved control (A 5/7, B 1/3, C 7/7) -> H1 in-process-gpu FALSIFIED, Fisher C vs A one-sided p=0.2308 NOT significant, so NO reproduced mitigation; P0 NOT_CLOSED, S1.5 remains PARTIAL 10/20, no blind 20-run; P1a UPGRADED: host-side QMP channel gives PC + all-core registers + guest phys memory without ptrace (ring_capture.py historical proof), stack unwinding still missing; P1b gap recorded: coldstart20.py does NOT sample guest PSS / renderer pid; P2: official before/after NOT rerun (merge with nightly zcode batch), 15% tier unchanged, git NOT committed per user, recycle bin found already emptied externally; independent review 17/17 + combined 20/20 REVIEW_ACCEPTED; T20 manifest / T22 disk / kernel hashes unchanged; all QEMU -snapshot; QEMU=0

2026-11-13T13:48:19.263985+00:00 TASKBOOK23-FINAL-ACCEPTANCE + TASKBOOK24-PLANNED: independent final acceptance 26/26 PASS -> ACCEPTED_WITH_UNCLOSED_ITEMS; accepted evidence includes diagnosis corrections, 17-session controlled single-variable data, H1 falsified, C directional only (Fisher p=0.2308), host-side QMP PC/registers/memory; S1.5 remains 10/20 PARTIAL, no root-cause/mitigation/stack/official closure; next taskbook docs/20261111/24_startup_observability_and_closure_taskbook.md (observability first, fixed 14+14 A/C, conditional T24 candidate, no execution yet); git NOT committed (HEAD fa83aa5); QEMU=0; assets unchanged

2026-11-13T15:15:05.644493+00:00 TASKBOOK24-P0-EXECUTED: new observability toolchain READY (host/t24_observe.py, t24/{xk-t24-observe.sh,t24_single.py,t24_repro.py,t24_p1.py}); P0.1 two-stage QMP proven (9/9 running traces, before_stop=running vs after_stop=paused, 4-core PCs); P0.2 guest PSS 9/9 readable + CDP SystemInfo renderer pids [199,179] JOINED (renderer reuses zygote cmdline so proc alone is insufficient); P0.3 bounded repro 12/12 PASS 0 failures, Clopper-Pearson 95% upper 22.1% -> NOT reproduced, NOT root-cause closure, NOT fixed; 6 tool bugs found+fixed with all failure denominators preserved; P3 debug ELF exists but 11-06 build vs 11-11 kernel 8e40daac, no build-id link -> stack not symbolizable; P1 preregistered 14+14 interleaved running (no pooling with t23 17 sessions); git NOT committed; QEMU=0; T20/T22 assets unchanged

2026-11-13T16:33:31.328693+00:00 TASKBOOK24-COMPLETE: P1 preregistered 14+14 finished -> A 2/14 failures (14.29%) vs C 5/14 (35.71%), Fisher one-sided p=0.9616, Newcombe 95% CI [-0.4894,0.1072]; C swiftshader mitigation FALSIFIED (direction reversed vs t23 7/7 signal); 7 failed sessions all have complete new observation (markers, PSS, running traces, two-stage QMP, QEMU=0); P2 SKIPPED per sec 4.2, NO local-finals-t24 created, T22 permanent baseline unchanged, S1.5 still PARTIAL 10/20; P3 stack not symbolizable; P4 docs synced; final independent review 30/30 REVIEW_ACCEPTED; git NOT committed (HEAD fa83aa5); assets unchanged; QEMU=0

2026-11-14T01:19:58+08:00 T22-PERF-HANDOFF-ASSESSMENT: current zcode-perf-lab is NOT ready for a direct repeated-performance handoff. Formal permanent baseline is T22, but legacy ZCODE-TASKBOOK/status and run_vm still target the T20 lab chain (cdp34/net-t0-t21/xkcdp37 vs T22 cdp33/net-t0/xkcdp36); fixed-attempt comparisons are required because startup failure rates vary by window. Created completion-only taskbook zcode-perf-lab/ZCODE-T22-PERF-READINESS.md; legacy taskbook frozen with pointer; OVERVIEW 7.23 and evidence map synced. No VM, no new performance candidate, no asset change, no git commit; QEMU=0. Next performance loop requires READY_FOR_PERF_LOOP plus explicit user start.

2026-11-14T09:52:39+08:00 T22-PERF-READINESS-FINAL-ACCEPTANCE + TASKBOOK25-PLANNED: independent acceptance of the executed readiness taskbook is 32/32 PASS -> ACCEPTED_WITH_UNCLOSED_ITEMS; no new VM. Accepted items: exact T22 experimental profile, candidate isolation, fixed-attempt engine, R3/R4 evidence, separate failure rates, 16/16 READY_FOR_PERF_LOOP gates and preserved sentinel corrections. OVERVIEW 7.24, current-gap notes and evidence map synced. Still open: S1.5 10/20, startup-stall root cause, full NAV_TIMING under cdp36, cross-toolchain metric equivalence, symbolized stack/minidump, official T22 before/after/15% tier, GPU root cause. Next taskbook docs/20261111/25_t22_performance_iteration_taskbook.md planned only (H1 dedup chromium read, H2 dedup page read, H3 parallel font/chromium preload; fixed 14+14 screening + independent confirmation, no merge). Assets unchanged, QEMU=0, git HEAD fa83aa5 not committed.

## 2026-11-16 T34（任务书 33 夜间停滞取证）
- 捕获两次 NDE 现场；MODE2 内核侧分歧定位：browser main=ppoll、zygote=recv 等待或
  cmsg-send 等待（两例）、GPU 重启子死亡、DevTools 死。E2 INCONCLUSIVE、E3 ESTABLISHED、
  G1 NOT_CONFIRMED、无补丁。diag3/diag4 诊断内核 + dgram 队列诊断环新增于副本。
- 详见 experiments/ITER1/T34/20261115T1703Z/（morning-report.md、handoff.json）。

## 2026-11-16 T35（任务书 34 IPC 等待对象与 E2）
- E2 建立：MODE1 现场三通道（16,704 B / 48 B / 1 dgram 包）在 16.7 s 两次活态转储中不变、读者零消费；
  E1+E3 同对象成立 → G1 证据级 CONFIRMED（掩码未读保留）；无修复、无合入。
- 诊断仪器 diag5→diag9（NET_DIAG 10 字段 + STREAM + peer_pid）；校准 5 场零误报；11 场 QEMU 全收尾。
- 详见 experiments/ITER1/T35/20261116T0249Z/round-report.md。

## 2026-11-16 T36（任务书 35 epoll 等待 FD 与唤醒路径，裁决 INCONCLUSIVE）
- diag10 build 6de05e6a：1 受控校准 + 1 健康 Chromium + 8 hunt（6 COMPLETED、2 MODE2、1 MODE1）；
  hunt-08 MODE1 绑定 jwm(105)→Xorg(81) STREAM 到 epoll serial 1 / epfd 3 / FD 7 /
  file 0xffff0000684cc010 / PollSet 0xffff000056814110 / gen 227 / token 224，掩码 IN|ET；
  Xorg 在 do_epoll_wait；队列 15,404→16,412→16,412 B（15.031 s）无消费；
  首个缺失转换收敛到 wake_by_ref defer 分支与 finish_register 之间；xprop 48 B 目标 FD 未绑定。
- diag11 build 3179ba04（续跑 20261116T094500Z）：加活态 interest 导出、post-write deferred trace、
  cancel/object-end 事件；受控校准同 FD 读到 2 B 但 mask=0 可判别三态，健康 Chromium 链通过；
  续跑到 14 场 hunt 得 10 COMPLETED、5 MODE2、0 MODE1 → 冻结活态掩码缺口未闭合。
- 裁决 INCONCLUSIVE；G1 证据级由同场 E1/E2/E3 支持、活态掩码级仍 NOT_CONFIRMED；
  修复门关闭，先补 diag11 完整 MODE1 再谈机制探针与 14+14；候选 merge_allowed=false。
- 验收 acceptance-checks-t35.json 68 项：66 PASS、2 PENDING（冻结活态掩码 / 取消与生命周期）；
  交付 wake-path-verdict.json、round-report.md、capture-index.json、handoff.json（17 条目哈希一致）。
- 纪律：冻结 4 项资产哈希未变、QEMU 终态 0、全部 scope=probe、S1.5 仍 10/20、零上传、性能迭代未启动。
- 详见 experiments/ITER1/T36/20261116T090317Z/round-report.md。

## 2026-11-16 T36 续（单原子候选 + 内核集成受控校准，校准 PASS / 现场门仍开）
- 用户授权"候选+受控校准"路径（不做固定 14+14、不合入、不上传）。
- 单变量基线 `xk62-t35base`（bin e6db30c8…，无 wake_diag 插桩，含生产双原子竞态）；
  候选树 `/home/xitoulaoxi/xk62-cand-singleatomic-20261116T132150Z`。
- 最小修复：InterestWaker 双 AtomicBool → 单 AtomicU8 状态机（REGISTERING/LIVE/PENDING，
  wake_by_ref CAS + finish_register swap）；epoll.rs d0a4b264… → c722b602…（5 处替换，无残留）。
- 候选 bin c15dbd2a… / elf 8775d31f… / config 90de328c…，BUILD_EXIT=0。
- 内核集成受控校准 t36-cand-calib-4d44268a：guest shell 到达，16 项 epoll 唤醒校准全部
  WAKE_CALIB_PASS + WAKE_CALIB_DONE，QMP running→paused→running 干净，stderr 0 B，QEMU 终态 0。
- 验收 acceptance-checks-candidate.json 24/24 PASS；现场级裁决仍 INCONCLUSIVE，
  机制确认仍在设计层（本次仅证明候选不引入正常路径回归，非现场修复证明）。
- 固定 14+14 未启动，待单独授权；候选 merge_allowed=false；冻结 4 项核心资产哈希未变
  （D6-001 baseline kernel 本检出缺失，记 ABSENT_IN_CHECKOUT，非改动）；零上传；性能迭代未启动；S1.5 仍 10/20。
- 详见 experiments/ITER1/T36/20261116T132150Z/round-report.md。

## 2026-11-16 T36 续二（单原子候选固定 14+14 交错验证，裁决 REJECTED_NO_GAIN）
- 用户授权进入固定 14+14。lab 框架禁止内核 override，改用 T31/T32 隔离 runner 模式；
  两个 runner 与 stock 逐字节只差 2 行（固定 REPO + BIN 指向实验内核），runner-manifest.json 记录哈希。
- 单变量：baseline = 父内核 e6db30c8…（含双原子竞态），candidate = c15dbd2a…（单原子修复）；
  两树 epoll.rs 均 d0a4b264…、config 均 90de328c…。不用 T22 冻结 bin 8e40daac…（跨树混杂）。
- 协议：固定 14+14、偶数对反转顺序、单 QEMU 串行、scope=probe、失败不补场/不填0/不拼接/不 optional stopping。
- dry-run（1 对）链路验证：baseline MODE1_POLL_HANG、candidate PASS，身份正确、QEMU 干净。
- 正式批次 28/28 场完成：两臂各 13/14 有效、失败率各 7.14%；单侧 Fisher p=0.5（双侧 1.0），
  不达 p<0.05；四项警戒线全过（差值 −0.96%/−0.6%/−0.04%/−0.17%，无回归）。
- 两场失败：baseline seq17 NO_DRIVER_END_OTHER（W3 后无 RENDERER_RUN_END）；
  candidate seq3 INVALID_SAMPLE（已到 RENDERER_RUN_END 但缺 CDP_FACTS/FCP，测量伪影）。各 1 次、类型不同、统计不可区分。
- 裁决 REJECTED_NO_GAIN：候选无成功率收益、无回归，不合入、不进确认批。现场级仍 INCONCLUSIVE，
  WAKE_PATH_LOCALIZED 未闭合，S1.5 仍 10/20。
- 独立复核 verify_screen.py 从原始 attempts.jsonl 重推计数/Fisher/门槛/裁决，与汇总一致；
  acceptance-checks-14x14.json 25/25 PASS；handoff-14x14.json 12 条目哈希一致。
- 纪律：冻结 4 项资产哈希未变、QEMU 终态 0、merge_allowed=false、零上传、性能线未启动。
- 详见 experiments/ITER1/T36/20261116T132150Z/round-report-14x14.md。

## 2026-11-17 T36 独立验收更正与任务书 36 计划

- 原始 28 场与交接 12 条复核通过。按候选减少失败的方向计算单侧 Fisher 精确 p=0.759259。构建清单记录 epoll.rs 从 d0a4b264… 变为 c722b602…。候选裁决仍为 `REJECTED_NO_GAIN`。 独立验收（`docs/20261111/acceptance-review-t36-14x14.md`）
- 现场裁决仍为 `INCONCLUSIVE`，S1.5 为 10/20。任务书 36（T37）已规划，先校准低干扰采集，再用预登记窗口补一场可判因的 MODE1。 任务书 36（`docs/20261111/36_mode1_low_intrusion_capture_taskbook.md`）

## 2026-11-17 T37（任务书 36 MODE1 低干扰现场取证，裁决 WAKE_PATH_LOCALIZED）
- 发现 T37 目录（20261116T163908Z）已被并行执行到一半：校准 2 场 + hunt 10 场已捕获字段完整 MODE1，
  hunt-end 已登记"same-object MODE1 submitted for causal review"，但缺全套交付。本轮完成收尾。
- 机械复核 finalize_round.py（py -3.12，需 psutil）通过：12/12 场原件校验、冻结 5 项资产哈希一致、
  QMP stop/cont 干净、QEMU 终态 0；生成保守 INCONCLUSIVE 机械版交付。
- §4 现场因果复核（finalize_fields.py）从原件重推并升级裁决为 WAKE_PATH_LOCALIZED：
  hunt-10 队列 source 0xffff000055aa6c10（jwm 104→Xorg 81）冻结实读 write-read=16704 B，
  live-0/live-1/freeze 三次均 16704 B 且 event_seq 24331；同对象 interest serial 1/FD 7/
  file 0xffff00006849ea10 冻结实读 mask=1(IN)、mode=2(ET)、generation=228、queued=false；
  Xorg tid 81 Blocked 于 do_epoll_wait；环 25571 写入、0 冲突、0 缺口。
- 首个缺失转换：pub seq 24331 后 PollSet::wake(kind21) 计数 0，冻结前对 serial1/FD7 无
  callback(13)/enqueue(15)/recheck(14)/return(11)；交接窗口 24239 post-write→24241 register
  (token225)→24243 cancel(token224)→24244 callback→24245 wake(1)→24246 recheck 已核对。
  候选机制 defer_wake/deferred_wake 双原子交接；构建匹配源码位置写入 wake-path-causal-proof.json。
- 交付：wake-path-verdict.json（WAKE_PATH_LOCALIZED）、wake-path-causal-proof.json、round-report.md、
  acceptance-checks-t37.json（11 项现场检查全过）、capture-index.json、handoff.json（14 条目哈希一致）。
- 边界：现场级由机械 INCONCLUSIVE 经因果复核升级；单原子候选固定 14+14=REJECTED_NO_GAIN，
  定位不等于修复验证。S1.5 仍 10/20，scope=probe，merge_allowed=false，零上传，性能线未启动。

## 2026-11-17 滚轮首格修复并入 T22（用户授权"并入"）
- 前置：runs/input-wheel-verdict.json 11/11，根因 Chromium X11 高精度滚动首轴零位移；
  对照 16/22（首格 0/6），候选 21/21（首格 6/6）。
- 并入方式：T22 与工作区 xk-main43.sh 各加 5 行，Chromium 启动前 export
  XK_CDP_ARGS=--disable-high-precision-scrolling，复用既有 launcher 的 ${XK_CDP_ARGS:-} 钩子；
  冻结 launcher xk-x4-cdp33.sh（f96c2516…）与 T20 驱动（6dc6e7b4…）逐字节不变。
- 改前备份 experiments/ITER1/T37/20261116T163908Z/merge-backup-20261117/；
  第二处驱动改动记入 T22-DRIVER-DIFF.txt；manifest 哈希约束的 known-defects.md 未改。
- 改后立即用 T22 交付路径 run_staging_vm.py 跑一场：客机串口 XK_WHEEL_FIX 标记与 Chromium
  命令行均含 flag，sample valid=true、四指标齐全、QMP 0.219 s 退出码 0、QEMU 终态 0。
  merge-verification.json 8/8 检查通过。单场不宣称性能收益或回归。
- 纪律：纯用户态启动参数并入、无内核改动、冻结资产未变、merge_allowed=false、零上传、性能线未启动。

## 2026-11-17 T20 归档 + 归档后 T22 固定 14 场（用户授权）
- 用户要求"T20 归档，更新路径再测 T22，至少 14 次"。T20 整体 mv 到
  submission/local-archive/local-finals-t20/，manifest 9be08aa7… 未变，2 GiB disk.img 完整。
- 只更新 3 处活路径（改前备份 experiments/ITER1/T37/20261116T163908Z/archive-t20-backup-20261117/）：
  tests/final_acceptance.py 默认→T22（ACCEPTED 7/7）、tests/check_numbers_t20.py 默认→归档路径
  （all consistent）、submission/README.md 索引→归档路径（链接全可解析）。
  T22 运行链无 T20 引用；T27–T36 实验脚本中的 T20 是冻结证据引用，未改；历史章节文字未改写。
- 固定 14 场 scope=probe、单 QEMU 串行、失败不补场/不拼接/不 optional stopping：14/14 完成，
  12 有效、2 停滞（seq1 NO_DRIVER_END、seq6 MODE1_POLL_HANG，均 QMP 干净、终态 0）。
  中位数首帧 57.094 s、页面 15366.65 ms、renderer 142.519 s、PSS 394338.5 kB，
  内核身份全 8e40daac…；裁决 PASS_WITH_FAILURES——归档未破坏 T22 可运行性。
- 独立复核从原始账本重推 15/15 PASS。冻结资产/内核/盘/页未变，merge_allowed=false，
  零上传，性能线未启动；2 场停滞与 S1.5 未闭合一致，不宣称成功率提升。

## 2026-11-18 S1.5 epoll 恢复注册候选独立验收（机制 PASS / 合入 NO）
- 对象 runs/s15-epoll-restore-20261117T155059Z/；用户问「能否合入」，并附截图称「已修复」。
- 独立复核不采信目录内 EVIDENCE.json 自评，从原件重推 13/13 成立：
  旧内核回归断言 left:0/right:1（末笔 wake 0）→ 候选同名测试 ok；定向 52/52 + 覆盖率导出；
  补丁 db6fec79…/父本 80fe33f4…（同 config 90de328c…）/候选 bin c7e365db…/构建 id/stage/boot nonce 一致；
  1 场 Chromium 冒烟 passed=true、FCP 24600 ms、QMP 干净终态 0；冻结 T22 5 项资产哈希全 OK。
- 补丁语义复核正确：retained 注册独立于 one-shot slot，锁内取 ID 快照、锁外 Arc::clone+wake_by_ref，
  取消/替换/源销毁均清理；ET 去重期间保活，第二次延迟唤醒后仍能收后续写入。
- 合入裁决 NO — NOT_READY_TO_MERGE：正式 S1.5 仍 10/20，全仓库无交错对照批次（候选 bin 出现在 0 份
  attempts 账本），成功率未测、MODE2 签名未逐场核对；目录自身 REPORT.md 亦写明交错待执行、merge_allowed=false。
- 边界：广范围两处 inotify 失败（590 旧树已复现、552 旧树未对照但与改动无交集）；仅 1 场冒烟、
  未采到自然连续恢复现场。合入前置：固定交错成功率 p<0.05 + 四指标无回归 + QMP 干净 + 逐场 MODE2 签名 +
  冻结资产不变 + 用户单独授权。
- 落盘 runs/s15-epoll-restore-20261117T155059Z/ACCEPTANCE-REVIEW.md；同步 OVERVIEW §7.38/P0/依据。
- 纪律：候选 merge_allowed=false、不合入、零上传、冻结资产未变、QEMU 终态 0、性能线未启动。

## 2026-11-18 S1.5 恢复注册候选固定交错验证（用户授权"同父本基线、场次14"+补跑确认批）
- 单变量：父本诊断内核 80fe33f4…（baseline）vs 恢复注册候选 c7e365db…（candidate），
  同 config 90de328c…、同诊断插桩，仅差恢复注册补丁；runner 与 stock 逐字节只差 REPO+BIN 两行。
- batch-1 固定 14+14：candidate 14/14、baseline 7/14（7 停滞）、单侧 Fisher p=0.002899，
  但 baseline 有效 7 < T25 §58 预注册 ≥10 → 裁决 INSUFFICIENT_SAMPLES；原件冻结 batch1-frozen.json，不与确认批拼接。
- 用户选"补跑到每臂≥10有效"：独立确认批 N=36/臂首场前冻结（confirm-36x36/PRE-REGISTRATION.md；
  N=36 使 baseline 即使停滞率 0.4 也有 95.5% 概率过门槛），72 场单 QEMU 串行、scope=probe、失败不补场。
- 确认批结果：candidate 36/36 全过、baseline 30/36（2 MODE1_POLL_HANG+4 NO_DRIVER_END_OTHER），
  失败率 16.67%→0%，单侧 Fisher p=0.012467（双侧 0.024934），四警戒线全过
  （首帧 −0.78%/页面 −0.56%/renderer −0.44%/PSS +0.05%）；6 失败全在 baseline、identity/QMP/QEMU 全干净。
- 独立复核 verify_confirm.py 从原始账本+72 样本重推 28/28 PASS（28 检查项/72 场次），裁决 BETTER_EXPERIMENTAL 一致。
- 边界：T25 §101 初筛非合入结论，正式 S1.5 在按纪律更新前仍 10/20；merge_allowed=false、零上传、
  冻结 T22 五项资产哈希未变、QEMU 终态 0、性能线未启动。合入需用户单独授权。
- 交付：s15-restore-14x14/FINAL-REPORT.md、final-verdict.json、batch1-frozen.json、confirm-36x36/。

## 2026-11-18 S1.5 恢复注册修复 · 发布配置重验（用户授权合入后坚持先重验，结果 NO）
- 用户"同意合入"→ 探明冻结内核 8e40daac 构建链（xk62 + defconfig + build/build-kernel.sh），
  零改动复现 f20d58ae（51 字节差异仅内嵌 build_time 时间戳，代码一致）；关键：诊断批 p=0.012467
  在诊断内核（config 90de328c，wake-diag 插桩，c7e365db）上取得，交付内核为发布配置（trace OFF），
  不能继承结论。用户选"先在发布树重验再合入"。
- 修复语义移植到发布树：仅改 kpoll source.rs+registration.rs，epoll.rs 未改、零诊断代码、符号一致。
  发布基线 bin 9429ae70、候选 1e3693de（同 defconfig 4827d40f、同构建脚本），候选 1 场冒烟 valid=true。
  发布树无 unittest 框架，无法跑确定性 lost-wake 回归，以成功率对照重验（预登记注明）。
- 发布配置固定 36+36（72 场，单 QEMU 串行、scope=probe、失败不补场）：候选 31/36、基线 29/36，
  失败率 13.89% vs 19.44%，单侧 Fisher p=0.376527（不显著）→ REJECTED_NO_GAIN，
  四指标无回归、QMP/身份/QEMU 全干净，独立复核 28/28 PASS。
- 关键发现：两批基线停滞表型一致（均 2 MODE1+4 NDE），但诊断批候选 36/36 零失败 vs 发布批候选 31/36
  （1 MODE1+2 NDE+2 invalid）→ wake-diag 插桩放大表观收益，发布配置下收益不显著。
- 合入裁决 NO：不建 T23、不切基准，T22/T20 冻结资产未动，候选 merge_allowed=false、零上传、
  QEMU 终态 0、性能线未启动、正式 S1.5 仍 10/20。T22 manifest 已备份 merge-backup-20261118/。
- 交付 release-port/：RELEASE-REVERIFY-REPORT.md、release-reverify-verdict.json、PRE-REGISTRATION.md、
  release-14x14/（汇总/复核/验收）、port_fix.py、release-kernel/。

## 2026-11-19 S1.5 补齐版通过发布配置对照并本地合入 T23

- 复查发现 11-18 旧发布候选漏接 epoll 对 retain 的调用，旧裁决仅适用于该版本。补齐版同配置、同工具链固定 36+36，基线 29/36、候选 36/36，单侧 Fisher p=0.005667，四项回退护栏通过，原始证据独立复核 72/72。基线 3 MODE1、2 MODE2、1 个有窗口的 renderer 角色采样无效、1 个无窗口证据的 CDP version HTTP 失败，全部保留原分母。 发布对照（`runs/s15-release-complete-36x36-20261118T140649Z/REPORT.md`）
- 经授权合入 epoll 与 kpoll 的三处源码。T23 交付内核 SHA-256 `e9f55c765022fc4f0095e2c5b08da760600dfe7787bccc60ac561f4bf6003e9b`，合入前后新场验收均 PASS，T22 永久回退包与 T20 归档资产通过复核。T23 当前实证为本地 probe 与交付验收。 合入记录（`runs/s15-release-complete-36x36-20261118T140649Z/merge-decision.json`）

## 2026-11-22 WSL 导航前任务书阶段执行（主进程锚点补齐，内部细分 pending）
- 用户澄清任务书就是 expriment-perf/runs/t23-wsl-tuning-20261122/WSL-CHROMIUM-STARTUP-TASKBOOK.md。§2 check-only PASS（T23 资产哈希一致）。
- §3.1 新冒烟三次宿主失败：PIL 缺失（python3 / 隔离 host ROOT 路径 / runner 内 _pillow_python），pre-nav 三目录原件保留、计入失败分母、不补场；不装软件。t23_linux_host_local.py 仅两处适配（ROOT WSL 路径 + PIL 软预检）、check-only PASS。
- 用户选“用已有场推进 §3.2”：fast2d-confirm 两场（trace off、12/12、PROBE_NAVIGATION）为 §3.1 起点。
- §3.4 重要更正：约 30s 导航前段并非无源锚点。原始 console 有 BROWSER_PID=158/157 与 PSS_MEMBER pid=主进程 starttime=2869/2770 ticks(100Hz)=28.69/27.70s；正确对齐 host=guest+（CDP realtime_ms − REAL XK_RENDERER_READY.guest_ms）。recheck_phases.py 从原件重推四段与 summary 逐位一致（diff 全 0），PHASES_RECOMPUTED_FROM_PRIMARY_ANCHORS；FORGED 哨兵各排除 1 条。
- §3.2 pending：30s 内部 GTK/Fontconfig/首窗/renderer 细分需带稀疏时标诊断场；当前约束下不伪造、不借用 Windows 数字。放行条件：解决 Pillow 或隔离副本替换首帧统计路径后跑 2 诊断+2 对照。
- 交付 expriment-perf/runs/t23-wsl-tuning-20261122/：STAGE-REPORT.md、phase-recheck.json、recheck_phases.py、recheck_pre-nav.py、t23_linux_host_local.py。冻结资产未变、未合入、零上传、QEMU 0。

## 2026-11-22 WSL 导航前 30 秒内部细分完成（Pillow 获授权安装后续接）
- 用户授权后在 WSL Ubuntu 安装 python3-pil 10.2.0，`/usr/bin/python3` 可 import PIL.Image；只改宿主 Python 环境，不动冻结资产。check-only PASS。
- §3.1 新 Fast2D 关闭追踪冒烟在 `pre-nav/20261122T104624Z/` PASS 11/11，首帧 80.616 s，主锚点复算 boot_to_net 13.834 / boot_to_navigation 58.532 / created_to_navigation 30.087 / nav_to_FCP 22.084 / nav_to_load_end 18.159 s，BROWSER_PID=156 主进程 starttime=2779 ticks。
- 2+2 前六个预登记批次全部保留：四个控制器 CLI/递归错误（无 QEMU）、一个 overlay 未应用、一个诊断 launcher 沿用控制版本；每个目录均有失败报告，不补场、不用于结论。
- 最终批次 `pre-nav/20261122T113835Z/phase-2x2/`：control/diagnostic/diagnostic/control 四场全 PASS，12 个 staged 文件逐场校验，两场诊断 trace CAPTURED，CDP 对齐残差 −0.015/+0.270 ms，QEMU 归零。
- 逐场复算。控制场 browser_command→navigation 中位 30.271 s，诊断场 30.757 s。诊断场 BrowserMain 起点在浏览器命令后 11.223 s。InitializeToolkit 墙钟 10.243 s、CPU 9.528 s。Fontconfig 事件跨度 10.798 s，与 toolkit 高度重叠。按事件复核，两场均为 9 个目录、449 次文件扫描（`misc` 338 次）、9 次 cache valid、8 次 cache write。旧分析的 103 是含扫描的日志行数。首个 X11 client 为导航后 3.167 s 上界。GPU 同步墙钟 2.675 s，nav→first paint 24.200 s。 计数复核（`runs/t23-external-20261123/runs/t23-wsl-tuning-20261122/pre-nav/20261122T113835Z/fontconfig-events-recheck.json`）
- 裁决：约 30 s 导航前最大重复段定位到 GTK 初始化与嵌套 Fontconfig 扫描；这是内部时段定位，不是性能收益对照。§4 优先候选为 misc 最小字体缓存，本轮未启动候选场。
- 同步 OVERVIEW §7.60/§8、PHASE-REPORT.md、phase-analysis.json、recheck_any_session.py、wsl_phase_probe.py、analyze_wsl_phase.py；冻结资产、merge_allowed=false、零上传、QEMU 0、git 未提交。

## 2026-11-22 WSL Fast2D misc 字体缓存筛查

- 冒烟证实 `misc` 缓存命中，扫描 **338 → 0**。关闭追踪的 2+2 **4/4** 有效，两对首帧均提前约 **4.6 s**。导航到页面加载完成中位数增加 **3.03%**，触发 +2% 护栏。裁决 `SCREEN_NOT_ELIGIBLE`，候选已封存并保持 `merge_allowed=false`。发布资产复核一致，QEMU 归零。 筛查报告（`runs/t23-external-20261123/runs/t23-wsl-tuning-20261122/pre-nav/misc-20261122T121141Z/SUMMARY.md`）
- 页面分段诊断 **4/4**。两对 `responseEnd → domInteractive` 差值为 **+2.713 / −0.888 s**，两场基准自身相差 **1.320 s**。诊断页面加载中位数 **+2.92%**。保留筛查裁决与候选隔离状态。 分段复核（`runs/t23-external-20261123/runs/t23-wsl-tuning-20261122/pre-nav/misc-page-20261122T123849Z/REPORT.md`）
- 任务级追踪 **2/2**。两场主要间隔在资源完成到 renderer 记录前，为 **8.155 / 7.526 s**。两场截图用 WSL 系统 Pillow 10.2.0 逐像素比较相同。带追踪的这一对候选页面加载快约 0.406 s，候选慢场的任务级归因仍待证。 任务级报告（`runs/t23-external-20261123/runs/t23-wsl-tuning-20261122/pre-nav/misc-page-trace-20261122T130047Z/REPORT.md`）
- **独立再验 20261122T132212Z**。候选归档 SHA 客机校验通过，机制场 `misc` 扫描 **338 → 0**、总扫描 **449 → 111**。关闭追踪 2+2 **4/4 PASS**：主进程创建→导航 **30.223 → 27.572 s**（两对 −7.515%/−10.039%），开机→FCP **80.688 → 78.640 s**（两对 −1.841%/−3.234%）；页面加载两对 **+0.455%/+2.962%**，第二对越过 +2% 护栏。独立 6+6 未启动，候选封存且未合入，QEMU 归零。 再验报告（`runs/t23-external-20261123/runs/t23-wsl-tuning-20261122/pre-nav/fontcache-misc-20261122T132212Z/FONTCACHE-CANDIDATE-REPORT.md`）
- **页面回退定位任务书**。`20261122T141409Z` 与 `20261122T144555Z` 两个控制器失败批次各四场留档。最终 `20261122T150608Z/capture-2x2/` 四场 trace 完整，第 1 场 R55 最大间隔 **3 s** 失效，第 2–4 场通过。控制器在采集结束后崩溃，汇总已从原件重建。独立复算有效配对候选总加载 **−111.397 ms**，参考配对 **−960.437 ms**。原始 trace 中的 `UpdateLayoutTree` 与 `Layout` 合计多 **1,501.350 ms**，解释了有效配对 DOM 后增量 **1,503.696 ms** 的约 **99.8%**。原无追踪慢场仍待定位，候选封存，单变量修复与 6+6 暂缓。 独立验收（`runs/t23-external-20261123/runs/t23-wsl-tuning-20261122/pre-nav/fontcache-page-regression-20261122T150608Z/INDEPENDENT-ACCEPTANCE.md`）

## 2026-11-23 T23 提交前整改（本地，未提交/未上传）

- 以 `for github` 为交付源、`expriment-perf` 为实验原件来源，在 `delivery-20261123/` 装配 T23 发布候选；现有 T23 包、T22 回退包和冻结资产未改写。
- P0-1：建立唯一权威数字表 `delivery-20261123/claims/t23-claims-20261123.json`，由原件重算 T20 5+5、T22 ITER1 8+8、T23 原批 6x3 与独立复跑 6x3；生成 T23 包内 `evidence/benchmark-data.json`、`optimization.json`、`score.json`。评分按默认 / 默认区间从严 / Fast2D 三种申报口径：56–58 / 55.5–57.5 / 58–60（满分 65，现场 16+10 与上游 9 单列）。
- P0-2：复制 T23 到隔离包，加入 `host/t23_linux_host.py`（包内自动定位）、`run.sh`、`LINUX.md`、合入裁决和当前数字；manifest 重建为 20 个运行文件 + 7 项证据。`check_delivery_links.py` 扩展到包内/顶层文档，250 条 Markdown 链接 0 缺失、0 越出发布根；`final_acceptance.py` 的 QEMU 检查改为 tasklist → PowerShell 两段降级并区分 running/idle/unavailable，离线自测 8/8。
- P0-4：用实际 T23 包的 Fast2D 入口跑 F2，14/14；F4 与干净目录 Windows/WSL 启动见 `delivery-20261123/audit/`。
- P1.1：`coldstart20.py` 的 T23 适配与正式 20 次首启仅在本轮剩余时间内启动，未完成则保留 `NOT_RUN` 和后续条件，不补场。
- 外置资产：disk.img 2,147,483,648 B（包内）、录屏 697,054 B、chromium.debug 171,789,304 B、APK 27,628,740 B，SHA-256 见 `delivery-20261123/external-assets.sha256`。
- 未执行：Git 提交/推送/上传、默认入口切换、发布包替换、ARM64 KVM 实测；均待用户单独批准。QEMU 收尾为 0。

## 2026-11-28 T25 交付包切换至 T26 Crashpad

T25 的 Fast2D 和 standard 均从发布包加载 T26 内核。原补丁以 x-kernel `8aafd1b` 为构建基线，并与二进制、诊断校验一并纳入交付清单。T25 原内核的正式跑分、F2 和 F4 保留原版本归属。 [发布清单](submission/local-finals-t23/manifest.json) · [证据](submission/local-finals-t23/evidence/README.md#t26-crashpad)

## 2026-12-05 T26 Watchdog Off v2 正式发布与 7/7 ARM64 KVM 验收

- 正式交付内核更新为 **T26 Watchdog Off v2**（`kernel/xk-t26-crashpad.bin`，SHA-256 `7fd6cd1d0525626721d08ea50384cde3636b4e2d69ecb865d46c99a2eb568146`）：保留 T26 Crashpad `ptrace` 补丁，关闭 `KFEAT_WATCHDOG` 与 `KFEAT_WATCHDOG_HARDLOCKUP`，合入 ext4/JBD2 日志写缓冲连续页分配失败回退与 ARM64 `user_heap_base` 上移（`0x6000_0000`）。
- 麒麟 ARM64 KVM 完整验收 **7/7**（每轮 **11/11 PASS**，启用绑核 `0,1,3,7`）：Fast2D 5 轮（`f1`–`f5`）首帧 **6.240–7.512 s**、页面加载 **449.8–485.2 ms**、峰值 PSS **400,239–401,803 kB**；Standard 2 轮（`s1`–`s2`）首帧 **7.108–7.687 s**、页面加载 **910.0–931.4 ms**、峰值 PSS **400,415–401,207 kB**。
- GitHub Releases（`t26-watchdog-off-v2`）已发布 ARM64 KVM 跑分包（`t26-watchdog-off-v2-kvm.tar.gz`，约 446 MiB）与完整运行版两卷压缩包及校验下载脚本（`host/download-t26-release.sh`）。[交付说明](submission/README.md) · [七轮验收数据](submission/local-finals-t23/evidence/t26-watchdog-off-v2/comparison.json) · [补丁说明](patches/README.md)
