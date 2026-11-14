#!/usr/bin/env python3
"""Derive slice-9 probe, driver and VM runner from the slice-8 originals."""
import pathlib

REPO = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")


def lf(path, text):
    p = REPO / path
    p.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))
    return p


# ---- probe ---------------------------------------------------------------
s = (REPO / "build/20261111/xkroll8_test.c").read_text(encoding="utf-8")
for a, b in (("RB8_", "RB9_"), ("SP8_", "SP9_"), ("SH8_", "SH9_"),
             ("RE8_", "RE9_"), ("RS8_", "RS9_"), ("xk-go-rb8", "xk-go-rb9")):
    s = s.replace(a, b)

PEER = r'''
/* L: second process maps the SAME VA while the target is armed, then forks. */
static int mode_peer(const char *base_txt, int pages) {
    unsigned long base = strtoul(base_txt, NULL, 0);
    size_t len = (size_t)4096 * (size_t)pages;
    int i, st = 0;
    char p[128];
    unsigned long pfn = 0, count = 0;
    char *m = mmap((void *)base, len, PROT_READ | PROT_WRITE,
                   MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0);
    printf("PEER pid=%d base=0x%lx pages=%d map=%s\n", getpid(), base, pages,
           m == MAP_FAILED ? "FAILED" : "OK");
    fflush(stdout);
    if (m == MAP_FAILED || (unsigned long)m != base) {
        chk(0, "peer_fixed_va");
        return 1;
    }
    for (i = 0; i < pages; i++) m[i * 4096] = (char)(i + 1);
    for (i = 0; i < pages; i++) {
        path_va(p, sizeof(p), base + (unsigned long)i * 4096);
        int r1 = read_field(p, "pfn=", &pfn);
        int r2 = read_field(p, "count=", &count);
        printf("PEER_PARENT off=%d rc=%d,%d pfn=%lu count=%lu\n",
               i, r1, r2, pfn, count);
        chk(r1 == 0 && r2 == 0 && count == 1, "peer_parent_count_one");
    }
    errno = 0;
    pid_t c = fork();
    if (c == 0) _exit(0);
    printf("PEER_FORK pid=%d errno=%d\n", (int)c, errno);
    chk(c > 0, "peer_fork_ok");
    if (c > 0) {
        waitpid(c, &st, 0);
        printf("PEER_FORK_STATUS status=%d\n", st);
        chk(WIFEXITED(st) && WEXITSTATUS(st) == 0, "peer_fork_clean_exit");
    }
    munmap(m, len);
    printf("PEER_DONE fail=%d\n", fail);
    return fail;
}

'''
marker = "int main(int argc, char **argv) {"
if marker not in s:
    raise SystemExit("main marker missing")
s = s.replace(marker, PEER + marker, 1)
s = s.replace(
    'usage: %s rollback|sparse|shared|reuse|rss <go>\\n',
    'usage: %s rollback|sparse|shared|reuse|rss|peer <go>\\n')
s = s.replace(
    '    if (!strcmp(m, "rss")) return mode_rss();',
    '    if (!strcmp(m, "rss")) return mode_rss();\n'
    '    if (!strcmp(m, "peer")) return mode_peer(\n'
    '        argc > 2 ? argv[2] : "1610612736", argc > 3 ? atoi(argv[3]) : 4);')
p_probe = lf("build/20261111/xkroll9_test.c", s)

# ---- driver (LF only) -----------------------------------------------------
d = (REPO / "guest/rollall-test9.sh").read_text(encoding="utf-8")
d = d.replace("xkroll8_test", "xkroll9_test")
d = d.replace("RB8_", "RB9_")
d = d.replace("ALL9_BEGIN", "ALL10_BEGIN").replace("ALL9_END", "ALL10_END")
d = d.replace("xk-go-rb8", "xk-go-rb9").replace("xk-rb8.log", "xk-rb9.log")
d = d.replace(
    """sh -c 'echo ISOLATED_FORK_OK'
echo "ISOLATED_FORK_RC=$?\"""",
    """echo "PEER_BEGIN"
"$T" peer "$BAS" 4
echo "PEER_EXIT=$?"
echo "PEER_END\"""")

EXTRA = r'''echo "RAM_REGIONS_BEGIN"
cat /proc/self/xk-ram-regions 2>/dev/null
echo "RAM_REGIONS_END"
echo "DEVICE_PTE_BEGIN"
echo "71000000 120000000" > /proc/self/xk-device-pte 2>/dev/null
echo "DEVICE_PTE_WRITE_RC=$?"
cat /proc/self/xk-device-pte 2>/dev/null
echo "DEVICE_PTE_END"
echo "HIGH_FRAME_BEGIN"
echo "72000000 0" > /proc/self/xk-alloc-high 2>/dev/null
echo "HIGH_FRAME_WRITE_RC=$?"
cat /proc/self/xk-alloc-high 2>/dev/null
echo "HIGH_FRAME_END"
'''
d = d.replace('echo "MAPCOUNT_BEGIN"', EXTRA + 'echo "MAPCOUNT_BEGIN"')
p_driver = lf("guest/rollall-test10.sh", d)

# ---- runner ---------------------------------------------------------------
r = (REPO / "build/20261111/run_slice8_vm.py").read_text(encoding="utf-8")
for a, b in (("xk-mapcount-slice-8.bin", "xk-mapcount-slice-9.bin"),
             ("xkroll8_test", "xkroll9_test"),
             ("rollall-test9.sh", "rollall-test10.sh"),
             ("ALL9_END", "ALL10_END"),
             ("RB8_", "RB9_"), ("SP8_", "SP9_"), ("SH8_", "SH9_"),
             ("RE8_", "RE9_"), ("RS8_", "RS9_"),
             ('"guest-c1"', '"guest-d1"'),
             ('"candidate": "xk-mapcount-slice-7"', '"candidate": "xk-mapcount-slice-9"'),
             ('"vm": "guest-c1"', '"vm": OUT.name')):
    r = r.replace(a, b)

r = r.replace('        "cat /proc/self/xk-diag",\n',
              '        "cat /proc/self/xk-diag",\n'
              '        "cat /proc/self/xk-ram-regions",\n', 1)

# Extend the structured parser with slice-9 evidence.
r = r.replace(
    '    "diag_high_frame": re.findall(r"high_frame pfn=(\\d+) physical_4gib_above=(\\w+) table_frames=(\\d+)", text),',
    '    "diag_high_frame": re.findall(r"high_frame pfn=(\\d+) physical_4gib_above=(\\w+) table_frames=(\\d+)", text),\n'
    '    "device_pte_real": re.findall(r"device_pte_real va=0x([0-9a-f]+) paddr=0x([0-9a-f]+) pfn=(\\d+) map_ok=(\\w+) pte_present=(\\d+) pte_flags=(\\S+) before=(\\d+) after_map=(\\d+) after_unmap=(\\d+) unmap_ok=(\\w+)", text),\n'
    '    "normal_pte_real": re.findall(r"normal_pte_real same_va=0x([0-9a-f]+) map_ok=(\\w+) pte_present=(\\d+) pte_flags=(\\S+) before=(\\d+) after_map=(\\d+) after_unmap=(\\d+) unmap_ok=(\\w+)", text),\n'
    '    "high_frame_real": re.findall(r"high_frame_real va=0x([0-9a-f]+) paddr=0x([0-9a-f]+) pfn=(\\d+) physical_4gib_above=(\\w+) map_ok=(\\w+) pte_present=(\\d+) pte_flags=(\\S+) before=(\\d+) after_map=(\\d+) after_unmap=(\\d+) unmap_ok=(\\w+) source_region=(\\S+) region_end=0x([0-9a-f]+) diagnostic_allocation=(\\w+)", text),\n'
    '    "ram_regions": re.findall(r"ram_region name=(\\S+) paddr=0x([0-9a-f]+) size=0x([0-9a-f]+) end=0x([0-9a-f]+) max_pfn=(\\d+) flags=0x([0-9a-f]+) free=(\\w+)", text),\n'
    '    "pfn_classes": re.findall(r"pfn_class (\\S+) pfn=(\\d+) (?:count=(\\d+) in_table=(\\w+)|error=(\\w+) in_table=(\\w+))", text),\n'
    '    "peer": re.findall(r"PEER (pid|base|pages|map|fork|FORK_STATUS|DONE)[^\\n]*", text),\n'
    '    "target_aspace": re.findall(r"rollback_events_total=\\d+ target_aspace=(0x[0-9a-f]+)", text),')

p_runner = lf("build/20261111/run_slice9_vm.py", r)

print("slice9 assets written")
for p in (p_probe, p_driver, p_runner):
    b = p.read_bytes()
    print(p.relative_to(REPO).as_posix(), "CR", b.count(b"\r"), "bytes", len(b))
