// LIMBEX_BENCH=<out.json>: a scripted run of the real window (startup, every tab, scrolling, selections, search) that
// records interaction latency and frame times, then exits. Same script on every machine: compare before / after.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "app.h"
#include "proc.h"

int bench_query_seq, bench_detail_seq, bench_anim_seq;
int bench_click_tab = -1;  // the tab bar "clicks" this tab while it draws: the path a real click takes (rc1 crashed there)
double bench_tex_ms;  // time spent loading textures this frame (ui.c)

typedef struct { char name[40]; double *v; int n, cap; } Metric;
static Metric M[64]; static int nm;
static void rec(const char *name, double v) {
    Metric *m = NULL;
    for (int i = 0; i < nm; i++) if (!strcmp(M[i].name, name)) m = &M[i];
    if (!m) { if (nm == 64) return; m = &M[nm++]; snprintf(m->name, sizeof m->name, "%s", name); }
    if (m->n == m->cap) m->v = realloc(m->v, (m->cap = m->cap ? m->cap * 2 : 256) * sizeof *m->v);
    m->v[m->n++] = v;
}
static int cmp(const void *a, const void *b) { double x = *(const double *)a, y = *(const double *)b; return (x > y) - (x < y); }

static const char *out; static double t_start, t_phase, t_last;
void bench_rec(const char *name, double v) { if (out) rec(name, v); }
static int phase = -1, kind_i, step, seq0, anim0, det0; static bool got_det;
static const char *frame_tag = "frame_startup";
enum { WAIT, SWITCH, SETTLE, SCROLL, SELECT, RESELECT, REVISIT, SEARCH, DONE };

void bench_init(void) { out = getenv("LIMBEX_BENCH"); t_start = now_s(); }
bool bench_on(void) { return out != NULL; }
double bench_elapsed(void) { return now_s() - t_start; }

static void finish(void) {
    FILE *f = fopen(out, "w");
    if (!f) exit(1);
    fprintf(f, "{\n");
    for (int i = 0; i < nm; i++) {
        Metric *m = &M[i]; qsort(m->v, m->n, sizeof *m->v, cmp);
        fprintf(f, " \"%s\": {\"n\": %d, \"median\": %.1f, \"p95\": %.1f, \"max\": %.1f}%s\n", m->name, m->n, m->v[m->n / 2],
                m->v[(int)(m->n * .95)], m->v[m->n - 1], i + 1 < nm ? "," : "");
    }
    fprintf(f, "}\n"); fclose(f);
    ipc_shutdown(2); exit(0);
}

static void go(int p) { phase = p; t_phase = now_s(); step = 0; }

void bench_frame(void) {  // once per loop iteration, after drawing
    if (!out) return;
    double t = now_s();
    if (t_last) rec(frame_tag, (t - t_last) * 1000);
    if (bench_tex_ms > 0) rec("tex_load_per_frame", bench_tex_ms);
    bench_tex_ms = 0; t_last = t;
    if (phase < 0) { rec("launch_to_first_frame", (t - t_start) * 1000); go(WAIT); return; }
    double el = t - t_phase;
    int nk = cJSON_GetArraySize(A.kinds);
    switch (phase) {
    case WAIT:
        if (A.screen == SCR_MAIN && A.ncards > 0 && !*A.job) {
            rec("launch_to_usable", (t - t_start) * 1000); kind_i = 0; frame_tag = "frame_idle"; go(SETTLE);
            const char *ex = getenv("LIMBEX_BENCH_EXPORT");  // the rest of the run happens during a large export
            if (ex && *ex) {
                for (int i = 0; i < A.ncards; i++) set_selected(&A.cards[i], true);
                cJSON_DeleteItemFromObject(A.config, "output_dir"); cJSON_AddStringToObject(A.config, "output_dir", ex);
                start_export();
            }
        }
        else if (el > 600) finish();
        break;
    case SWITCH:
        if (bench_query_seq != seq0) { rec("tab_switch", el * 1000); frame_tag = "frame_idle"; go(SETTLE); }
        else if (el > 30) { rec("tab_switch_timeout", el * 1000); go(SETTLE); }
        break;
    case SETTLE:  // thumbnails fill in while idle
        if (el > 2.5) { frame_tag = "frame_scroll"; go(SCROLL); }
        break;
    case SCROLL:
        main_scroll_by(40);
        if (++step > 120) { frame_tag = "frame_select"; go(SELECT); }
        break;
    case SELECT: {  // cards 0, 7, 14 of the tab: detail + preview
        if (step == 0 || (got_det && bench_anim_seq != anim0) || el > 40) {
            if (step) { rec(el > 40 ? "select_timeout" : "select_preview", el * 1000); if (el > 40) TraceLog(LOG_WARNING, "bench: no preview for %s (detail %d)", A.inspect, got_det); }
            int idx = step * 7;
            if (step == 3 || idx >= A.ncards) { go(RESELECT); break; }
            det0 = bench_detail_seq; anim0 = bench_anim_seq; got_det = false; t_phase = t; step++;
            inspect_key(A.cards[idx].key);
        }
        if (!got_det && bench_detail_seq != det0) { got_det = true; rec("select_detail", (t - t_phase) * 1000); }
        break;
    }
    case RESELECT:  // back to the first card: the cached path
        if (step == 0) { anim0 = bench_anim_seq; step = 1; t_phase = t; inspect_key(A.cards[0].key); }
        else if (bench_anim_seq != anim0 || el > 40) {
            rec("select_preview_cached", el * 1000);
            if (++kind_i >= nk) { kind_i = 0; go(REVISIT); break; }
            seq0 = bench_query_seq; frame_tag = "frame_switch";
            go(SWITCH); bench_click_tab = kind_i;
        }
        break;
    case REVISIT:  // every tab again: its cards were kept
        if (step == 0) { seq0 = bench_query_seq; t_phase = t; step = 1; bench_click_tab = kind_i == A.kind ? (kind_i + 1) % nk : kind_i; }
        else if (bench_query_seq != seq0 || el > 30) {
            rec("tab_switch_revisit", el * 1000);
            if (++kind_i >= nk) go(SEARCH); else step = 0;
        }
        break;
    case SEARCH: {  // type a search term one letter at a time on the largest tab
        static const char *term = "the";
        if (step == 0) {  // to the largest tab first (applies next frame), then type
            int big = 0; for (int k = 0; k < nk; k++) if (jnum(cJSON_GetArrayItem(A.kinds, k), "count", 0) > jnum(cJSON_GetArrayItem(A.kinds, big), "count", 0)) big = k;
            bench_click_tab = big; step = -1;
        } else if (step == -1) {
            if (bench_click_tab >= 0) break;
            A.search[0] = 0; seq0 = bench_query_seq; step = 1; t_phase = t; refresh_query();
        } else if (bench_query_seq != seq0) {
            if (step > 1) rec("search_keystroke", el * 1000);
            if (step > (int)strlen(term)) { go(DONE); break; }
            snprintf(A.search, step + 1, "%s", term); step++;
            seq0 = bench_query_seq; t_phase = t; refresh_query();
        } else if (el > 30) go(DONE);
        break;
    }
    case DONE:
        finish();
    }
}
