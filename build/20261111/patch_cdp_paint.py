"""Report first-paint timings from the page instead of polling the framebuffer.

Continuous screendumps perturb this guest badly enough to break navigation, so
the timestamp now comes from the page's own paint entries (sub-millisecond) and
one final screendump still proves that pixels reached the framebuffer.
"""
import pathlib

p = pathlib.Path(__file__).parent / "renderer" / "xkcdp15.c"
s = p.read_text(encoding="utf-8")

old_expr = '''        const char *expr = "{\\"expression\\":\\"JSON.stringify({t:performance.timeOrigin,"
                           "l:performance.getEntriesByType('navigation')[0]?"
                           "performance.getEntriesByType('navigation')[0].loadEventEnd:0,"
                           "n:document.readyState})\\",\\"returnByValue\\":true}";'''
assert s.count(old_expr) == 1, "expression not found"

new_expr = '''        const char *expr = "{\\"expression\\":\\"JSON.stringify({t:performance.timeOrigin,"
                           "l:(performance.getEntriesByType('navigation')[0]||{}).loadEventEnd||0,"
                           "n:document.readyState,"
                           "p:((performance.getEntriesByType('paint').filter(function(e){"
                           "return e.name==='first-contentful-paint'})[0]||{}).startTime)||0,"
                           "f:((performance.getEntriesByType('paint').filter(function(e){"
                           "return e.name==='first-paint'})[0]||{}).startTime)||0})\\","
                           "\\"returnByValue\\":true}";'''
s = s.replace(old_expr, new_expr, 1)

# parse fcp/fp alongside the existing fields
old_field = '''            if (jnum(value, "t", &t_origin) && jnum(value, "l", &load_end_ms) &&
                jstr(value, "n", ready, sizeof ready) && t_origin > 0 &&
                load_end_ms > 0 && strcmp(ready, "complete") == 0) {'''
assert s.count(old_field) == 1
new_field = '''            if (jnum(value, "t", &t_origin) && jnum(value, "l", &load_end_ms) &&
                jstr(value, "n", ready, sizeof ready) && t_origin > 0 &&
                load_end_ms > 0 && strcmp(ready, "complete") == 0) {
                jnum(value, "p", &fcp_ms);
                jnum(value, "f", &fp_ms);'''
s = s.replace(old_field, new_field, 1)

# declare the two doubles next to the other locals
old_decl = "    struct timespec ts, ts_rt;"
assert s.count(old_decl) == 1
s = s.replace(old_decl, "    struct timespec ts, ts_rt;\n    double fcp_ms = 0.0, fp_ms = 0.0;", 1)

# surface them in the machine-readable facts
old_facts = '''               "ready_state=%s role=renderer arm=%s realtime_ms=%.3f page_url=%s\\n",
               nonce, browser_uuid, target_id, pid, stat22, frame, loader,
               t_origin, load_end_ms, ready, arm,
               (double)ts_rt.tv_sec * 1000.0 + (double)ts_rt.tv_nsec / 1.0e6, page_url);'''
assert s.count(old_facts) == 1
new_facts = '''               "ready_state=%s role=renderer arm=%s realtime_ms=%.3f page_url=%s "
               "fcp_ms=%.3f first_paint_ms=%.3f\\n",
               nonce, browser_uuid, target_id, pid, stat22, frame, loader,
               t_origin, load_end_ms, ready, arm,
               (double)ts_rt.tv_sec * 1000.0 + (double)ts_rt.tv_nsec / 1.0e6, page_url,
               fcp_ms, fp_ms);'''
s = s.replace(old_facts, new_facts, 1)

p.write_bytes(s.encode("utf-8"))
print("patched", len(s))
