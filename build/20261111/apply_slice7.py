#!/usr/bin/env python3
"""Apply slice-7 changes to /home/xitoulaoxi/xk57 (run inside WSL).

Scope actually implemented here:
  A  mapcount::sub records per-frame unmap diagnostics (for the sparse gap)
  B  rollback events carry new_pgtbl.query() for every installed child VA
  C  injection uses an atomic one-shot swap (identity binding is NOT included)
  D  add/sub receive PagingFlags; DEVICE/UNCACHED frames are excluded
  E  mapcount records max_seen_pfn (high-frame 0->1->0 still needs a diagnostic allocator)
  F  probe adds reuse/rss modes (separate C file)
"""
import pathlib
import sys

DST = pathlib.Path(sys.argv[1])
K = DST / "kernel"
changes = []


def replace(path, old, new, label, count=1):
    s = path.read_text(encoding="utf-8")
    if old not in s:
        raise SystemExit("PATTERN NOT FOUND: " + label + " in " + str(path))
    if s.count(old) != count:
        raise SystemExit("PATTERN COUNT %d != %d: %s" % (s.count(old), count, label))
    path.write_text(s.replace(old, new), encoding="utf-8")
    changes.append(label)


MAPCOUNT = r'''//! Prototype per-frame user-mapping counts for the PSS slice (slice-7).
//!
//! Diagnostic only. Every present-PTE install/removal is accounted so a
//! controlled shared-page workload can be checked. Device/uncached PTEs are
//! excluded by attribute, not by physical address.
use crate::{PageSize, PagingFlags};
use alloc::format;
use alloc::string::String;
use core::sync::atomic::{AtomicU32, AtomicUsize, Ordering};

/// Covers 8 GiB of absolute PFN space; the 4G virt board needs 0x140000.
pub const MAX_FRAMES: usize = 0x140000;
/// aarch64 user space stays below 2^48; kernel direct-map aliases are above.
const USER_VA_LIMIT: usize = 1 << 48;
const EVENT_SLOTS: usize = 64;

static COUNTS: [AtomicU32; MAX_FRAMES] = [const { AtomicU32::new(0) }; MAX_FRAMES];
static MAX_SEEN_PFN: AtomicUsize = AtomicUsize::new(0);

struct UnmapEvent {
    seq: AtomicUsize,
    va: AtomicUsize,
    pfn: AtomicUsize,
    before: AtomicU32,
    after: AtomicU32,
    flags: AtomicUsize,
}
const EMPTY_EVENT: UnmapEvent = UnmapEvent {
    seq: AtomicUsize::new(0), va: AtomicUsize::new(0), pfn: AtomicUsize::new(0),
    before: AtomicU32::new(0), after: AtomicU32::new(0), flags: AtomicUsize::new(0),
};
static UNMAP_EVENTS: [UnmapEvent; EVENT_SLOTS] =
    [const { EMPTY_EVENT }; EVENT_SLOTS];
static UNMAP_HEAD: AtomicUsize = AtomicUsize::new(0);

fn pages(size: PageSize) -> usize { (size as usize) >> 12 }

fn eligible(vaddr: usize, flags: PagingFlags) -> bool {
    vaddr < USER_VA_LIMIT
        && !flags.intersects(PagingFlags::DEVICE | PagingFlags::UNCACHED)
}

fn note_unmap(vaddr: usize, pfn: usize, before: u32, after: u32, flags: PagingFlags) {
    let idx = UNMAP_HEAD.fetch_add(1, Ordering::AcqRel) % EVENT_SLOTS;
    let s = &UNMAP_EVENTS[idx];
    s.seq.store(idx + 1, Ordering::Release);
    s.va.store(vaddr, Ordering::Release);
    s.pfn.store(pfn, Ordering::Release);
    s.before.store(before, Ordering::Release);
    s.after.store(after, Ordering::Release);
    s.flags.store(flags.bits(), Ordering::Release);
}

pub fn add(vaddr: usize, paddr: usize, size: PageSize, flags: PagingFlags) {
    if !eligible(vaddr, flags) { return; }
    let base = paddr >> 12;
    for i in 0..pages(size) {
        if let Some(counter) = COUNTS.get(base + i) {
            counter.fetch_add(1, Ordering::Relaxed);
            MAX_SEEN_PFN.fetch_max(base + i, Ordering::Relaxed);
        }
    }
}

pub fn sub(vaddr: usize, paddr: usize, size: PageSize, flags: PagingFlags) {
    if !eligible(vaddr, flags) { return; }
    let base = paddr >> 12;
    for i in 0..pages(size) {
        if let Some(counter) = COUNTS.get(base + i) {
            let mut before = 0u32;
            let _ = counter.fetch_update(Ordering::Relaxed, Ordering::Relaxed, |v| {
                before = v;
                Some(v.saturating_sub(1))
            });
            let after = before.saturating_sub(1);
            note_unmap(vaddr, base + i, before, after, flags);
        }
    }
}

pub fn count(pfn: usize) -> u32 {
    COUNTS.get(pfn).map_or(0, |c| c.load(Ordering::Relaxed))
}

pub fn histogram() -> (u64, u64, u64, u64) {
    let (mut one, mut two, mut three, mut total) = (0u64, 0u64, 0u64, 0u64);
    for counter in &COUNTS {
        match counter.load(Ordering::Relaxed) {
            0 => {}
            1 => one += 1,
            2 => two += 1,
            v => { three += 1; total += u64::from(v); }
        }
    }
    total += one + two * 2;
    (one, two, three, total)
}

pub fn unmap_events() -> String {
    let head = UNMAP_HEAD.load(Ordering::Acquire);
    let mut out = format!("unmap_events_total={head}\n");
    let start = head.saturating_sub(EVENT_SLOTS);
    for i in start..head {
        let s = &UNMAP_EVENTS[i % EVENT_SLOTS];
        out.push_str(&format!(
            "event seq={i} va=0x{:x} pfn={} before={} after={} flags=0x{:x}\n",
            s.va.load(Ordering::Acquire), s.pfn.load(Ordering::Acquire),
            s.before.load(Ordering::Acquire), s.after.load(Ordering::Acquire),
            s.flags.load(Ordering::Acquire)
        ));
    }
    out
}

pub fn report() -> String {
    let (one, two, three, total) = histogram();
    let max_seen = MAX_SEEN_PFN.load(Ordering::Relaxed);
    let mut out = format!("tracked_frames={MAX_FRAMES} max_seen_pfn={max_seen} count1={one} count2={two} count3plus={three} total_mappings={total}\n");
    out.push_str("frames_with_shared_pages:\n");
    let mut shown = 0;
    for (index, counter) in COUNTS.iter().enumerate() {
        let value = counter.load(Ordering::Relaxed);
        if value >= 2 {
            out.push_str(&format!("pfn={index} count={value}\n"));
            shown += 1;
            if shown >= 64 { break; }
        }
    }
    out
}
'''

INJECT = r'''//! Diagnostic-only injection and rollback event ring (slice-7).
use core::sync::atomic::{AtomicUsize, Ordering};

pub static FORK_FAIL_AFTER: AtomicUsize = AtomicUsize::new(usize::MAX);
pub static TARGET_START: AtomicUsize = AtomicUsize::new(0);
pub static TARGET_END: AtomicUsize = AtomicUsize::new(0);

pub fn set_scope(start: usize, end: usize, pages: usize) {
    TARGET_START.store(start, Ordering::Release);
    TARGET_END.store(end, Ordering::Release);
    FORK_FAIL_AFTER.store(if pages == 0 { usize::MAX } else { pages }, Ordering::Release);
}

/// Atomic one-shot consumption. A concurrent second caller can never also hit.
pub fn fork_fail_after_active(va: usize, mapped: usize) -> bool {
    let limit = FORK_FAIL_AFTER.load(Ordering::Acquire);
    if limit == usize::MAX { return false; }
    let start = TARGET_START.load(Ordering::Acquire);
    let end = TARGET_END.load(Ordering::Acquire);
    if !(end > start && va >= start && va < end && mapped >= limit) { return false; }
    FORK_FAIL_AFTER.compare_exchange(limit, usize::MAX, Ordering::AcqRel, Ordering::Acquire).is_ok()
}

const SLOTS: usize = 16;
struct Slot {
    kind: AtomicUsize,
    va: AtomicUsize,
    pfn: AtomicUsize,
    mapped: AtomicUsize,
    inst0_va: AtomicUsize,
    inst0_pfn: AtomicUsize,
    inst1_va: AtomicUsize,
    inst1_pfn: AtomicUsize,
    check_count: AtomicUsize,
    child0_va: AtomicUsize,
    child0_present: AtomicUsize,
    child1_va: AtomicUsize,
    child1_present: AtomicUsize,
}
const EMPTY: Slot = Slot {
    kind: AtomicUsize::new(0), va: AtomicUsize::new(0), pfn: AtomicUsize::new(0), mapped: AtomicUsize::new(0),
    inst0_va: AtomicUsize::new(0), inst0_pfn: AtomicUsize::new(0), inst1_va: AtomicUsize::new(0), inst1_pfn: AtomicUsize::new(0),
    check_count: AtomicUsize::new(0), child0_va: AtomicUsize::new(0), child0_present: AtomicUsize::new(0),
    child1_va: AtomicUsize::new(0), child1_present: AtomicUsize::new(0),
};
static EVENTS: [Slot; SLOTS] = [EMPTY; SLOTS];
static HEAD: AtomicUsize = AtomicUsize::new(0);

pub fn record_hit(va: usize, pfn: usize, mapped: usize, installed: &[(usize, usize)]) {
    let idx = HEAD.fetch_add(1, Ordering::AcqRel) % SLOTS;
    let s = &EVENTS[idx];
    s.kind.store(1, Ordering::Release);
    s.va.store(va, Ordering::Release);
    s.pfn.store(pfn, Ordering::Release);
    s.mapped.store(mapped, Ordering::Release);
    s.inst0_va.store(installed.first().map_or(0, |p| p.0), Ordering::Release);
    s.inst0_pfn.store(installed.first().map_or(0, |p| p.1), Ordering::Release);
    s.inst1_va.store(installed.get(1).map_or(0, |p| p.0), Ordering::Release);
    s.inst1_pfn.store(installed.get(1).map_or(0, |p| p.1), Ordering::Release);
}

/// `checks` is (installed_va, still_present_in_child_page_table).
pub fn record_rollback(va: usize, mapped: usize, checks: &[(usize, bool)]) {
    let idx = HEAD.fetch_add(1, Ordering::AcqRel) % SLOTS;
    let s = &EVENTS[idx];
    s.kind.store(2, Ordering::Release);
    s.va.store(va, Ordering::Release);
    s.mapped.store(mapped, Ordering::Release);
    s.check_count.store(checks.len(), Ordering::Release);
    s.child0_va.store(checks.first().map_or(0, |p| p.0), Ordering::Release);
    s.child0_present.store(checks.first().map_or(0, |p| if p.1 { 1 } else { 0 }), Ordering::Release);
    s.child1_va.store(checks.get(1).map_or(0, |p| p.0), Ordering::Release);
    s.child1_present.store(checks.get(1).map_or(0, |p| if p.1 { 1 } else { 0 }), Ordering::Release);
}

pub fn report() -> alloc::string::String {
    use alloc::format;
    let head = HEAD.load(Ordering::Acquire);
    let mut out = format!("rollback_events_total={head}\n");
    let start = head.saturating_sub(SLOTS);
    for i in start..head {
        let s = &EVENTS[i % SLOTS];
        out.push_str(&format!(
            "event seq={i} kind={} va=0x{:x} pfn={} mapped={} inst0_va=0x{:x} inst0_pfn={} inst1_va=0x{:x} inst1_pfn={} checks={} child0_va=0x{:x} child0_present={} child1_va=0x{:x} child1_present={}\n",
            s.kind.load(Ordering::Acquire), s.va.load(Ordering::Acquire), s.pfn.load(Ordering::Acquire), s.mapped.load(Ordering::Acquire),
            s.inst0_va.load(Ordering::Acquire), s.inst0_pfn.load(Ordering::Acquire),
            s.inst1_va.load(Ordering::Acquire), s.inst1_pfn.load(Ordering::Acquire),
            s.check_count.load(Ordering::Acquire),
            s.child0_va.load(Ordering::Acquire), s.child0_present.load(Ordering::Acquire),
            s.child1_va.load(Ordering::Acquire), s.child1_present.load(Ordering::Acquire)
        ));
    }
    out
}
'''

(K / "mm/page_table/src/mapcount.rs").write_text(MAPCOUNT, encoding="utf-8")
changes.append("mapcount.rs rewritten (A/D/E)")
(K / "mm/memspace/src/inject.rs").write_text(INJECT, encoding="utf-8")
changes.append("inject.rs rewritten (B/C)")

T64 = K / "mm/page_table/src/table64.rs"
replace(T64,
        "crate::mapcount::add(Into::<usize>::into(vaddr), paddr.as_usize(), page_size);",
        "crate::mapcount::add(Into::<usize>::into(vaddr), paddr.as_usize(), page_size, flags);",
        "table64.map.add", 1)
replace(T64,
        """        let old_paddr = entry.paddr();
        entry.set_paddr(paddr);
        entry.set_flags(flags, size.is_huge());
        self.flush(vaddr);
        crate::mapcount::sub(Into::<usize>::into(vaddr), old_paddr.as_usize(), size);
        crate::mapcount::add(Into::<usize>::into(vaddr), paddr.as_usize(), size);""",
        """        let old_paddr = entry.paddr();
        let old_flags = entry.flags();
        entry.set_paddr(paddr);
        entry.set_flags(flags, size.is_huge());
        self.flush(vaddr);
        crate::mapcount::sub(Into::<usize>::into(vaddr), old_paddr.as_usize(), size, old_flags);
        crate::mapcount::add(Into::<usize>::into(vaddr), paddr.as_usize(), size, flags);""",
        "table64.remap", 1)
replace(T64,
        """        let old_paddr = entry.paddr();
        entry.set_paddr(paddr.align_down(expected.page_size()));
        entry.set_flags(flags, expected.page_size().is_huge());
        self.flush(vaddr);
        crate::mapcount::sub(Into::<usize>::into(vaddr), old_paddr.as_usize(), expected.page_size());
        crate::mapcount::add(Into::<usize>::into(vaddr), paddr.as_usize(), expected.page_size());""",
        """        let old_paddr = entry.paddr();
        let old_flags = entry.flags();
        entry.set_paddr(paddr.align_down(expected.page_size()));
        entry.set_flags(flags, expected.page_size().is_huge());
        self.flush(vaddr);
        crate::mapcount::sub(Into::<usize>::into(vaddr), old_paddr.as_usize(), expected.page_size(), old_flags);
        crate::mapcount::add(Into::<usize>::into(vaddr), paddr.as_usize(), expected.page_size(), flags);""",
        "table64.replace_if_same", 1)
replace(T64,
        "crate::mapcount::sub(Into::<usize>::into(vaddr), paddr.as_usize(), size);",
        "crate::mapcount::sub(Into::<usize>::into(vaddr), paddr.as_usize(), size, flags);",
        "table64.unmap", 1)
replace(T64,
        "crate::mapcount::sub(Into::<usize>::into(start), entry.paddr().as_usize(), page_size);",
        "crate::mapcount::sub(Into::<usize>::into(start), entry.paddr().as_usize(), page_size, entry.flags());",
        "table64.unmap_sparse_table", 1)

PRIV = K / "mm/memspace/src/backend/private.rs"
replace(PRIV,
        """                    let child_present = new_pgtbl.query(vaddr).is_ok();
                    crate::inject::record_rollback(Into::<usize>::into(vaddr), mapped.len(), child_present);""",
        """                    let mut child_checks: alloc::vec::Vec<(usize, bool)> = alloc::vec::Vec::new();
                    for page in mapped.iter() {
                        child_checks.push((
                            Into::<usize>::into(page.vaddr),
                            new_pgtbl.query(page.vaddr).is_ok(),
                        ));
                    }
                    crate::inject::record_rollback(
                        Into::<usize>::into(vaddr), mapped.len(), &child_checks);""",
        "private.rs rollback queries installed VAs", 1)

ROOT = K / "fs/filesystems/procfs/src/task_nodes/root.rs"
replace(ROOT,
        """                "xk-inject-fork-fail",
                "xk-rollback-events",""",
        """                "xk-inject-fork-fail",
                "xk-rollback-events",
                "xk-unmap-events",""",
        "procfs readdir list", 1)
replace(ROOT,
        """        if name == "xk-rollback-events" {
            return lookup.file(
                name,
                SimpleFile::new_regular(fs.clone(), || Ok(memspace::inject::report().into_bytes())),
            );
        }""",
        """        if name == "xk-rollback-events" {
            return lookup.file(
                name,
                SimpleFile::new_regular(fs.clone(), || Ok(memspace::inject::report().into_bytes())),
            );
        }
        if name == "xk-unmap-events" {
            return lookup.file(
                name,
                SimpleFile::new_regular(fs.clone(), || Ok(memspace::mapcount::unmap_events().into_bytes())),
            );
        }""",
        "procfs unmap event node", 1)

print("slice7 changes applied:", len(changes))
for c in changes:
    print(" -", c)
