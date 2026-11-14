#!/usr/bin/env python3
"""slice-10 R fix (xk60 -> xk60b), run inside WSL.

Located in guest-e1: PageTableMut::protect(flags = empty) calls entry.clear()
without mapcount::sub. The later unmap_sparse_table sees an all-zero entry and
treats it as unused, so the count can never be released. Evidence:
  SP10_PTE i=1 va=0x4000 present=0 pte_pfn=0 count=1
  skip_stale=0 skip_non_table=0 skip_walk_error=0 (only skip_unused)
  all three entry.clear() sites in table64.rs checked; 752 and 932 already
  subtract, 722 (protect) did not.
"""
import pathlib
import sys

DST = pathlib.Path(sys.argv[1])
K = DST / "kernel"
T64 = K / "mm/page_table/src/table64.rs"
s = T64.read_text(encoding="utf-8")
old = """        if flags.is_empty() {
            entry.clear();
        } else {
            entry.set_flags(flags, size.is_huge());
        }"""
new = """        if flags.is_empty() {
            // slice-10 R: a present PTE that is cleared here must release its
            // mapcount reference exactly once. unmap_sparse_table later sees an
            // unused (all-zero) entry and cannot subtract, and PageTableMut::
            // unmap returns NotMapped, so this is the only correct place.
            crate::mapcount::sub(
                Into::<usize>::into(vaddr), entry.paddr().as_usize(), size, entry.flags());
            entry.clear();
        } else {
            entry.set_flags(flags, size.is_huge());
        }"""
if s.count(old) != 1:
    raise SystemExit("PATTERN FAIL: protect empty-flags branch (found %d)" % s.count(old))
T64.write_text(s.replace(old, new), encoding="utf-8")
print("slice10b R fix applied: protect(empty) now subtracts before clear")
