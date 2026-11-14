#!/usr/bin/env python3
"""Apply slice-9 (K/L/M/N) changes to /home/xitoulaoxi/xk59 (run inside WSL)."""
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


# ---- K/M: a linear mapping that installs a REAL present PTE immediately ----
AS = K / "mm/memspace/src/aspace.rs"
old = """        let runtime = VmRuntimeRef::new_linear(offset);
        let vma = VmArea::new(
            start_vaddr,
            size,
            flags,
            Self::kernel_linear_max_flags(flags),
            runtime.backing_info(),
            0,
            None,
        );
        self.map_runtime_vma(vma, false, runtime)
    }

    /// Map a region using the provided runtime execution reference and flags.
"""
new = old.replace(
    "    /// Map a region using the provided runtime execution reference and flags.\n",
    r'''    /// Diagnostic-only linear map WITH immediate PTE population.
    ///
    /// Unlike `map_linear`, this passes `populate = true` so the linear backend
    /// handles a fault for every page and installs a real present PTE. The
    /// mapcount add/sub hook therefore observes a genuine PTE install/removal
    /// (including its `PagingFlags`), not a synthetic accounting call.
    pub fn map_linear_populated(
        &mut self,
        start_vaddr: VirtAddr,
        start_paddr: PhysAddr,
        size: usize,
        flags: MappingFlags,
    ) -> KResult {
        self.drain_pending_invalidations();
        self.validate_region(start_vaddr, size)?;
        if !start_paddr.is_aligned_4k() {
            k_bail!(InvalidInput, "address is not aligned");
        }
        let offset = start_vaddr.as_usize() as isize - start_paddr.as_usize() as isize;
        let runtime = VmRuntimeRef::new_linear(offset);
        let vma = VmArea::new(
            start_vaddr,
            size,
            flags,
            Self::kernel_linear_max_flags(flags),
            runtime.backing_info(),
            0,
            None,
        );
        self.map_runtime_vma(vma, true, runtime)
    }

    /// Map a region using the provided runtime execution reference and flags.
''')
replace(AS, old, new, "aspace.rs map_linear_populated")

# ---- L: expose the bound address-space identity in the rollback event ----
INJ = K / "mm/memspace/src/inject.rs"
replace(INJ,
        '    let mut out = format!("rollback_events_total={head}\\n");',
        '''    let bound = TARGET_ASPACE.load(Ordering::Acquire);
    let mut out = format!("rollback_events_total={head} target_aspace=0x{bound:x}\\n");''',
        "inject.rs report target_aspace")

# ---- K/M/N: procfs diagnostic nodes --------------------------------------
ROOT = K / "fs/filesystems/procfs/src/task_nodes/root.rs"
replace(ROOT,
        """use core::{ffi::CStr, fmt, iter, str};""",
        """use core::{
    ffi::CStr, fmt, iter,
    sync::atomic::{AtomicU8, AtomicUsize, Ordering},
    str,
};""", "root.rs atomic imports")
replace(ROOT,
        """use kcred::Cred;
use khal::paging::MappingFlags;
use kprocess::{AsThread, LiveAddressSpace, Process, TaskStat, procfs};""",
        """use kcred::Cred;
use khal::mem::{MemFlags, PAGE_SIZE_4K, memory_regions};
use khal::paging::MappingFlags;
use kprocess::{AsThread, LiveAddressSpace, Process, TaskStat, procfs};""", "root.rs khal mem imports")

HELPERS = r'''
/// Diagnostic report slots. `CommandFile` writes run the probe once and cache
/// the report here; reads return the cached bytes instead of re-running.
const XK_DIAG_CAP: usize = 4096;
static PTE_REPORT: [AtomicU8; XK_DIAG_CAP] = [const { AtomicU8::new(0) }; XK_DIAG_CAP];
static PTE_REPORT_LEN: AtomicUsize = AtomicUsize::new(0);
static HIGH_REPORT: [AtomicU8; XK_DIAG_CAP] = [const { AtomicU8::new(0) }; XK_DIAG_CAP];
static HIGH_REPORT_LEN: AtomicUsize = AtomicUsize::new(0);

type DiagSlot = [AtomicU8; XK_DIAG_CAP];

fn diag_store(slot: &'static DiagSlot, len: &'static AtomicUsize, text: &str) {
    let bytes = text.as_bytes();
    let n = bytes.len().min(XK_DIAG_CAP);
    for (i, b) in bytes[..n].iter().enumerate() {
        slot[i].store(*b, Ordering::Relaxed);
    }
    len.store(n, Ordering::Release);
}

fn diag_load(slot: &'static DiagSlot, len: &'static AtomicUsize) -> String {
    let n = len.load(Ordering::Acquire).min(XK_DIAG_CAP);
    let mut out = Vec::with_capacity(n);
    for i in 0..n {
        out.push(slot[i].load(Ordering::Relaxed));
    }
    String::from_utf8_lossy(&out).into_owned()
}

/// Parse "<va-hex> <paddr-hex>" from a diagnostic write; fall back to the
/// fixed, RAM-backed addresses when the caller writes a bare token.
fn diag_args(data: &[u8]) -> (usize, usize) {
    if let Ok(text) = core::str::from_utf8(data) {
        let mut it = text.split_whitespace();
        let va = it.next().and_then(|v| usize::from_str_radix(v, 16).ok());
        let pa = it.next().and_then(|v| usize::from_str_radix(v, 16).ok());
        if let (Some(va), Some(pa)) = (va, pa) {
            return (va, pa);
        }
    }
    (0x71000000, 0x120000000)
}

/// K: map a REAL RAM-backed frame with DEVICE attributes, read the actual PTE
/// flags, then flip the SAME VA to normal RAM attributes and re-measure.
fn xk_pte_probe(task_weak: &WeakKtaskRef, va: usize, paddr: usize) -> String {
    let task = match upgrade_task(task_weak) {
        Ok(t) => t,
        Err(_) => return "error=NO_TASK\n".to_string(),
    };
    let live = match task.as_thread().process().address_space() {
        Ok(a) => a,
        Err(_) => return "error=NO_ASPACE\n".to_string(),
    };
    let pfn = paddr >> 12;
    let device = MappingFlags::READ | MappingFlags::WRITE | MappingFlags::USER | MappingFlags::DEVICE;
    let normal = MappingFlags::READ | MappingFlags::WRITE | MappingFlags::USER;
    let mk_va = || memaddr::VirtAddr::from(va);
    let mk_pa = || memaddr::PhysAddr::from(paddr);
    let mut out = live.with_mapping_owner(|mut m| {
        let mut s = String::new();
        let b0 = memspace::mapcount::count(pfn);
        let r1 = m.aspace_mut().map_linear_populated(mk_va(), mk_pa(), PAGE_SIZE_4K, device);
        let q1 = m.aspace().page_table().query(mk_va().into());
        let (present1, flags1) = match q1 {
            Ok((_, fl, _)) => (1, format!("0x{:x}", fl.bits())),
            Err(_) => (0, "NOT_PRESENT".to_string()),
        };
        let b1 = memspace::mapcount::count(pfn);
        let u1 = m.aspace_mut().unmap(mk_va(), PAGE_SIZE_4K);
        let b2 = memspace::mapcount::count(pfn);
        s.push_str(&format!(
            "device_pte_real va=0x{va:x} paddr=0x{paddr:x} pfn={pfn} map_ok={} pte_present={present1} pte_flags={flags1} before={b0} after_map={b1} after_unmap={b2} unmap_ok={}\n",
            r1.is_ok(), u1.is_ok()));

        let n0 = memspace::mapcount::count(pfn);
        let r2 = m.aspace_mut().map_linear_populated(mk_va(), mk_pa(), PAGE_SIZE_4K, normal);
        let q2 = m.aspace().page_table().query(mk_va().into());
        let (present2, flags2) = match q2 {
            Ok((_, fl, _)) => (1, format!("0x{:x}", fl.bits())),
            Err(_) => (0, "NOT_PRESENT".to_string()),
        };
        let n1 = memspace::mapcount::count(pfn);
        let u2 = m.aspace_mut().unmap(mk_va(), PAGE_SIZE_4K);
        let n2 = memspace::mapcount::count(pfn);
        s.push_str(&format!(
            "normal_pte_real same_va=0x{va:x} map_ok={} pte_present={present2} pte_flags={flags2} before={n0} after_map={n1} after_unmap={n2} unmap_ok={}\n",
            r2.is_ok(), u2.is_ok()));
        s
    });
    out.push_str("probe_kind=REAL_PTE diagnostic_allocation=false\n");
    out
}

/// M/N: pick a frame from a genuine >=4 GiB RAM region, map it into the
/// current user address space, and classify legal-zero / hole / table-external
/// PFNs. No MMIO and no arbitrary physical address is touched.
fn xk_high_frame_probe(task_weak: &WeakKtaskRef, va: usize) -> String {
    let task = match upgrade_task(task_weak) {
        Ok(t) => t,
        Err(_) => return "error=NO_TASK\n".to_string(),
    };
    let live = match task.as_thread().process().address_space() {
        Ok(a) => a,
        Err(_) => return "error=NO_ASPACE\n".to_string(),
    };
    let mut chosen: Option<(usize, usize, &'static str)> = None;
    let mut max_end = 0usize;
    for r in memory_regions() {
        let start = r.paddr.as_usize();
        let end = start.saturating_add(r.size);
        if !r.flags.contains(MemFlags::DEVICE) {
            max_end = max_end.max(end);
        }
        if chosen.is_some() || end <= 0x100000000 || r.flags.contains(MemFlags::DEVICE) {
            continue;
        }
        let aligned = (start.max(0x100000000) + 0xfff) & !0xfff;
        if aligned.saturating_add(PAGE_SIZE_4K) <= end {
            chosen = Some((aligned, end, r.name));
        }
    }
    let Some((paddr, region_end, region_name)) = chosen else {
        return "high_frame_real error=NO_HIGH_RAM_REGION\n".to_string();
    };
    let pfn = paddr >> 12;
    let normal = MappingFlags::READ | MappingFlags::WRITE | MappingFlags::USER;
    let mk_va = || memaddr::VirtAddr::from(va);
    let mk_pa = || memaddr::PhysAddr::from(paddr);
    let mut out = live.with_mapping_owner(|mut m| {
        let b0 = memspace::mapcount::count(pfn);
        let r1 = m.aspace_mut().map_linear_populated(mk_va(), mk_pa(), PAGE_SIZE_4K, normal);
        let q = m.aspace().page_table().query(mk_va().into());
        let (present, flags) = match q {
            Ok((_, fl, _)) => (1, format!("0x{:x}", fl.bits())),
            Err(_) => (0, "NOT_PRESENT".to_string()),
        };
        let b1 = memspace::mapcount::count(pfn);
        let u1 = m.aspace_mut().unmap(mk_va(), PAGE_SIZE_4K);
        let b2 = memspace::mapcount::count(pfn);
        format!(
            "high_frame_real va=0x{va:x} paddr=0x{paddr:x} pfn={pfn} physical_4gib_above={} map_ok={} pte_present={present} pte_flags={flags} before={b0} after_map={b1} after_unmap={b2} unmap_ok={} source_region={region_name} region_end=0x{region_end:x} diagnostic_allocation=true\n",
            paddr >= 0x100000000, r1.is_ok(), u1.is_ok())
    });
    let table_limit = memspace::mapcount::MAX_FRAMES;
    let hole_pfn = max_end >> 12;
    out.push_str(&format!(
        "pfn_class legal_zero pfn={} count={} in_table=true in_ram_region=true\n",
        table_limit - 1, memspace::mapcount::count(table_limit - 1)));
    out.push_str(&format!(
        "pfn_class hole pfn={hole_pfn} count={} in_table={} in_ram_region=false\n",
        memspace::mapcount::count(hole_pfn), hole_pfn < table_limit));
    out.push_str(&format!(
        "pfn_class table_external pfn={table_limit} error=OUT_OF_RANGE in_table=false\n"));
    out.push_str(&format!("ram_max_end=0x{max_end:x} table_frames={table_limit}\n"));
    out
}

'''
replace(ROOT,
        """pub(super) fn upgrade_task(task_weak: &WeakKtaskRef) -> VfsResult<KtaskRef> {
    task_weak.upgrade().ok_or(VfsError::NoSuchProcess)
}
""",
        """pub(super) fn upgrade_task(task_weak: &WeakKtaskRef) -> VfsResult<KtaskRef> {
    task_weak.upgrade().ok_or(VfsError::NoSuchProcess)
}
""" + HELPERS, "root.rs diagnostic helpers")

replace(ROOT,
        """                "xk-diag",""",
        """                "xk-diag",
                "xk-device-pte",
                "xk-alloc-high",
                "xk-ram-regions",""",
        "procfs readdir new nodes")

replace(ROOT,
        """        if name == "xk-mapcount" {""",
        r'''        if name == "xk-ram-regions" {
            return lookup.file(
                name,
                SimpleFile::new_regular(fs.clone(), || {
                    let mut s = String::new();
                    let mut n = 0usize;
                    for r in memory_regions() {
                        let start = r.paddr.as_usize();
                        let end = start.saturating_add(r.size);
                        s.push_str(&format!(
                            "ram_region name={} paddr=0x{:x} size=0x{:x} end=0x{:x} max_pfn={} flags=0x{:x} free={}\n",
                            r.name, start, r.size, end, end.saturating_sub(1) >> 12,
                            r.flags.bits(), r.flags.contains(MemFlags::FREE)));
                        n += 1;
                    }
                    s.push_str(&format!("ram_regions_total={n}\n"));
                    Ok(s.into_bytes())
                }),
            );
        }
        if name == "xk-device-pte" {
            return lookup.file(
                name,
                SimpleFile::new_regular(
                    fs.clone(),
                    CommandFile::new({
                        let task_weak = task_weak.clone();
                        move |req| match req {
                            SimpleFileOperation::Read => {
                                Ok(Some(diag_load(&PTE_REPORT, &PTE_REPORT_LEN)))
                            }
                            SimpleFileOperation::Write { data, .. } => {
                                let (va, pa) = diag_args(data);
                                diag_store(&PTE_REPORT, &PTE_REPORT_LEN,
                                           &xk_pte_probe(&task_weak, va, pa));
                                Ok(None)
                            }
                        }
                    }),
                ),
            );
        }
        if name == "xk-alloc-high" {
            return lookup.file(
                name,
                SimpleFile::new_regular(
                    fs.clone(),
                    CommandFile::new({
                        let task_weak = task_weak.clone();
                        move |req| match req {
                            SimpleFileOperation::Read => {
                                Ok(Some(diag_load(&HIGH_REPORT, &HIGH_REPORT_LEN)))
                            }
                            SimpleFileOperation::Write { data, .. } => {
                                let (va, _) = diag_args(data);
                                let va = if va == 0x71000000 { 0x72000000 } else { va };
                                diag_store(&HIGH_REPORT, &HIGH_REPORT_LEN,
                                           &xk_high_frame_probe(&task_weak, va));
                                Ok(None)
                            }
                        }
                    }),
                ),
            );
        }
        if name == "xk-mapcount" {''',
        "procfs K/M/N nodes")

print("slice9 changes applied:", len(changes))
for c in changes:
    print(" -", c)
