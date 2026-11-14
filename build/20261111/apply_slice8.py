#!/usr/bin/env python3
"""Apply slice-8 changes to /home/xitoulaoxi/xk58 (run inside WSL)."""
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


# ---- H: bind injection to the child address-space identity -----------------
INJ = K / "mm/memspace/src/inject.rs"
replace(INJ,
        """pub static TARGET_END: AtomicUsize = AtomicUsize::new(0);
""",
        """pub static TARGET_END: AtomicUsize = AtomicUsize::new(0);
/// Child page-table root of the address space that first arms the injection.
pub static TARGET_ASPACE: AtomicUsize = AtomicUsize::new(0);
""", "inject.rs TARGET_ASPACE")
replace(INJ,
        """pub fn set_scope(start: usize, end: usize, pages: usize) {
    TARGET_START.store(start, Ordering::Release);
    TARGET_END.store(end, Ordering::Release);
    FORK_FAIL_AFTER.store(if pages == 0 { usize::MAX } else { pages }, Ordering::Release);
}""",
        """pub fn set_scope(start: usize, end: usize, pages: usize) {
    TARGET_START.store(start, Ordering::Release);
    TARGET_END.store(end, Ordering::Release);
    TARGET_ASPACE.store(0, Ordering::Release);
    FORK_FAIL_AFTER.store(if pages == 0 { usize::MAX } else { pages }, Ordering::Release);
}""", "inject.rs set_scope resets identity")
replace(INJ,
        """pub fn fork_fail_after_active(va: usize, mapped: usize) -> bool {
    let limit = FORK_FAIL_AFTER.load(Ordering::Acquire);
    if limit == usize::MAX { return false; }
    let start = TARGET_START.load(Ordering::Acquire);
    let end = TARGET_END.load(Ordering::Acquire);
    if !(end > start && va >= start && va < end && mapped >= limit) { return false; }
    FORK_FAIL_AFTER.compare_exchange(limit, usize::MAX, Ordering::AcqRel, Ordering::Acquire).is_ok()
}""",
        """pub fn fork_fail_after_active(va: usize, mapped: usize, aspace_id: usize) -> bool {
    let limit = FORK_FAIL_AFTER.load(Ordering::Acquire);
    if limit == usize::MAX { return false; }
    let start = TARGET_START.load(Ordering::Acquire);
    let end = TARGET_END.load(Ordering::Acquire);
    if !(end > start && va >= start && va < end && mapped >= limit) { return false; }
    // First caller binds the identity; every other address space is rejected.
    match TARGET_ASPACE.compare_exchange(0, aspace_id, Ordering::AcqRel, Ordering::Acquire) {
        Ok(_) => {}
        Err(bound) => { if bound != aspace_id { return false; } }
    }
    FORK_FAIL_AFTER.compare_exchange(limit, usize::MAX, Ordering::AcqRel, Ordering::Acquire).is_ok()
}""", "inject.rs identity-bound atomic hit")

PRIV = K / "mm/memspace/src/backend/private.rs"
replace(PRIV,
        "if crate::inject::fork_fail_after_active(Into::<usize>::into(vaddr), mapped.len()) {",
        """let aspace_id = new_pgtbl.root_paddr().as_usize();
                if crate::inject::fork_fail_after_active(
                    Into::<usize>::into(vaddr), mapped.len(), aspace_id) {""",
        "private.rs pass aspace_id")

# ---- I/J: attribute + high-frame accounting diagnostics -------------------
MC = K / "mm/page_table/src/mapcount.rs"
s = MC.read_text(encoding="utf-8")
if "pub fn diagnostics()" not in s:
    s += r'''

/// Diagnostic-only: exercise the accounting predicate on a high (>=4 GiB)
/// RAM frame with device and normal attributes, using the same add/sub hook
/// as a real PTE install. This proves attribute-based exclusion and high-PFN
/// add/sub symmetry at the accounting layer; it is NOT a real device PTE walk.
pub fn diagnostics() -> String {
    use alloc::format;
    let pfn = 0x120000usize;
    let paddr = pfn << 12;
    let va = 0x70000000usize;
    let normal = PagingFlags::READ | PagingFlags::WRITE | PagingFlags::USER;
    let device = PagingFlags::READ | PagingFlags::WRITE | PagingFlags::USER | PagingFlags::DEVICE;
    let mut out = String::new();
    let b0 = count(pfn);
    add(va, paddr, PageSize::Size4K, device);
    let d1 = count(pfn);
    sub(va, paddr, PageSize::Size4K, device);
    let d2 = count(pfn);
    out.push_str(&format!(
        "device_probe pfn={} paddr=0x{:x} before={} after_map={} after_unmap={}\n",
        pfn, paddr, b0, d1, d2));
    let n0 = count(pfn);
    add(va, paddr, PageSize::Size4K, normal);
    let n1 = count(pfn);
    sub(va, paddr, PageSize::Size4K, normal);
    let n2 = count(pfn);
    out.push_str(&format!(
        "normal_probe pfn={} before={} after_map={} after_unmap={}\n", pfn, n0, n1, n2));
    out.push_str(&format!(
        "high_frame pfn={} physical_4gib_above={} table_frames={}\n",
        pfn, paddr >= 0x100000000, MAX_FRAMES));
    out
}
'''
    MC.write_text(s, encoding="utf-8")
    changes.append("mapcount.rs diagnostics()")

ROOT = K / "fs/filesystems/procfs/src/task_nodes/root.rs"
replace(ROOT,
        """                "xk-unmap-events",""",
        """                "xk-unmap-events",
                "xk-diag",""",
        "procfs readdir xk-diag")
replace(ROOT,
        """        if name == "xk-unmap-events" {
            return lookup.file(
                name,
                SimpleFile::new_regular(fs.clone(), || Ok(memspace::mapcount::unmap_events().into_bytes())),
            );
        }""",
        """        if name == "xk-unmap-events" {
            return lookup.file(
                name,
                SimpleFile::new_regular(fs.clone(), || Ok(memspace::mapcount::unmap_events().into_bytes())),
            );
        }
        if name == "xk-diag" {
            return lookup.file(
                name,
                SimpleFile::new_regular(fs.clone(), || Ok(memspace::mapcount::diagnostics().into_bytes())),
            );
        }""",
        "procfs xk-diag node")

print("slice8 changes applied:", len(changes))
for c in changes:
    print(" -", c)
