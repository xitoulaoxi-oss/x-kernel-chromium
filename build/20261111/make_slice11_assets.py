#!/usr/bin/env python3
"""Derive slice-11 probe, driver and VM runner from the slice-10 originals."""
import pathlib

REPO = pathlib.Path(r"D:\x-kernel-dsh-bridge\submission\for github")


def lf(path, text):
    p = REPO / path
    p.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))
    return p


# ---- probe ---------------------------------------------------------------
s = (REPO / "build/20261111/xkroll10_test.c").read_text(encoding="utf-8")
for a, b in (("RB10_", "RB11_"), ("SP10_", "SP11_"), ("SH10_", "SH11_"),
             ("RE10_", "RE11_"), ("RS10_", "RS11_"), ("xk-go-rb10", "xk-go-rb11")):
    s = s.replace(a, b)

HELPERS = r'''
/* U: PFN/VA scoped trace. trace_va() starts a new session (clears the ring),
   trace_pfns() adds concrete PFNs without clearing, so the whole install ->
   teardown path of a few frames stays in one log. */
static void trace_pfns(const unsigned long *pfns, int n) {
    char buf[256];
    int off = 0, i;
    FILE *f = fopen("/proc/self/xk-trace-pfn", "w");
    if (!f) { printf("TRACE_PFN_OPEN_FAIL\n"); return; }
    for (i = 0; i < n && i < 4; i++)
        off += snprintf(buf + off, sizeof(buf) - (size_t)off, "%lx ", pfns[i]);
    fputs(buf, f);
    fclose(f);
}
static void trace_va(unsigned long start, unsigned long end) {
    FILE *f = fopen("/proc/self/xk-trace-va", "w");
    if (!f) { printf("TRACE_VA_OPEN_FAIL\n"); return; }
    fprintf(f, "%lx %lx\n", start, end);
    fclose(f);
}
static void dump_trace(const char *tag) {
    char buf[512];
    FILE *f = fopen("/proc/self/xk-trace-pfn", "r");
    printf("TRACE_BEGIN %s\n", tag);
    if (f) {
        while (fgets(buf, sizeof(buf), f)) printf("TR %s %s", tag, buf);
        fclose(f);
    }
    printf("TRACE_END %s\n", tag);
}

'''
marker = "static int mode_sparse(void) {"
if marker not in s:
    raise SystemExit("sparse marker missing")
s = s.replace(marker, HELPERS + marker, 1)

# sparse: arm the VA window BEFORE touching pages; arm PFNs after reading them.
s = s.replace('    if (p == MAP_FAILED) { perror("mmap"); return 1; }\n'
              '    print_histogram("sparse_before");',
              '    if (p == MAP_FAILED) { perror("mmap"); return 1; }\n'
              '    trace_va((unsigned long)p, (unsigned long)p + len);\n'
              '    trace_pfns(NULL, 0);\n'
              '    print_histogram("sparse_before");', 1)
s = s.replace('    chk(munmap(p + 2 * 4096, 4 * 4096) == 0, "munmap1");',
              '    trace_pfns(hole, 2);\n'
              '    chk(munmap(p + 2 * 4096, 4 * 4096) == 0, "munmap1");\n'
              '    dump_trace("sparse_munmap1");', 1)
s = s.replace('    chk(munmap(p + 2 * 4096, 4 * 4096) == 0, "munmap2");',
              '    chk(munmap(p + 2 * 4096, 4 * 4096) == 0, "munmap2");\n'
              '    dump_trace("sparse_munmap2");', 1)

# reuse: same idea, track the last 4 frames as well as the VA window.
s = s.replace('    if (p == MAP_FAILED) { perror("mmap"); return 1; }\n'
              '    for (i = 0; i < 8; i++) p[i * 4096] = (char)i;',
              '    if (p == MAP_FAILED) { perror("mmap"); return 1; }\n'
              '    trace_va((unsigned long)p, (unsigned long)p + len);\n'
              '    trace_pfns(NULL, 0);\n'
              '    for (i = 0; i < 8; i++) p[i * 4096] = (char)i;', 1)
s = s.replace('    munmap(p, len);\n'
              '    for (i = 0; i < 8; i++) {\n'
              '        unsigned long expected = before[i] > 0 ? before[i] - 1 : 0;',
              '    trace_pfns(&old[4], 4);\n'
              '    munmap(p, len);\n'
              '    dump_trace("reuse_munmap");\n'
              '    for (i = 0; i < 8; i++) {\n'
              '        unsigned long expected = before[i] > 0 ? before[i] - 1 : 0;', 1)
p_probe = lf("build/20261111/xkroll11_test.c", s)

# ---- driver (LF only) -----------------------------------------------------
d = (REPO / "guest/rollall-test11.sh").read_text(encoding="utf-8")
d = d.replace("xkroll10_test", "xkroll11_test").replace("RB10_", "RB11_")
d = d.replace("ALL11_BEGIN", "ALL12_BEGIN").replace("ALL11_END", "ALL12_END")
d = d.replace("xk-go-rb10", "xk-go-rb11").replace("xk-rb10.log", "xk-rb11.log")
d = d.replace('echo "ALL12_END"',
              'echo "TRACE_GLOBAL_BEGIN"\n'
              'cat /proc/self/xk-trace-pfn 2>/dev/null\n'
              'echo "TRACE_GLOBAL_END"\n'
              'echo "ALL12_END"', 1)
p_driver = lf("guest/rollall-test12.sh", d)

# ---- runner ---------------------------------------------------------------
r = (REPO / "build/20261111/run_slice10_vm.py").read_text(encoding="utf-8")
for a, b in (("xk-mapcount-slice-10.bin", "xk-mapcount-slice-11.bin"),
             ("xkroll10_test", "xkroll11_test"),
             ("rollall-test11.sh", "rollall-test12.sh"),
             ("ALL11_END", "ALL12_END"),
             ('"guest-e1"', '"guest-f1"'),
             ('"candidate": "xk-mapcount-slice-10"', '"candidate": "xk-mapcount-slice-11"')):
    r = r.replace(a, b)
r = r.replace('        "cat /proc/self/xk-unmap-skips | head -1",\n',
              '        "cat /proc/self/xk-unmap-skips | head -1",\n'
              '        "cat /proc/self/xk-trace-pfn | head -1",\n', 1)
r = r.replace(
    '    "histograms": re.findall(r"HIST (\\S+) ([^\\n]*)", text),',
    '    "histograms": re.findall(r"HIST (\\S+) ([^\\n]*)", text),\n'
    '    "trace_events": re.findall(r"TR (\\S+) (trace seq=\\d+ path=\\d+ va=0x[0-9a-f]+ pfn=\\d+ before=\\d+ after=\\d+ flags=0x[0-9a-f]+ aux=\\d+)", text),\n'
    '    "trace_headers": re.findall(r"TR \\S+ (trace_head=\\d+ trace_pfns=[^ ]+ trace_va=0x[0-9a-f]+-0x[0-9a-f]+)", text),')
p_runner = lf("build/20261111/run_slice11_vm.py", r)

print("slice11 assets written")
for p in (p_probe, p_driver, p_runner):
    b = p.read_bytes()
    print(p.relative_to(REPO).as_posix(), "CR", b.count(b"\r"), "bytes", len(b))
