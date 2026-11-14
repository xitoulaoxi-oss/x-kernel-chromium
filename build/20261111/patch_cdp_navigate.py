"""Optional explicit navigation when Chromium's own startup navigation stalls.

Chromium sometimes maps a window but never commits the file:// navigation: the
target stays on the initial empty document and loadEventEnd is 0 forever.  With
a URL on the command line the client now issues Page.navigate itself after ten
seconds of no progress, and records that it did so.
"""
import pathlib

p = pathlib.Path(__file__).parent / "renderer" / "xkcdp16.c"
s = p.read_text(encoding="utf-8")

# remember the optional URL
old_arm = 'snprintf(arm, sizeof arm, "%s", argc > 2 ? argv[2] : "before");'
assert s.count(old_arm) == 1
s = s.replace(old_arm, old_arm + '\nsnprintf(nav_url, sizeof nav_url, "%s", argc > 3 ? argv[3] : "");', 1)

old_decl = '    char page_url[512] = "";'
assert s.count(old_decl) == 1
s = s.replace(old_decl, '    char page_url[512] = "";\n    char nav_url[512] = "";', 1)

# inside the wait loop, force one navigation if nothing committed
old_loop = '''            t_origin = 0;
            load_end_ms = 0;
            ready[0] = 0;'''
assert s.count(old_loop) == 1
s = s.replace(old_loop, '''            if (attempt == 10 && nav_url[0] && !forced) {
                forced = 1;
                char nav[768];
                snprintf(nav, sizeof nav, "{\\"url\\":\\"%s\\"}", nav_url);
                if (call_method(pfd, 300, "Page.navigate", nav, reply, sizeof reply, 20) == 1)
                    note("forced_navigation=%s", nav_url);
            }
            t_origin = 0;
            load_end_ms = 0;
            ready[0] = 0;''', 1)

p.write_bytes(s.encode("utf-8"))
print("patched", len(s))
