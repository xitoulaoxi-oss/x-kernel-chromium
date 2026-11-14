#!/usr/bin/env python3
"""Apply slice-10 O/P diagnostics to /home/xitoulaoxi/xk60 (run inside WSL).

Observation only: map-side event ring, unmap_sparse_table skip reasons, and a
reset node so each probe stage gets a clean event window. No accounting logic
is changed here; R is applied separately after the first VM session.
"""
import pathlib
import sys

DST = pathlib.Path(sys.argv[1])
K = DST / "kernel"
changes = []


def replace(path, old, new, label, count=1):
    s = path.read_text(encoding="utf-8")
    if old not in s or s.count(old) != count:
        raise SystemExit("PATTERN FAIL: %s (found %d)" % (label, s.count(old)))
    path.write_text(s.replace(old, new), encoding="utf-8")
    changes.append(label)


MC = K / "mm/page_table/src/mapcount.rs"

# ---- O: map-side event ring + skip reason ring ----------------------------
replace(MC,
        """pub fn add(vaddr: usize, paddr: usize, size: PageSize, flags: PagingFlags) {
    if !eligible(vaddr, flags) { return; }
    let base = paddr >> 12;
    for i in 0..pages(size) {
        if let Some(counter) = COUNTS.get(base + i) {
            counter.fetch_add(1, Ordering::Relaxed);
            MAX_SEEN_PFN.fetch_max(base + i, Ordering::Relaxed);
        }
    }
}""",
        """pub fn add(vaddr: usize, paddr: usize, size: PageSize, flags: PagingFlags) {
    if !eligible(vaddr, flags) { return; }
    let base = paddr >> 12;
    for i in 0..pages(size) {
        if let Some(counter) = COUNTS.get(base + i) {
            let before = counter.fetch_add(1, Ordering::Relaxed);
            let after = before.saturating_add(1);
            MAX_SEEN_PFN.fetch_max(base + i, Ordering::Relaxed);
            note_map(vaddr, base + i, before, after, flags);
        }
    }
}""", "mapcount.rs add records map events")

replace(MC,
        """    let mut out = format!("tracked_frames={MAX_FRAMES} max_seen_pfn={max_seen} count1={one} count2={two} count3plus={three} total_mappings={total}\\n");""",
        """    let mut out = format!(
        "tracked_frames={MAX_FRAMES} max_seen_pfn={max_seen} count1={one} count2={two} count3plus={three} total_mappings={total} map_events_total={} skip_unused={} skip_stale={} skip_non_table={} skip_walk_error={}\\n",
        MAP_HEAD.load(Ordering::Acquire),
        SKIP_UNUSED.load(Ordering::Acquire),
        SKIP_STALE.load(Ordering::Acquire),
        SKIP_NON_TABLE.load(Ordering::Acquire),
        SKIP_WALK_ERROR.load(Ordering::Acquire));""",
        "mapcount.rs report adds diagnostic counters")

MC_APPEND = r'''

// ---- slice-10 observation-only diagnostics -------------------------------
// O: every mapcount::add emits an event, so a residual count can be traced
//    back to the exact VA/PFN/flags that installed it.
// P: unmap_sparse_table records WHY an entry was skipped instead of silently
//    advancing past it.
const SKIP_SLOTS: usize = 256;

struct MapEvent {
    va: AtomicUsize,
    pfn: AtomicUsize,
    before: AtomicU32,
    after: AtomicU32,
    flags: AtomicUsize,
}
const EMPTY_MAP: MapEvent = MapEvent {
    va: AtomicUsize::new(0), pfn: AtomicUsize::new(0),
    before: AtomicU32::new(0), after: AtomicU32::new(0), flags: AtomicUsize::new(0),
};
static MAP_EVENTS: [MapEvent; EVENT_SLOTS] = [const { EMPTY_MAP }; EVENT_SLOTS];
static MAP_HEAD: AtomicUsize = AtomicUsize::new(0);

struct SkipEvent {
    kind: AtomicUsize,
    va: AtomicUsize,
    pfn: AtomicUsize,
    flags: AtomicUsize,
    shift: AtomicUsize,
}
const EMPTY_SKIP: SkipEvent = SkipEvent {
    kind: AtomicUsize::new(0), va: AtomicUsize::new(0), pfn: AtomicUsize::new(0),
    flags: AtomicUsize::new(0), shift: AtomicUsize::new(0),
};
static SKIP_EVENTS: [SkipEvent; SKIP_SLOTS] = [const { EMPTY_SKIP }; SKIP_SLOTS];
static SKIP_HEAD: AtomicUsize = AtomicUsize::new(0);
pub static SKIP_UNUSED: AtomicUsize = AtomicUsize::new(0);
pub static SKIP_STALE: AtomicUsize = AtomicUsize::new(0);
pub static SKIP_NON_TABLE: AtomicUsize = AtomicUsize::new(0);
pub static SKIP_WALK_ERROR: AtomicUsize = AtomicUsize::new(0);

fn note_map(vaddr: usize, pfn: usize, before: u32, after: u32, flags: PagingFlags) {
    let idx = MAP_HEAD.fetch_add(1, Ordering::AcqRel) % EVENT_SLOTS;
    let s = &MAP_EVENTS[idx];
    s.va.store(vaddr, Ordering::Release);
    s.pfn.store(pfn, Ordering::Release);
    s.before.store(before, Ordering::Release);
    s.after.store(after, Ordering::Release);
    s.flags.store(flags.bits(), Ordering::Release);
}

/// kind: 1=stale_pte (non-present leaf with a non-zero PFN), 2=unused,
///       3=non-table directory entry, 4=table walk returned NotMapped.
pub fn note_skip(kind: usize, va: usize, pfn: usize, flags: usize, shift: usize) {
    match kind {
        1 => { SKIP_STALE.fetch_add(1, Ordering::Relaxed); }
        2 => { SKIP_UNUSED.fetch_add(1, Ordering::Relaxed); }
        3 => { SKIP_NON_TABLE.fetch_add(1, Ordering::Relaxed); }
        _ => { SKIP_WALK_ERROR.fetch_add(1, Ordering::Relaxed); }
    }
    let idx = SKIP_HEAD.fetch_add(1, Ordering::AcqRel) % SKIP_SLOTS;
    let s = &SKIP_EVENTS[idx];
    s.kind.store(kind, Ordering::Release);
    s.va.store(va, Ordering::Release);
    s.pfn.store(pfn, Ordering::Release);
    s.flags.store(flags, Ordering::Release);
    s.shift.store(shift, Ordering::Release);
}

/// Clears diagnostic event windows only; COUNTS is never touched.
pub fn reset_events() {
    MAP_HEAD.store(0, Ordering::Release);
    SKIP_HEAD.store(0, Ordering::Release);
    UNMAP_HEAD.store(0, Ordering::Release);
    SKIP_UNUSED.store(0, Ordering::Release);
    SKIP_STALE.store(0, Ordering::Release);
    SKIP_NON_TABLE.store(0, Ordering::Release);
    SKIP_WALK_ERROR.store(0, Ordering::Release);
}

pub fn map_events() -> String {
    let head = MAP_HEAD.load(Ordering::Acquire);
    let mut out = format!("map_events_total={head}\n");
    for i in head.saturating_sub(EVENT_SLOTS)..head {
        let s = &MAP_EVENTS[i % EVENT_SLOTS];
        out.push_str(&format!(
            "map_event seq={i} va=0x{:x} pfn={} before={} after={} flags=0x{:x}\n",
            s.va.load(Ordering::Acquire), s.pfn.load(Ordering::Acquire),
            s.before.load(Ordering::Acquire), s.after.load(Ordering::Acquire),
            s.flags.load(Ordering::Acquire)));
    }
    out
}

pub fn skip_events() -> String {
    let head = SKIP_HEAD.load(Ordering::Acquire);
    let mut out = format!(
        "skip_events_total={head} skip_unused={} skip_stale={} skip_non_table={} skip_walk_error={}\n",
        SKIP_UNUSED.load(Ordering::Acquire), SKIP_STALE.load(Ordering::Acquire),
        SKIP_NON_TABLE.load(Ordering::Acquire), SKIP_WALK_ERROR.load(Ordering::Acquire));
    for i in head.saturating_sub(SKIP_SLOTS)..head {
        let s = &SKIP_EVENTS[i % SKIP_SLOTS];
        out.push_str(&format!(
            "skip_event seq={i} kind={} va=0x{:x} pfn={} flags=0x{:x} shift={}\n",
            s.kind.load(Ordering::Acquire), s.va.load(Ordering::Acquire),
            s.pfn.load(Ordering::Acquire), s.flags.load(Ordering::Acquire),
            s.shift.load(Ordering::Acquire)));
    }
    out
}
'''
s = MC.read_text(encoding="utf-8")
if "pub fn map_events()" in s:
    raise SystemExit("slice-10 diagnostics already present")
MC.write_text(s + MC_APPEND, encoding="utf-8")
changes.append("mapcount.rs O/P event rings + reset")

# ---- P: instrument the silently skipped branches --------------------------
T64 = K / "mm/page_table/src/table64.rs"
replace(T64,
        """                    if !entry.is_present() {
                        start = next;
                        continue;
                    }""",
        """                    if !entry.is_present() {
                        crate::mapcount::note_skip(
                            1, start, entry.paddr().as_usize() >> 12,
                            entry.flags().bits(), shift);
                        start = next;
                        continue;
                    }""", "table64.rs stale PTE event")
replace(T64,
        """                        Err(PtError::NotMapped) => {}
                        Err(err) => return Err(err),
                    }
                }
            }
            start = next;
        }
        Ok(())
    }

    /// Changes permission flags for a contiguous region of virtual addresses.""",
        """                        Err(PtError::NotMapped) => {
                            crate::mapcount::note_skip(4, start, 0, 0, shift);
                        }
                        Err(err) => return Err(err),
                    }
                } else {
                    crate::mapcount::note_skip(
                        3, start, entry.paddr().as_usize() >> 12,
                        entry.flags().bits(), shift);
                }
            } else {
                crate::mapcount::note_skip(2, start, 0, 0, shift);
            }
            start = next;
        }
        Ok(())
    }

    /// Changes permission flags for a contiguous region of virtual addresses.""",
        "table64.rs unused / non-table / walk-error events")

# ---- procfs: expose the two new read nodes and one reset node -------------
ROOT = K / "fs/filesystems/procfs/src/task_nodes/root.rs"
replace(ROOT,
        """                "xk-ram-regions",""",
        """                "xk-ram-regions",
                "xk-map-events",
                "xk-unmap-skips",
                "xk-diag-reset",""",
        "procfs readdir slice-10 nodes")
replace(ROOT,
        """        if name == "xk-ram-regions" {""",
        r'''        if name == "xk-map-events" {
            return lookup.file(
                name,
                SimpleFile::new_regular(fs.clone(), || Ok(memspace::mapcount::map_events().into_bytes())),
            );
        }
        if name == "xk-unmap-skips" {
            return lookup.file(
                name,
                SimpleFile::new_regular(fs.clone(), || Ok(memspace::mapcount::skip_events().into_bytes())),
            );
        }
        if name == "xk-diag-reset" {
            return lookup.file(
                name,
                SimpleFile::new_regular(fs.clone(), CommandFile::new(|req| match req {
                    SimpleFileOperation::Read => Ok(Some("write 1 to reset diagnostic event windows\n".to_string())),
                    SimpleFileOperation::Write { .. } => {
                        memspace::mapcount::reset_events();
                        Ok(None)
                    }
                })),
            );
        }
        if name == "xk-ram-regions" {''',
        "procfs xk-map-events / xk-unmap-skips / xk-diag-reset")

print("slice10 changes applied:", len(changes))
for c in changes:
    print(" -", c)
