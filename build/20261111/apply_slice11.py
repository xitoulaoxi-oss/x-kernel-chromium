#!/usr/bin/env python3
"""Apply slice-11 S/T (PFN-scoped trace) to /home/xitoulaoxi/xk61.

Baseline is xk60 (O/P/Q observation), NOT xk60b (ineffective R patch).
Every add/sub carries a path tag and writes to an independent trace ring that
only accepts events matching a traced PFN or a traced VA window.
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

# ---- S: add/sub carry a path tag and emit a scoped trace event ------------
replace(MC,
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
}""",
        """pub fn add(vaddr: usize, paddr: usize, size: PageSize, flags: PagingFlags, path: usize) {
    if !eligible(vaddr, flags) { return; }
    let base = paddr >> 12;
    for i in 0..pages(size) {
        if let Some(counter) = COUNTS.get(base + i) {
            let before = counter.fetch_add(1, Ordering::Relaxed);
            let after = before.saturating_add(1);
            MAX_SEEN_PFN.fetch_max(base + i, Ordering::Relaxed);
            note_map(vaddr, base + i, before, after, flags);
            note_trace(path, vaddr, base + i, before, after, flags.bits(), 0);
        }
    }
}""", "mapcount.rs add(path)")

replace(MC,
        """pub fn sub(vaddr: usize, paddr: usize, size: PageSize, flags: PagingFlags) {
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
}""",
        """pub fn sub(vaddr: usize, paddr: usize, size: PageSize, flags: PagingFlags, path: usize) {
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
            note_trace(path, vaddr, base + i, before, after, flags.bits(), 0);
        }
    }
}""", "mapcount.rs sub(path)")

for old, new in (
        ("add(va, paddr, PageSize::Size4K, device);", "add(va, paddr, PageSize::Size4K, device, 0);"),
        ("sub(va, paddr, PageSize::Size4K, device);", "sub(va, paddr, PageSize::Size4K, device, 0);"),
        ("add(va, paddr, PageSize::Size4K, normal);", "add(va, paddr, PageSize::Size4K, normal, 0);"),
        ("sub(va, paddr, PageSize::Size4K, normal);", "sub(va, paddr, PageSize::Size4K, normal, 0);")):
    replace(MC, old, new, "mapcount.rs diagnostics %s" % old[:12])

TRACE = r'''

// ---- slice-11 S: PFN/VA scoped PTE trace ---------------------------------
// Global event rings are flooded by boot-time mappings. This ring accepts an
// event only when its PFN is explicitly traced OR its VA falls in the traced
// window, so the full install -> (replace/COW) -> teardown path of a few
// frames stays visible.
const TRACE_SLOTS: usize = 64;
pub static TRACE_PFNS: [AtomicUsize; 4] = [const { AtomicUsize::new(0) }; 4];
pub static TRACE_VA_START: AtomicUsize = AtomicUsize::new(0);
pub static TRACE_VA_END: AtomicUsize = AtomicUsize::new(0);

struct TraceEvent {
    path: AtomicUsize,
    va: AtomicUsize,
    pfn: AtomicUsize,
    before: AtomicU32,
    after: AtomicU32,
    flags: AtomicUsize,
    aux: AtomicUsize,
}
const EMPTY_TRACE: TraceEvent = TraceEvent {
    path: AtomicUsize::new(0), va: AtomicUsize::new(0), pfn: AtomicUsize::new(0),
    before: AtomicU32::new(0), after: AtomicU32::new(0),
    flags: AtomicUsize::new(0), aux: AtomicUsize::new(0),
};
static TRACE_EVENTS: [TraceEvent; TRACE_SLOTS] = [const { EMPTY_TRACE }; TRACE_SLOTS];
static TRACE_HEAD: AtomicUsize = AtomicUsize::new(0);

fn traced(pfn: usize, va: usize) -> bool {
    for i in 0..4 {
        let t = TRACE_PFNS[i].load(Ordering::Relaxed);
        if t != 0 && t == pfn {
            return true;
        }
    }
    let s = TRACE_VA_START.load(Ordering::Relaxed);
    let e = TRACE_VA_END.load(Ordering::Relaxed);
    e > s && va >= s && va < e
}

/// path: 1=map, 2=unmap, 3=sparse_sub, 4=sparse_unused, 5=sparse_stale,
///       6=sparse_non_table, 7=replace_sub, 8=replace_add,
///       9=replace_if_same_sub, 10=replace_if_same_add,
///       11=protect_clear, 12=protect_set_flags, 13=sparse_walk_error.
pub fn note_trace(path: usize, va: usize, pfn: usize, before: u32,
                  after: u32, flags: usize, aux: usize) {
    if !traced(pfn, va) {
        return;
    }
    let idx = TRACE_HEAD.fetch_add(1, Ordering::AcqRel) % TRACE_SLOTS;
    let s = &TRACE_EVENTS[idx];
    s.path.store(path, Ordering::Release);
    s.va.store(va, Ordering::Release);
    s.pfn.store(pfn, Ordering::Release);
    s.before.store(before, Ordering::Release);
    s.after.store(after, Ordering::Release);
    s.flags.store(flags, Ordering::Release);
    s.aux.store(aux, Ordering::Release);
}

/// Arms PFNs without clearing the ring: the probe arms a VA window before
/// touching pages (to capture installs), then adds the concrete PFNs after
/// reading them back, so the whole install -> teardown path stays in one log.
pub fn set_trace_pfns(pfns: [usize; 4]) {
    for i in 0..4 {
        TRACE_PFNS[i].store(pfns[i], Ordering::Release);
    }
}

/// Starting a new VA window starts a new trace session.
pub fn set_trace_va(start: usize, end: usize) {
    TRACE_VA_START.store(start, Ordering::Release);
    TRACE_VA_END.store(end, Ordering::Release);
    TRACE_HEAD.store(0, Ordering::Release);
}

pub fn clear_trace() {
    TRACE_HEAD.store(0, Ordering::Release);
    for i in 0..4 {
        TRACE_PFNS[i].store(0, Ordering::Release);
    }
    TRACE_VA_START.store(0, Ordering::Release);
    TRACE_VA_END.store(0, Ordering::Release);
}

pub fn trace_events() -> String {
    let head = TRACE_HEAD.load(Ordering::Acquire);
    let pfns = [
        TRACE_PFNS[0].load(Ordering::Acquire), TRACE_PFNS[1].load(Ordering::Acquire),
        TRACE_PFNS[2].load(Ordering::Acquire), TRACE_PFNS[3].load(Ordering::Acquire),
    ];
    let mut out = format!(
        "trace_head={head} trace_pfns={},{},{},{} trace_va=0x{:x}-0x{:x}\n",
        pfns[0], pfns[1], pfns[2], pfns[3],
        TRACE_VA_START.load(Ordering::Acquire), TRACE_VA_END.load(Ordering::Acquire));
    for i in head.saturating_sub(TRACE_SLOTS)..head {
        let s = &TRACE_EVENTS[i % TRACE_SLOTS];
        out.push_str(&format!(
            "trace seq={i} path={} va=0x{:x} pfn={} before={} after={} flags=0x{:x} aux={}\n",
            s.path.load(Ordering::Acquire), s.va.load(Ordering::Acquire),
            s.pfn.load(Ordering::Acquire), s.before.load(Ordering::Acquire),
            s.after.load(Ordering::Acquire), s.flags.load(Ordering::Acquire),
            s.aux.load(Ordering::Acquire)));
    }
    out
}
'''
s = MC.read_text(encoding="utf-8")
if "pub fn trace_events()" in s:
    raise SystemExit("slice-11 trace already present")
MC.write_text(s + TRACE, encoding="utf-8")
changes.append("mapcount.rs scoped trace ring")

# ---- table64.rs: path tags + skip/protect trace ---------------------------
T64 = K / "mm/page_table/src/table64.rs"
PATHS = [
    ("crate::mapcount::add(Into::<usize>::into(vaddr), paddr.as_usize(), page_size, flags);",
     "crate::mapcount::add(Into::<usize>::into(vaddr), paddr.as_usize(), page_size, flags, 1);"),
    ("crate::mapcount::sub(Into::<usize>::into(vaddr), old_paddr.as_usize(), size, old_flags);",
     "crate::mapcount::sub(Into::<usize>::into(vaddr), old_paddr.as_usize(), size, old_flags, 7);"),
    ("crate::mapcount::add(Into::<usize>::into(vaddr), paddr.as_usize(), size, flags);",
     "crate::mapcount::add(Into::<usize>::into(vaddr), paddr.as_usize(), size, flags, 8);"),
    ("crate::mapcount::sub(Into::<usize>::into(vaddr), old_paddr.as_usize(), expected.page_size(), old_flags);",
     "crate::mapcount::sub(Into::<usize>::into(vaddr), old_paddr.as_usize(), expected.page_size(), old_flags, 9);"),
    ("crate::mapcount::add(Into::<usize>::into(vaddr), paddr.as_usize(), expected.page_size(), flags);",
     "crate::mapcount::add(Into::<usize>::into(vaddr), paddr.as_usize(), expected.page_size(), flags, 10);"),
    ("crate::mapcount::sub(Into::<usize>::into(vaddr), paddr.as_usize(), size, flags);",
     "crate::mapcount::sub(Into::<usize>::into(vaddr), paddr.as_usize(), size, flags, 2);"),
    ("crate::mapcount::sub(Into::<usize>::into(start), entry.paddr().as_usize(), page_size, entry.flags());",
     "crate::mapcount::sub(Into::<usize>::into(start), entry.paddr().as_usize(), page_size, entry.flags(), 3);"),
]
for i, (old, new) in enumerate(PATHS):
    replace(T64, old, new, "table64.rs add/sub path tag #%d" % (i + 1))

replace(T64,
        """                    if !entry.is_present() {
                        crate::mapcount::note_skip(
                            1, start, entry.paddr().as_usize() >> 12,
                            entry.flags().bits(), shift);
                        start = next;
                        continue;
                    }""",
        """                    if !entry.is_present() {
                        let stale_pfn = entry.paddr().as_usize() >> 12;
                        let stale_flags = entry.flags().bits();
                        crate::mapcount::note_skip(1, start, stale_pfn, stale_flags, shift);
                        crate::mapcount::note_trace(5, start, stale_pfn, 0, 0, stale_flags, shift);
                        start = next;
                        continue;
                    }""", "table64.rs sparse stale trace")

replace(T64,
        """                        Err(PtError::NotMapped) => {
                            crate::mapcount::note_skip(4, start, 0, 0, shift);
                        }""",
        """                        Err(PtError::NotMapped) => {
                            crate::mapcount::note_skip(4, start, 0, 0, shift);
                            crate::mapcount::note_trace(13, start, 0, 0, 0, 0, shift);
                        }""", "table64.rs walk-error trace")

replace(T64,
        """                } else {
                    crate::mapcount::note_skip(
                        3, start, entry.paddr().as_usize() >> 12,
                        entry.flags().bits(), shift);
                }
            } else {
                crate::mapcount::note_skip(2, start, 0, 0, shift);
            }""",
        """                } else {
                    let nt_pfn = entry.paddr().as_usize() >> 12;
                    let nt_flags = entry.flags().bits();
                    crate::mapcount::note_skip(3, start, nt_pfn, nt_flags, shift);
                    crate::mapcount::note_trace(6, start, nt_pfn, 0, 0, nt_flags, shift);
                }
            } else {
                crate::mapcount::note_skip(2, start, 0, 0, shift);
                crate::mapcount::note_trace(4, start, 0, 0, 0, 0, shift);
            }""", "table64.rs unused / non-table trace")

replace(T64,
        """        if flags.is_empty() {
            entry.clear();
        } else {
            entry.set_flags(flags, size.is_huge());
        }""",
        """        if flags.is_empty() {
            crate::mapcount::note_trace(
                11, Into::<usize>::into(vaddr), entry.paddr().as_usize() >> 12,
                0, 0, entry.flags().bits(), 0);
            entry.clear();
        } else {
            crate::mapcount::note_trace(
                12, Into::<usize>::into(vaddr), entry.paddr().as_usize() >> 12,
                0, 0, flags.bits(), 0);
            entry.set_flags(flags, size.is_huge());
        }""", "table64.rs protect trace")

# ---- T: procfs trace nodes ------------------------------------------------
ROOT = K / "fs/filesystems/procfs/src/task_nodes/root.rs"
replace(ROOT,
        """                "xk-diag-reset",""",
        """                "xk-diag-reset",
                "xk-trace-pfn",
                "xk-trace-va",""",
        "procfs readdir trace nodes")

replace(ROOT,
        """        if name == "xk-ram-regions" {""",
        r'''        if name == "xk-trace-pfn" {
            return lookup.file(
                name,
                SimpleFile::new_regular(fs.clone(), CommandFile::new(|req| match req {
                    SimpleFileOperation::Read => Ok(Some(memspace::mapcount::trace_events())),
                    SimpleFileOperation::Write { data, .. } => {
                        let mut pfns = [0usize; 4];
                        if let Ok(text) = core::str::from_utf8(data) {
                            for (i, tok) in text.split_whitespace().take(4).enumerate() {
                                pfns[i] = usize::from_str_radix(tok, 16).unwrap_or(0);
                            }
                        }
                        memspace::mapcount::set_trace_pfns(pfns);
                        Ok(None)
                    }
                })),
            );
        }
        if name == "xk-trace-va" {
            return lookup.file(
                name,
                SimpleFile::new_regular(fs.clone(), CommandFile::new(|req| match req {
                    SimpleFileOperation::Read => Ok(Some(memspace::mapcount::trace_events())),
                    SimpleFileOperation::Write { data, .. } => {
                        if let Ok(text) = core::str::from_utf8(data) {
                            let mut it = text.split_whitespace();
                            let start = it.next().and_then(|v| usize::from_str_radix(v, 16).ok());
                            let end = it.next().and_then(|v| usize::from_str_radix(v, 16).ok());
                            if let (Some(start), Some(end)) = (start, end) {
                                memspace::mapcount::set_trace_va(start, end);
                            } else {
                                memspace::mapcount::set_trace_va(0, 0);
                            }
                        }
                        Ok(None)
                    }
                })),
            );
        }
        if name == "xk-ram-regions" {''',
        "procfs xk-trace-pfn / xk-trace-va")

print("slice11 changes applied:", len(changes))
for c in changes:
    print(" -", c)
