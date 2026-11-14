"""Wait for the page target to report the official URL before touching the renderer."""
import pathlib

src = pathlib.Path(__file__).parent / "renderer" / "xkcdp17.c"
s = src.read_text(encoding="utf-8")

anchor = '''    if (http_get("/json/list", list, sizeof list) < 0) {
        printf("CDP_BLOCK reason=list_unreachable\\n"); return 3;
    }'''
assert s.count(anchor) == 1

wait_block = '''    {
        /* Cheap readiness gate: /json/list is served by the browser process and
           costs the renderer nothing.  It also records the URL progression, so a
           stalled navigation is visible instead of guessed. */
        int w;
        char prev_url[256] = "";
        for (w = 0; w < 90; w++) {
            char probe[8192], u[256] = "";
            if (http_get("/json/list", probe, sizeof probe) >= 0) {
                char *t = strstr(probe, "\\"type\\":\\"page\\"");
                if (t && jstr(t, "url", u, sizeof u)) {
                    if (strcmp(u, prev_url) != 0) {
                        note("list_url=%s at=%ds", u, w * 2);
                        snprintf(prev_url, sizeof prev_url, "%s", u);
                    }
                    if (strstr(u, "official/index.html")) break;
                }
            }
            {
                struct timespec nap;
                nap.tv_sec = 2;
                nap.tv_nsec = 0;
                nanosleep(&nap, NULL);
            }
        }
        note("list_wait_s=%d", w * 2);
    }
'''
s = s.replace(anchor, wait_block + anchor, 1)

# the page is already committed, so a short confirmation loop is enough
s = s.replace("for (attempt = 0; attempt < 120; attempt++) {",
              "for (attempt = 0; attempt < 20; attempt++) {", 1)

out = pathlib.Path(__file__).parent / "renderer" / "xkcdp18.c"
out.write_bytes(s.encode("utf-8"))
print("written", len(s))
