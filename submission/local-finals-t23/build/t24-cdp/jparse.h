/* Minimal, bounded JSON field reader for DevTools HTTP responses.
 *
 * The previous client searched for the literal "\"type\":\"page\"", which
 * silently fails on Chrome's actual pretty-printed payload.  This module works
 * on a bounded object, tolerates whitespace around the colon, and never reads
 * past the object it was given.
 */
#ifndef XK_JPARSE_H
#define XK_JPARSE_H

int jp_str(const char *json, int len, const char *key, char *out, int cap);
int jp_num(const char *json, int len, const char *key, double *out);
/* Copy the first array element object whose "type" equals want. */
int jp_first_object_of_type(const char *json, int len, const char *want,
                            char *obj, int cap);
/* Find the object whose "id" equals want (used for matching a target). */
int jp_object_by_id(const char *json, int len, const char *want,
                    char *obj, int cap);

#endif
