"""Make the CDP client wait for the navigation to finish, and record the URL.

A single evaluate raced the navigation: when the page had not been committed
yet, loadEventEnd was still 0 and the marker was refused even though the
renderer was healthy.
"""
import pathlib

p = pathlib.Path(__file__).parent / "renderer" / "xkcdp14.c"
s = p.read_text(encoding="utf-8")

old_decl = "    char browser_ws[512], page_ws[512], target_id[256], frame[256], loader[256];"
assert s.count(old_decl) == 1
s = s.replace(old_decl, "    char browser_ws[512], page_ws[512], target_id[256], frame[256], loader[256];\n"
                         "    char page_url[512] = \"\";", 1)

old_eval = '''    if (ok) {
        const char *expr = "{\\"expression\\":\\"JSON.stringify({t:performance.timeOrigin,"
                           "l:performance.getEntriesByType('navigation')[0]?"
                           "performance.getEntriesByType('navigation')[0].loadEventEnd:0,"
                           "n:document.readyState})\\",\\"returnByValue\\":true}";
        if (call_method(pfd, 5, "Runtime.evaluate", expr, reply, sizeof reply, 20) != 1 ||
            !unescape_value(reply, value, sizeof value)) {
            printf("CDP_BLOCK reason=evaluate_failed\\n"); ok = 0;
        }
    }
    if (ok) {
        if (!jnum(value, "t", &t_origin) || !jnum(value, "l", &load_end_ms) ||
            !jstr(value, "n", ready, sizeof ready)) { ok = 0; note("evaluate fields missing: %s", value); }
    }'''
assert s.count(old_eval) == 1, "evaluate block not found"

new_eval = '''    if (ok) {
        const char *expr = "{\\"expression\\":\\"JSON.stringify({t:performance.timeOrigin,"
                           "l:performance.getEntriesByType('navigation')[0]?"
                           "performance.getEntriesByType('navigation')[0].loadEventEnd:0,"
                           "n:document.readyState})\\",\\"returnByValue\\":true}";
        int attempt = 0;
        ok = 0;
        for (attempt = 0; attempt < 120; attempt++) {
            if (call_method(pfd, 10 + attempt, "Runtime.evaluate", expr, reply,
                            sizeof reply, 20) != 1 ||
                !unescape_value(reply, value, sizeof value)) {
                printf("CDP_BLOCK reason=evaluate_failed\\n");
                break;
            }
            t_origin = 0;
            load_end_ms = 0;
            ready[0] = 0;
            if (jnum(value, "t", &t_origin) && jnum(value, "l", &load_end_ms) &&
                jstr(value, "n", ready, sizeof ready) && t_origin > 0 &&
                load_end_ms > 0 && strcmp(ready, "complete") == 0) {
                ok = 1;
                break;
            }
            {
                struct timespec nap;
                nap.tv_sec = 0;
                nap.tv_nsec = 500000000L;
                nanosleep(&nap, NULL);
            }
        }
        note("load_wait_evaluations=%d", attempt + 1);
    }
    if (ok) {
        if (call_method(pfd, 400, "Page.getFrameTree", NULL, reply, sizeof reply, 15) == 1)
            if (!jstr(reply, "url", page_url, sizeof page_url)) page_url[0] = 0;
        note("page_url=%s", page_url);
    }'''
s = s.replace(old_eval, new_eval, 1)

old_facts = ('''        printf("CDP_FACTS nonce=%s browser_uuid=%s target_id=%s pid=%d stat22=%s "
               "frame=%s loader=%s time_origin_ms=%.3f load_event_end_ms=%.3f "
               "ready_state=%s role=renderer arm=%s realtime_ms=%.3f\\n",
               nonce, browser_uuid, target_id, pid, stat22, frame, loader,
               t_origin, load_end_ms, ready, arm,
               (double)ts_rt.tv_sec * 1000.0 + (double)ts_rt.tv_nsec / 1.0e6);''')
assert s.count(old_facts) == 1
new_facts = ('''        printf("CDP_FACTS nonce=%s browser_uuid=%s target_id=%s pid=%d stat22=%s "
               "frame=%s loader=%s time_origin_ms=%.3f load_event_end_ms=%.3f "
               "ready_state=%s role=renderer arm=%s realtime_ms=%.3f page_url=%s\\n",
               nonce, browser_uuid, target_id, pid, stat22, frame, loader,
               t_origin, load_end_ms, ready, arm,
               (double)ts_rt.tv_sec * 1000.0 + (double)ts_rt.tv_nsec / 1.0e6, page_url);''')
s = s.replace(old_facts, new_facts, 1)

p.write_bytes(s.encode("utf-8"))
print("patched CDP client", len(s))
