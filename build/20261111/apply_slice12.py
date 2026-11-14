"""slice-12 (task book 09) kernel changes.

W: all diagnostic event rings are gated by a default-OFF switch.
X: read-only present-leaf walker + /proc/<pid>/smaps_rollup with Pss,
   plus a VA-scoped companion node for the shared-page split experiment.
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(sys.argv[1]) / "kernel"
changes = []


def edit(rel, old, new, label, count=1):
    p = ROOT / rel
    s = p.read_text(encoding="utf-8")
    n = s.count(old)
    if n != count:
        raise SystemExit(f"{label}: expected {count} anchor(s), found {n}: {old[:70]!r}")
    p.write_text(s.replace(old, new, count), encoding="utf-8")
    changes.append((rel, label))


def inject_after_fn(rel, fn_prefix, label):
    p = ROOT / rel
    s = p.read_text(encoding="utf-8")
    m = re.search(r"^(pub )?fn " + re.escape(fn_prefix) + r"\(", s, re.M)
    if not m:
        raise SystemExit(f"{label}: fn anchor not found")
    # signatures may wrap over several lines; take the first "{\n" after them
    brace = s.find("{\n", m.end())
    if brace < 0 or brace - m.end() > 400:
        raise SystemExit(f"{label}: opening brace not found")
    guard = "    if !TRACE_ENABLED.load(Ordering::Relaxed) { return; }\n"
    s = s[:brace + 2] + guard + s[brace + 2:]
    p.write_text(s, encoding="utf-8")
    changes.append((rel, label))


# ---------------- W: trace switch, OFF by default ----------------
edit("mm/page_table/src/mapcount.rs",
     "use core::sync::atomic::{AtomicU32, AtomicUsize, Ordering};",
     "use core::sync::atomic::{AtomicBool, AtomicU32, AtomicUsize, Ordering};",
     "W0 AtomicBool import")

edit("mm/page_table/src/mapcount.rs",
     "static MAX_SEEN_PFN: AtomicUsize = AtomicUsize::new(0);",
     """static MAX_SEEN_PFN: AtomicUsize = AtomicUsize::new(0);

/// W (task book 09): diagnostics are OFF by default. The performance candidate
/// must not pay for event rings on the add/sub hot path. Writing a VA window or
/// `xk-trace-on` explicitly starts a diagnostic session.
static TRACE_ENABLED: AtomicBool = AtomicBool::new(false);
pub fn set_trace_enabled(on: bool) { TRACE_ENABLED.store(on, Ordering::Release); }
pub fn trace_enabled() -> bool { TRACE_ENABLED.load(Ordering::Acquire) }""",
     "W1 TRACE_ENABLED + accessors")

for fn, label in (("note_unmap", "W2 gate unmap ring"),
                  ("note_map", "W3 gate map ring"),
                  ("note_skip", "W4 gate skip ring"),
                  ("note_trace", "W5 gate trace ring")):
    inject_after_fn("mm/page_table/src/mapcount.rs", fn, label)

edit("mm/page_table/src/mapcount.rs",
     """pub fn set_trace_va(start: usize, end: usize) {
    TRACE_VA_START.store(start, Ordering::Release);""",
     """pub fn set_trace_va(start: usize, end: usize) {
    // Compatibility with the slice-11 driver: arming a VA window is an
    // explicit diagnostic opt-in. It never re-enables on the default path.
    if end > start { TRACE_ENABLED.store(true, Ordering::Release); }
    TRACE_VA_START.store(start, Ordering::Release);""",
     "W6 VA window opts in")

# ---------------- X1: read-only present-leaf walker ----------------
edit("mm/page_table/src/table64.rs",
     """    pub fn modify(&mut self) -> PageTableMut<'_, M, PTE, H> {
        PageTableMut::new(self)
    }""",
     """    /// X (task book 09): read-only walk over present leaf entries. Unlike a
    /// per-4K virtual-address scan this visits only populated tables, so a
    /// process with a multi-GiB sparse address space stays cheap. No
    /// allocation, no TLB flush, no PTE mutation.
    pub fn for_each_present_leaf<F>(&self, f: F)
    where F: FnMut(usize, PhysAddr, PagingFlags, PageSize) {
        let mut f = f;
        self.walk_present_levels(self.root_paddr(), 0, 0usize, &mut f);
    }

    fn walk_present_levels<F>(&self, table_paddr: PhysAddr, level: usize,
                              base_va: usize, f: &mut F)
    where F: FnMut(usize, PhysAddr, PagingFlags, PageSize) {
        let shift = 12 + 9 * (M::LEVELS - 1 - level);
        for (i, entry) in self.table_of(table_paddr).iter().enumerate() {
            if !entry.is_present() { continue; }
            let va = base_va + (i << shift);
            if entry.is_huge() {
                let size = if shift >= 18 { PageSize::Size1G } else { PageSize::Size2M };
                f(va, entry.paddr(), entry.flags(), size);
            } else if level + 1 < M::LEVELS && entry.is_table() {
                self.walk_present_levels(entry.paddr(), level + 1, va, f);
            } else if level + 1 >= M::LEVELS {
                f(va, entry.paddr(), entry.flags(), PageSize::Size4K);
            }
        }
    }

    pub fn modify(&mut self) -> PageTableMut<'_, M, PTE, H> {
        PageTableMut::new(self)
    }""",
     "X1 present-leaf walker")

# ---------------- X2: PSS computation on MmSpace ----------------
edit("mm/memspace/src/aspace.rs",
     """use alloc::{
    collections::{BTreeMap, VecDeque},
    sync::{Arc, Weak},
    vec::Vec,
};""",
     """use alloc::{
    collections::{BTreeMap, VecDeque},
    format,
    string::String,
    sync::{Arc, Weak},
    vec::Vec,
};""",
     "X2 alloc imports")

edit("mm/memspace/src/aspace.rs",
     """    /// Returns a mutable reference to the inner page table.
    pub const fn page_table_mut(&mut self) -> &mut PageTable {""",
     """    /// X (task book 09): PSS accounting for a virtual-address window.
    /// Returns (rss, pss, shared_rss, private_rss, count_missing) in bytes,
    /// except `count_missing` which counts present 4 KiB pages whose frame has
    /// no mapcount entry. DEVICE/UNCACHED page-table entries are excluded just
    /// as `mapcount::add/sub` does, so PSS and mapcount describe one object.
    pub fn pss_region(&self, start: usize, end: usize)
        -> (u64, u64, u64, u64, u64) {
        let (mut rss, mut pss, mut shared, mut private, mut missing) =
            (0u64, 0u64, 0u64, 0u64, 0u64);
        self.pgtbl.for_each_present_leaf(|va, pa, flags, size| {
            if va < start || va >= end { return; }
            // PagingFlags::DEVICE = 1<<4, UNCACHED = 1<<5 (page_table/defs.rs).
            if flags.bits() & 0x30 != 0 { return; }
            let n = (size as usize) / PAGE_SIZE_4K;
            let base_pfn = pa.as_usize() >> 12;
            for k in 0..n {
                let c = crate::mapcount::count(base_pfn + k);
                rss += PAGE_SIZE_4K as u64;
                if c == 0 {
                    missing += 1;
                } else {
                    pss += (PAGE_SIZE_4K as u64) / u64::from(c);
                    if c > 1 { shared += PAGE_SIZE_4K as u64; }
                    else { private += PAGE_SIZE_4K as u64; }
                }
            }
        });
        (rss, pss, shared, private, missing)
    }

    /// Linux-compatible minimal `/proc/<pid>/smaps_rollup` body.
    pub fn smaps_rollup(&self) -> String {
        let (rss, pss, shared, private, missing) =
            self.pss_region(0, 1usize << 48);
        // x-kernel has no per-page dirty tracking yet: all accounted bytes are
        // reported Clean and both Dirty fields are 0. Rss/Pss are unaffected.
        format!(
            "Rss:                {} kB\\nPss:                {} kB\\n\\
             Shared_Clean:       {} kB\\nShared_Dirty:       0 kB\\n\\
             Private_Clean:      {} kB\\nPrivate_Dirty:      0 kB\\n\\
             XkCountMissing:     {} pages\\n",
            rss / 1024, pss / 1024, shared / 1024, private / 1024, missing)
    }

    /// Returns a mutable reference to the inner page table.
    pub const fn page_table_mut(&mut self) -> &mut PageTable {""",
     "X2 pss_region + smaps_rollup")

# ---------------- X3: procfs nodes ----------------
edit("fs/filesystems/procfs/src/task_nodes/root.rs",
     '                "xk-trace-va",\n',
     '                "xk-trace-va",\n                "xk-trace-on",\n                "smaps_rollup",\n',
     "X3 child_names")

edit("fs/filesystems/procfs/src/task_nodes/root.rs",
     '        if name == "xk-diag-reset" {',
     '''        if let Some(hex) = name.strip_prefix("xk-pss-region-") {
            let mut parts = hex.splitn(2, '-');
            let start = parts.next().and_then(|v| usize::from_str_radix(v, 16).ok());
            let end = parts.next().and_then(|v| usize::from_str_radix(v, 16).ok());
            if let (Some(start), Some(end)) = (start, end) {
                return lookup.file(
                    name,
                    SimpleFile::new_regular(fs.clone(), {
                        let task_weak = task_weak.clone();
                        move || {
                            let task = upgrade_task(&task_weak)?;
                            let aspace = task.as_thread().process().address_space()?;
                            let (rss, pss, shared, private, missing) =
                                aspace.with_mapping_owner(|m|
                                    m.aspace().pss_region(start, end));
                            Ok(format!(
                                "rss_kb={} pss_kb={} shared_kb={} private_kb={} count_missing={}\\n",
                                rss / 1024, pss / 1024, shared / 1024,
                                private / 1024, missing).into_bytes())
                        }
                    }),
                );
            }
        }
        if name == "smaps_rollup" {
            return lookup.file(
                name,
                SimpleFile::new_regular(fs.clone(), {
                    let task_weak = task_weak.clone();
                    move || {
                        let task = upgrade_task(&task_weak)?;
                        let aspace = task.as_thread().process().address_space()?;
                        Ok(aspace.with_mapping_owner(|m|
                            m.aspace().smaps_rollup().into_bytes()))
                    }
                }),
            );
        }
        if name == "xk-trace-on" {
            return lookup.file(
                name,
                SimpleFile::new_regular(fs.clone(), CommandFile::new(|req| match req {
                    SimpleFileOperation::Read => Ok(Some(format!(
                        "trace_enabled={}\\n",
                        if memspace::mapcount::trace_enabled() { 1 } else { 0 }))),
                    SimpleFileOperation::Write { data, .. } => {
                        let on = core::str::from_utf8(data).unwrap_or("")
                            .trim().starts_with('1');
                        memspace::mapcount::set_trace_enabled(on);
                        Ok(None)
                    }
                })),
            );
        }
        if name == "xk-diag-reset" {''',
     "X3 nodes")

for rel, label in changes:
    print(f"OK  {rel:52} {label}")
print(f"TOTAL {len(changes)} changes")
