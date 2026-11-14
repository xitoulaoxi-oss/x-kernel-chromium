#!/usr/bin/env python3
"""Derive slice-10 probe, driver and VM runner from the slice-9 originals."""
import pathlib

REPO = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")


def lf(path, text):
    p = REPO / path
    p.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))
    return p


# ---- probe ---------------------------------------------------------------
s = (REPO / "build/20261111/xkroll9_test.c").read_text(encoding="utf-8")
for a, b in (("RB9_", "RB10_"), ("SP9_", "SP10_"), ("SH9_", "SH10_"),
             ("RE9_", "RE10_"), ("RS9_", "RS10_"), ("xk-go-rb9", "xk-go-rb10")):
    s = s.replace(a, b)

HELPERS = r'''
/* Q: read the real PTE for a VA after unmap, and snapshot the histogram. */
static int read_pte_present(unsigned long va, unsigned long *pfn, int *present) {
    char p[128], buf[512];
    FILE *f;
    path_va(p, sizeof(p), va);
    f = fopen(p, "r");
    *present = -1;
    *pfn = 0;
    if (!f) return -1;
    if (fgets(buf, sizeof(buf), f)) {
        if (strstr(buf, "present=0")) *present = 0;
        else if (strstr(buf, "pfn=")) { *present = 1; *pfn = decval(buf, "pfn="); }
    }
    fclose(f);
    return 0;
}
static void print_histogram(const char *tag) {
    char buf[512];
    FILE *f = fopen("/proc/self/xk-mapcount", "r");
    if (!f) { printf("HIST %s NOFILE\n", tag); return; }
    if (fgets(buf, sizeof(buf), f)) printf("HIST %s %s", tag, buf);
    fclose(f);
}

'''
marker = "static int mode_sparse(void) {"
if marker not in s:
    raise SystemExit("sparse marker missing")
s = s.replace(marker, HELPERS + marker, 1)
s = s.replace(
    '    if (p == MAP_FAILED) { perror("mmap"); return 1; }\n'
    '    for (i = 0; i < 4; i++) p[i * 4096] = (char)i;',
    '    if (p == MAP_FAILED) { perror("mmap"); return 1; }\n'
    '    print_histogram("sparse_before");\n'
    '    for (i = 0; i < 4; i++) p[i * 4096] = (char)i;', 1)

sparse_tail = '    printf("SP10_DONE fail=%d\\n", fail);'
sparse_new = r'''    for (i = 0; i < 2; i++) {
        unsigned long va = (unsigned long)(p + (2 + i) * 4096);
        unsigned long pte_pfn = 0;
        int present = -1, prc = read_pte_present(va, &pte_pfn, &present);
        printf("SP10_PTE i=%d va=0x%lx rc=%d present=%d pte_pfn=%lu count=%lu\n",
               i, va, prc, present, pte_pfn, h2[i]);
    }
    print_histogram("sparse_after");
    printf("SP10_DONE fail=%d\n", fail);'''
if sparse_tail not in s:
    raise SystemExit("sparse tail missing")
s = s.replace(sparse_tail, sparse_new, 1)

reuse_tail = '    for (iter = 1; iter <= 60 && !hit; iter++) {'
reuse_new = r'''    for (i = 0; i < 8; i++) {
        unsigned long va = (unsigned long)(p + i * 4096);
        unsigned long pte_pfn = 0;
        int present = -1, prc = read_pte_present(va, &pte_pfn, &present);
        printf("RE10_PTE i=%d va=0x%lx rc=%d present=%d pte_pfn=%lu\n",
               i, va, prc, present, pte_pfn);
    }
    for (iter = 1; iter <= 60 && !hit; iter++) {'''
if reuse_tail not in s:
    raise SystemExit("reuse tail missing")
s = s.replace(reuse_tail, reuse_new, 1)
p_probe = lf("build/20261111/xkroll10_test.c", s)

# ---- driver (LF only) -----------------------------------------------------
d = (REPO / "guest/rollall-test10.sh").read_text(encoding="utf-8")
d = d.replace("xkroll9_test", "xkroll10_test")
d = d.replace("RB9_", "RB10_")
d = d.replace("ALL10_BEGIN", "ALL11_BEGIN").replace("ALL10_END", "ALL11_END")
d = d.replace("xk-go-rb9", "xk-go-rb10").replace("xk-rb9.log", "xk-rb10.log")

COLLECT = r'''echo "MAP_EVENTS_BEGIN"
cat /proc/self/xk-map-events 2>/dev/null | tail -50
echo "MAP_EVENTS_END"
echo "UNMAP_EVENTS_BEGIN"
cat /proc/self/xk-unmap-events 2>/dev/null | tail -50
echo "UNMAP_EVENTS_END"
echo "UNMAP_SKIPS_BEGIN"
cat /proc/self/xk-unmap-skips 2>/dev/null | tail -60
echo "UNMAP_SKIPS_END"
'''
d = d.replace('echo "--- sparse ---"',
              'echo 1 > /proc/self/xk-diag-reset 2>/dev/null\necho "--- sparse ---"', 1)
d = d.replace('echo "SPARSE_EXIT=$?"\n',
              'echo "SPARSE_EXIT=$?"\necho "SPARSE_STAGE_EVENTS_BEGIN"\n' + COLLECT +
              'echo "SPARSE_STAGE_EVENTS_END"\n', 1)
d = d.replace('echo "--- shared ---"',
              'echo 1 > /proc/self/xk-diag-reset 2>/dev/null\necho "--- shared ---"', 1)
d = d.replace('echo "--- reuse ---"',
              'echo 1 > /proc/self/xk-diag-reset 2>/dev/null\necho "--- reuse ---"', 1)
d = d.replace('echo "REUSE_EXIT=$?"\n',
              'echo "REUSE_EXIT=$?"\necho "REUSE_STAGE_EVENTS_BEGIN"\n' + COLLECT +
              'echo "REUSE_STAGE_EVENTS_END"\n', 1)
d = d.replace('echo "--- rss ---"',
              'echo 1 > /proc/self/xk-diag-reset 2>/dev/null\necho "--- rss ---"', 1)
# remove the now-redundant late unmap block (stage-local windows supersede it)
d = d.replace('echo "UNMAP_EVENTS_BEGIN"\ncat /proc/self/xk-unmap-events 2>/dev/null | tail -40\necho "UNMAP_EVENTS_END"\n', '', 1)
p_driver = lf("guest/rollall-test11.sh", d)

# ---- runner ---------------------------------------------------------------
r = (REPO / "build/20261111/run_slice9b_vm.py").read_text(encoding="utf-8")
for a, b in (("xk-mapcount-slice-9b.bin", "xk-mapcount-slice-10.bin"),
             ("xkroll9_test", "xkroll10_test"),
             ("rollall-test10.sh", "rollall-test11.sh"),
             ("ALL10_END", "ALL11_END"),
             ('"guest-d2"', '"guest-e1"'),
             ('"candidate": "xk-mapcount-slice-9b"', '"candidate": "xk-mapcount-slice-10"')):
    r = r.replace(a, b)
r = r.replace('        "cat /proc/self/xk-ram-regions",\n',
              '        "cat /proc/self/xk-ram-regions",\n'
              '        "cat /proc/self/xk-unmap-skips | head -1",\n', 1)
r = r.replace(
    '    "last_hit_aspace": re.findall(r"last_hit_aspace=(0x[0-9a-f]+)", text),',
    '    "last_hit_aspace": re.findall(r"last_hit_aspace=(0x[0-9a-f]+)", text),\n'
    '    "map_events": re.findall(r"map_event seq=\\d+ va=0x([0-9a-f]+) pfn=(\\d+) before=(\\d+) after=(\\d+) flags=0x([0-9a-f]+)", text),\n'
    '    "skip_events": re.findall(r"skip_event seq=\\d+ kind=(\\d+) va=0x([0-9a-f]+) pfn=(\\d+) flags=0x([0-9a-f]+) shift=(\\d+)", text),\n'
    '    "skip_header": re.findall(r"(skip_events_total=\\d+ skip_unused=\\d+ skip_stale=\\d+ skip_non_table=\\d+ skip_walk_error=\\d+)", text),\n'
    '    "sparse_pte": re.findall(r"SP10_PTE i=(\\d+) va=0x([0-9a-f]+) rc=(-?\\d+) present=(-?\\d+) pte_pfn=(\\d+) count=(\\d+)", text),\n'
    '    "reuse_pte": re.findall(r"RE10_PTE i=(\\d+) va=0x([0-9a-f]+) rc=(-?\\d+) present=(-?\\d+) pte_pfn=(\\d+)", text),\n'
    '    "histograms": re.findall(r"HIST (\\S+) ([^\\n]*)", text),')
p_runner = lf("build/20261111/run_slice10_vm.py", r)

print("slice10 assets written")
for p in (p_probe, p_driver, p_runner):
    b = p.read_bytes()
    print(p.relative_to(REPO).as_posix(), "CR", b.count(b"\r"), "bytes", len(b))
