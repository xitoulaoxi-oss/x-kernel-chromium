#!/usr/bin/env python3
"""Located-fix patch for slice-9 (xk59 -> xk59b), run inside WSL.

Root cause found in guest-d1: TARGET_ASPACE was bound by the FIRST matching
fork caller, so the peer process consumed the injection. Its failed fork left
per-frame counts behind, which also broke sparse and reuse assertions.
Also fixes the M hole/table-external PFN classification and the L report.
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


# ---- L: bind identity at ARM time to the arming address space -------------
PRIV = K / "mm/memspace/src/backend/private.rs"
replace(PRIV,
        "let aspace_id = new_pgtbl.root_paddr().as_usize();",
        "let aspace_id = old_pgtbl.root_paddr().as_usize();",
        "private.rs use parent page-table root as identity")

INJ = K / "mm/memspace/src/inject.rs"
replace(INJ,
        """/// Child page-table root of the address space that first arms the injection.
pub static TARGET_ASPACE: AtomicUsize = AtomicUsize::new(0);

pub fn set_scope(start: usize, end: usize, pages: usize) {
    TARGET_START.store(start, Ordering::Release);
    TARGET_END.store(end, Ordering::Release);
    TARGET_ASPACE.store(0, Ordering::Release);
    FORK_FAIL_AFTER.store(if pages == 0 { usize::MAX } else { pages }, Ordering::Release);
}""",
        """/// Parent page-table root of the address space that armed the injection.
pub static TARGET_ASPACE: AtomicUsize = AtomicUsize::new(0);
/// Sticky copies for post-mortem reports (a later disarm must not erase them).
pub static LAST_BOUND_ASPACE: AtomicUsize = AtomicUsize::new(0);
pub static LAST_HIT_ASPACE: AtomicUsize = AtomicUsize::new(0);

pub fn set_scope(start: usize, end: usize, pages: usize, aspace_id: usize) {
    TARGET_START.store(start, Ordering::Release);
    TARGET_END.store(end, Ordering::Release);
    TARGET_ASPACE.store(aspace_id, Ordering::Release);
    if pages > 0 && aspace_id != 0 {
        LAST_BOUND_ASPACE.store(aspace_id, Ordering::Release);
    }
    FORK_FAIL_AFTER.store(if pages == 0 { usize::MAX } else { pages }, Ordering::Release);
}""",
        "inject.rs arm-time identity binding")

replace(INJ,
        """    // First caller binds the identity; every other address space is rejected.
    match TARGET_ASPACE.compare_exchange(0, aspace_id, Ordering::AcqRel, Ordering::Acquire) {
        Ok(_) => {}
        Err(bound) => { if bound != aspace_id { return false; } }
    }
    FORK_FAIL_AFTER.compare_exchange(limit, usize::MAX, Ordering::AcqRel, Ordering::Acquire).is_ok()
}""",
        """    let bound = TARGET_ASPACE.load(Ordering::Acquire);
    if bound == 0 || bound != aspace_id { return false; }
    if !FORK_FAIL_AFTER.compare_exchange(limit, usize::MAX, Ordering::AcqRel, Ordering::Acquire).is_ok() {
        return false;
    }
    LAST_HIT_ASPACE.store(aspace_id, Ordering::Release);
    true
}""",
        "inject.rs strict identity check")

replace(INJ,
        """    let bound = TARGET_ASPACE.load(Ordering::Acquire);
    let mut out = format!("rollback_events_total={head} target_aspace=0x{bound:x}\\n");""",
        """    let bound = LAST_BOUND_ASPACE.load(Ordering::Acquire);
    let hit = LAST_HIT_ASPACE.load(Ordering::Acquire);
    let mut out = format!(
        "rollback_events_total={head} target_aspace=0x{bound:x} last_hit_aspace=0x{hit:x}\\n");""",
        "inject.rs sticky report fields")

ROOT = K / "fs/filesystems/procfs/src/task_nodes/root.rs"
replace(ROOT,
        """                    CommandFile::new({
                        move |req| match req {
                            SimpleFileOperation::Read => Ok(Some(format!(
                                "{}\\n",
                                memspace::inject::FORK_FAIL_AFTER""",
        """                    CommandFile::new({
                        let task_weak = task_weak.clone();
                        move |req| match req {
                            SimpleFileOperation::Read => Ok(Some(format!(
                                "{}\\n",
                                memspace::inject::FORK_FAIL_AFTER""",
        "root.rs injection closure captures task")

replace(ROOT,
        """                                    if let (Some(start), Some(end), Some(pages)) = (start, end, pages) {
                                        memspace::inject::set_scope(start, end, pages);
                                        return Ok(None);
                                    }""",
        """                                    if let (Some(start), Some(end), Some(pages)) = (start, end, pages) {
                                        let aspace_id = upgrade_task(&task_weak)
                                            .and_then(|t| t.as_thread().process().address_space()
                                                .map(|a| a.lock().page_table_root().as_usize()))
                                            .unwrap_or(0);
                                        memspace::inject::set_scope(start, end, pages, aspace_id);
                                        return Ok(None);
                                    }""",
        "root.rs pass arming aspace id")

# ---- M: choose a real in-table gap between RAM regions --------------------
replace(ROOT,
        """    let mut max_end = 0usize;
    for r in memory_regions() {
        let start = r.paddr.as_usize();
        let end = start.saturating_add(r.size);""",
        """    let mut max_end = 0usize;
    let mut prev_end: Option<usize> = None;
    let mut hole_paddr: Option<usize> = None;
    for r in memory_regions() {
        let start = r.paddr.as_usize();
        let end = start.saturating_add(r.size);
        if let Some(pe) = prev_end {
            if start > pe && hole_paddr.is_none() {
                let cand = (pe + 0xfff) & !0xfff;
                if cand < start && (cand >> 12) < memspace::mapcount::MAX_FRAMES {
                    hole_paddr = Some(cand);
                }
            }
        }
        prev_end = Some(end);""",
        "root.rs find real RAM-region gap")

replace(ROOT,
        """    let hole_pfn = max_end >> 12;
    out.push_str(&format!(
        "pfn_class legal_zero pfn={} count={} in_table=true in_ram_region=true\\n",
        table_limit - 1, memspace::mapcount::count(table_limit - 1)));
    out.push_str(&format!(
        "pfn_class hole pfn={hole_pfn} count={} in_table={} in_ram_region=false\\n",
        memspace::mapcount::count(hole_pfn), hole_pfn < table_limit));""",
        """    let hole_pfn = hole_paddr.map(|p| p >> 12);
    out.push_str(&format!(
        "pfn_class legal_zero pfn={} count={} in_table=true in_ram_region=true\\n",
        table_limit - 1, memspace::mapcount::count(table_limit - 1)));
    match hole_pfn {
        Some(pfn) => out.push_str(&format!(
            "pfn_class hole pfn={pfn} count={} in_table=true in_ram_region=false gap_available=true\\n",
            memspace::mapcount::count(pfn))),
        None => out.push_str("pfn_class hole gap_available=false\\n"),
    }""",
        "root.rs distinct hole classification")

print("slice9b changes applied:", len(changes))
for c in changes:
    print(" -", c)
