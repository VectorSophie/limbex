// App shell: backend handshake, first launch, jobs, selection, thumbnails. Screens draw from A.
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "app.h"
#include "proc.h"
#include "rlgl.h"

App A;
static char fallback_dir[1024];
static int thumbs_in_flight;
static bool demo_applied; static double demo_t;

// ── small JSON helpers
const char *jstr(cJSON *o, const char *k) { cJSON *v = cJSON_GetObjectItem(o, k); return cJSON_IsString(v) ? v->valuestring : ""; }
double jnum(cJSON *o, const char *k, double d) { cJSON *v = cJSON_GetObjectItem(o, k); return cJSON_IsNumber(v) ? v->valuedouble : d; }
const char *jlabel(cJSON *l) {
    const char *s = jstr(l, lang_key());
    if (!*s) s = jstr(l, "en");  // labels without JP (sinners, contents) read in English, not Korean
    if (!*s) s = jstr(l, "kr");
    ui_need(s);
    return s;
}
static void replace(cJSON **slot, cJSON *v) { cJSON_Delete(*slot); *slot = v ? cJSON_Duplicate(v, 1) : NULL; }

void err_push(const char *where, cJSON *e) {
    char *m = A.errs[A.nerrs++ % 20];
    snprintf(m, 256, "%s: %s (%s)", where, jstr(e, "message"), jstr(e, "code"));
    TraceLog(LOG_WARNING, "limbex: %s", m);
}

void call(const char *method, cJSON *params, ipc_cb cb, void *ud) {
    if (ipc_call(method, params, cb, ud) < 0 && cb) {
        cJSON *e = cJSON_CreateObject();
        cJSON_AddStringToObject(e, "code", "backend_down");
        cJSON_AddStringToObject(e, "message", "The limbex backend isn't running.");
        cb(NULL, e, ud);
        cJSON_Delete(e);
    }
}

cJSON *kind_obj(void) { return cJSON_GetArrayItem(A.kinds, A.kind); }

const char *facet_label(const char *facet, const char *value) {
    cJSON *f; cJSON_ArrayForEach(f, cJSON_GetObjectItem(kind_obj(), "facets")) {
        if (strcmp(jstr(f, "facet"), facet)) continue;
        cJSON *v; cJSON_ArrayForEach(v, cJSON_GetObjectItem(f, "values"))
            if (!strcmp(jstr(v, "value"), value)) return jlabel(cJSON_GetObjectItem(v, "labels"));
    }
    return value;
}

// ── config / deps
static void on_config(cJSON *res, cJSON *err, void *ud) {
    (void)ud;
    if (err) { err_push("config", err); return; }
    replace(&A.config, res);
    const char *l = jstr(res, "lang");
    lang = !strcmp(l, "kr") ? 1 : !strcmp(l, "jp") ? 2 : 0;
    A.art = (int)jnum(res, "card_art", 0) == 1;
    if (!A.opts) {
        cJSON *o = cJSON_GetObjectItem(res, "export");
        A.opts = o ? cJSON_Duplicate(o, 1) : cJSON_CreateObject();
    }
}
void config_set(const char *k, cJSON *v) {
    cJSON *p = cJSON_CreateObject(), *vals = cJSON_AddObjectToObject(p, "values");
    cJSON_AddItemToObject(vals, k, v);
    call("config.set", p, on_config, NULL);
}
static void on_deps(cJSON *res, cJSON *err, void *ud) { (void)ud; if (err) err_push("deps", err); else replace(&A.deps, res); }
void refresh_deps(void) { call("deps.status", NULL, on_deps, NULL); }
static void on_cache(cJSON *res, cJSON *err, void *ud) { (void)ud; if (!err) replace(&A.cache, res); }

// ── catalog
static void on_query(cJSON *res, cJSON *err, void *ud) {
    (void)ud;
    if (err) { err_push("query", err); return; }
    Card *old = A.cards; int nold = A.ncards;
    cJSON *q = cJSON_Duplicate(res, 1);
    int n = cJSON_GetArraySize(q);
    A.cards = calloc(n + 1, sizeof *A.cards); A.ncards = 0;
    cJSON *o; cJSON_ArrayForEach(o, q) {
        Card *c = &A.cards[A.ncards++];
        c->o = o; c->key = jstr(o, "key");
        jlabel(cJSON_GetObjectItem(o, "names"));
        for (int i = 0; i < nold; i++)  // keep thumbnails we already have
            if (!strcmp(old[i].key, c->key)) {
                for (int v = 0; v < 2; v++) { c->thumb[v] = old[i].thumb[v]; c->thumb_state[v] = old[i].thumb_state[v]; old[i].thumb[v] = NULL; }
                break;
            }
    }
    for (int i = 0; i < nold; i++) for (int v = 0; v < 2; v++) free((void *)old[i].thumb[v]);
    free(old);
    cJSON_Delete(A.query); A.query = q;
}
void refresh_query(void) {
    cJSON *k = kind_obj();
    if (!k) return;
    cJSON *p = cJSON_CreateObject();
    cJSON_AddStringToObject(p, "kind", jstr(k, "kind"));
    cJSON *f = cJSON_AddObjectToObject(p, "filters");
    if (A.nfilter) {
        cJSON *arr = cJSON_AddArrayToObject(f, jstr(cJSON_GetArrayItem(cJSON_GetObjectItem(k, "facets"), 0), "facet"));
        for (int i = 0; i < A.nfilter; i++) cJSON_AddItemToArray(arr, cJSON_CreateString(A.filter[i]));
    }
    if (*A.search) cJSON_AddStringToObject(p, "search", A.search);
    call("catalog.query", p, on_query, NULL);
}
static void on_kinds(cJSON *res, cJSON *err, void *ud) {
    (void)ud;
    if (err) { err_push("kinds", err); return; }
    replace(&A.kinds, res);
    if (A.kind >= cJSON_GetArraySize(A.kinds)) A.kind = 0;
    refresh_query();
}
static void on_skin(cJSON *res, cJSON *err, void *ud) {
    (void)ud;
    if (!err) ui_load_skin(jstr(res, "dir"), fallback_dir);
}
static void load_catalog(void) {
    call("skin.status", NULL, on_skin, NULL);
    call("catalog.kinds", NULL, on_kinds, NULL);
    call("cache.info", NULL, on_cache, NULL);
}

// ── thumbnails: asked for when a card is (nearly) on screen
typedef struct { char key[32]; int v; } ThumbReq;
static void on_thumb(cJSON *res, cJSON *err, void *ud) {
    ThumbReq *r = ud; thumbs_in_flight--;
    for (int i = 0; i < A.ncards; i++)
        if (!strcmp(A.cards[i].key, r->key)) {
            A.cards[i].thumb_state[r->v] = 2;
            if (!err && cJSON_IsString(cJSON_GetObjectItem(res, "file"))) A.cards[i].thumb[r->v] = strdup(jstr(res, "file"));
        }
    if (err && strcmp(jstr(err, "code"), "backend_exited")) err_push("thumbnail", err);
    free(r);
}
int card_art(const char *key) {
    for (int i = 0; i < A.nart; i++) if (!strcmp(A.art_key[i], key)) return A.art_val[i];
    return A.art;
}
void set_card_art(const char *key, int v) {
    if (!key) { A.art = v; A.nart = 0; config_set("card_art", cJSON_CreateNumber(v)); return; }
    int i = 0;
    while (i < A.nart && strcmp(A.art_key[i], key)) i++;
    if (i == A.nart) { if (A.nart == 64) return; snprintf(A.art_key[A.nart++], 32, "%s", key); }
    A.art_val[i] = (char)v;
}
void want_thumb(Card *c) {
    int v = card_art(c->key);
    if (c->thumb_state[v] || thumbs_in_flight >= 6) return;
    c->thumb_state[v] = 1; thumbs_in_flight++;
    cJSON *p = cJSON_CreateObject();
    cJSON_AddStringToObject(p, "kind", jstr(c->o, "kind"));
    cJSON_AddStringToObject(p, "key", c->key);
    if (v) cJSON_AddStringToObject(p, "variant", "ut3");
    ThumbReq *r = malloc(sizeof *r); snprintf(r->key, sizeof r->key, "%s", c->key); r->v = v;
    call("preview.thumb", p, on_thumb, r);
}

// ── inspector
static void on_detail(cJSON *res, cJSON *err, void *ud) {
    char *key = ud;
    if (!err && !strcmp(key, A.inspect)) { replace(&A.detail, res); jlabel(cJSON_GetObjectItem(res, "names")); }
    free(key);
}
static void on_anim(cJSON *res, cJSON *err, void *ud) {
    char *key = ud;
    if (!strcmp(key, A.inspect)) {
        if (err) { err_push("animation", err); replace(&A.anim, NULL); }
        else replace(&A.anim, res);
    }
    free(key);
}
void open_entity(const char *kind, const char *key) {  // jump to another tab's entry (an encounter's unit -> Enemies)
    for (int k = 0; k < cJSON_GetArraySize(A.kinds); k++)
        if (!strcmp(jstr(cJSON_GetArrayItem(A.kinds, k), "kind"), kind)) {
            if (A.kind != k) { A.kind = k; A.group = 0; A.nfilter = 0; refresh_query(); }
            inspect_key(key);
            return;
        }
}
void inspect_key(const char *key) {
    if (!strcmp(key, A.inspect)) return;
    snprintf(A.inspect, sizeof A.inspect, "%s", key);
    replace(&A.detail, NULL); replace(&A.anim, NULL); lines_fetch();
    const char *kind = jstr(kind_obj(), "kind");
    cJSON *p = cJSON_CreateObject(); cJSON_AddStringToObject(p, "kind", kind); cJSON_AddStringToObject(p, "key", key);
    call("entity.detail", cJSON_Duplicate(p, 1), on_detail, strdup(key));
    call("preview.anim", p, on_anim, strdup(key));
}

// ── selection
bool is_selected(const char *key) {
    for (int i = 0; i < A.nsel; i++) if (!strcmp(A.sel[i].key, key)) return true;
    return false;
}
void set_selected(Card *c, bool on) {
    for (int i = 0; i < A.nsel; i++)
        if (!strcmp(A.sel[i].key, c->key)) { if (!on) A.sel[i] = A.sel[--A.nsel]; return; }
    if (!on) return;
    if (A.nsel == A.capsel) A.sel = realloc(A.sel, (A.capsel = A.capsel ? A.capsel * 2 : 64) * sizeof *A.sel);
    Sel *s = &A.sel[A.nsel++];
    snprintf(s->kind, sizeof s->kind, "%s", jstr(c->o, "kind"));
    snprintf(s->key, sizeof s->key, "%s", c->key);
    const char *f0 = jstr(cJSON_GetArrayItem(cJSON_GetObjectItem(kind_obj(), "facets"), 0), "facet");
    cJSON *v = cJSON_GetArrayItem(cJSON_GetObjectItem(cJSON_GetObjectItem(c->o, "facets"), f0), 0);
    snprintf(s->who, sizeof s->who, "%s", cJSON_IsString(v) ? v->valuestring : "");
}

// ── jobs
static void on_job_started(cJSON *res, cJSON *err, void *ud) {
    const char *kind = ud;
    if (err) {
        err_push(kind, err);
        snprintf(A.note, sizeof A.note, "%s", jstr(err, "message"));
        if (!strcmp(jstr(err, "code"), "consent_required")) { replace(&A.consent, err); A.popup = POP_CONSENT; }
        return;
    }
    snprintf(A.job, sizeof A.job, "%s", jstr(res, "job"));
    snprintf(A.job_kind, sizeof A.job_kind, "%s", kind);
    A.stage[0] = 0; A.done = A.total = 0; A.note[0] = 0;
}
void start_rescan(void) { call("env.rescan", NULL, on_job_started, "rescan"); }

void start_export(void) {
    if (!A.nsel || *A.job) return;
    const char *fmt = jstr(A.opts, "formats");
    if (*fmt && strcmp(fmt, "original") && !cJSON_IsObject(cJSON_GetObjectItem(A.deps, "converter"))) {
        cJSON *p = cJSON_CreateObject(); cJSON_AddBoolToObject(p, "consent", 0);
        call("deps.fetch", p, on_job_started, "fetch");  // replies consent_required with the licence text -> popup
        return;
    }
    cJSON *p = cJSON_CreateObject(), *s = cJSON_AddArrayToObject(p, "selection");
    for (int i = 0; i < A.nsel; i++) {
        cJSON *it = cJSON_CreateObject();
        cJSON_AddStringToObject(it, "kind", A.sel[i].kind); cJSON_AddStringToObject(it, "key", A.sel[i].key);
        cJSON_AddItemToArray(s, it);
    }
    cJSON_AddItemToObject(p, "options", cJSON_Duplicate(A.opts, 1));
    const char *out = jstr(A.config, "output_dir");
    if (*out) cJSON_AddStringToObject(p, "out_dir", out);
    call("export.start", p, on_job_started, "export");
}

void start_anim_export(const char *kind, const char *key, cJSON *anim) {  // one entity, animations only, filtered
    if (*A.job) { cJSON_Delete(anim); return; }
    cJSON *p = cJSON_CreateObject(), *s = cJSON_AddArrayToObject(p, "selection"), *it = cJSON_CreateObject();
    cJSON_AddStringToObject(it, "kind", kind); cJSON_AddStringToObject(it, "key", key);
    cJSON_AddItemToObject(it, "anim", anim); cJSON_AddItemToArray(s, it);
    cJSON *o = cJSON_Duplicate(A.opts, 1);
    cJSON_DeleteItemFromObject(o, "contents");
    cJSON *cs = cJSON_AddObjectToObject(o, "contents"), *l = cJSON_AddArrayToObject(cs, kind);
    cJSON_AddItemToArray(l, cJSON_CreateString("animations"));
    cJSON_AddItemToObject(p, "options", o);
    const char *out = jstr(A.config, "output_dir");
    if (*out) cJSON_AddStringToObject(p, "out_dir", out);
    call("export.start", p, on_job_started, "export");
}

static void on_progress(cJSON *ev, void *ud) {
    (void)ud;
    if (strcmp(jstr(ev, "job"), A.job)) return;
    snprintf(A.stage, sizeof A.stage, "%s", jstr(ev, "stage"));
    snprintf(A.stage_note, sizeof A.stage_note, "%s", jstr(ev, "note"));
    A.done = jnum(ev, "done", 0); A.total = jnum(ev, "total", 0);
}
static void on_log(cJSON *ev, void *ud) {
    (void)ud;
    if (strcmp(jstr(ev, "level"), "info")) { cJSON *e = cJSON_CreateObject(); cJSON_AddStringToObject(e, "message", jstr(ev, "text")); err_push("job", e); cJSON_Delete(e); }
}
static void on_done(cJSON *ev, void *ud) {
    (void)ud;
    if (strcmp(jstr(ev, "job"), A.job)) return;
    char kind[16]; snprintf(kind, sizeof kind, "%s", A.job_kind);
    A.job[0] = 0;
    cJSON *err = cJSON_GetObjectItem(ev, "error"), *res = cJSON_GetObjectItem(ev, "result");
    bool ok = cJSON_IsTrue(cJSON_GetObjectItem(ev, "ok"));
    if (!ok) {
        err_push(kind, err);
        snprintf(A.note, sizeof A.note, "%s", !strcmp(jstr(err, "code"), "cancelled") ? T("Cancelled.", "취소했습니다.", "キャンセルしました。") : jstr(err, "message"));
        return;
    }
    if (!strcmp(kind, "rescan")) {
        A.screen = SCR_MAIN;
        load_catalog();
        int changed = (int)jnum(res, "changed", 0);
        if (changed) snprintf(A.note, sizeof A.note, T("Game data updated: %d files re-read.", "게임 데이터 갱신: 파일 %d개를 다시 읽었습니다.", "ゲームデータ更新: %d ファイルを再読込。"), changed);
    } else if (!strcmp(kind, "export")) {
        replace(&A.result, res);
        int failed = cJSON_GetArraySize(cJSON_GetObjectItem(res, "failed"));
        snprintf(A.note, sizeof A.note, T("%d files written%s%s", "파일 %d개 저장%s%s", "%d ファイルを書き出し%s%s"), (int)jnum(res, "written", 0),
                 failed ? T(", some items failed (F1)", ", 일부 실패 (F1)", "、一部失敗 (F1)") : "", "");
        cJSON *f; cJSON_ArrayForEach(f, cJSON_GetObjectItem(res, "failed")) {
            char where[64]; snprintf(where, sizeof where, "export %s", jstr(f, "key"));
            err_push(where, f);
        }
    } else if (!strcmp(kind, "fetch")) {
        refresh_deps();
        snprintf(A.note, sizeof A.note, "%s", T("Spine converter ready.", "스파인 변환기 준비 완료.", "Spine 変換ツールの準備完了。"));
    }
}

// ── handshake + first launch
static void on_status(cJSON *res, cJSON *err, void *ud) {
    (void)ud;
    if (err) { err_push("status", err); return; }
    replace(&A.status, res);
    if (cJSON_IsTrue(cJSON_GetObjectItem(res, "indexed"))) { A.screen = SCR_MAIN; load_catalog(); }
    else A.screen = SCR_FIRST;
    if (!*A.job) start_rescan();  // incremental: seconds when nothing changed, and it picks up game updates
}
static void on_env(cJSON *res, cJSON *err, void *ud) {
    (void)ud;
    if (err) { err_push("env", err); return; }
    replace(&A.env, res);
    if (!strcmp(jstr(res, "status"), "ok")) call("catalog.status", NULL, on_status, NULL);
    else A.screen = SCR_FIX;
}
void env_detect(void) { call("env.detect", NULL, on_env, NULL); }
static void on_hello(cJSON *ev, void *ud) {
    (void)ev; (void)ud;
    A.job[0] = 0; thumbs_in_flight = 0;  // a restarted backend forgot every job and request
    for (int i = 0; i < A.ncards; i++) for (int v = 0; v < 2; v++) if (A.cards[i].thumb_state[v] == 1) A.cards[i].thumb_state[v] = 0;
    call("config.get", NULL, on_config, NULL);
    refresh_deps();
    env_detect();
}

// ── demo states for screenshots (LIMBEX_DEMO=main|kr|export|settings|diag; first = a fresh LIMBEX_APPDIR)
// LIMBEX_DEMO_KEY: entity to inspect (default 10813); LIMBEX_DEMO_CLIP: animation clip index
static void apply_demo(void) {
    if (!A.demo || demo_applied || A.screen != SCR_MAIN || !A.ncards) return;
    demo_applied = true; demo_t = now_s();
    const char *dk = getenv("LIMBEX_DEMO_KIND");  // screenshots of another tab (e.g. ego)
    for (int i = 0; dk && i < cJSON_GetArraySize(A.kinds); i++)
        if (!strcmp(jstr(cJSON_GetArrayItem(A.kinds, i), "kind"), dk) && A.kind != i) { A.kind = i; A.group = 0; refresh_query(); demo_applied = false; return; }
    if (!strcmp(A.demo, "kr")) {
        lang = 1; A.group = 2; A.nfilter = 2;
        snprintf(A.filter[0], 32, "7"); snprintf(A.filter[1], 32, "8");
        refresh_query();
    }
    const char *pick[] = {"10813", "10808", "10715", "10716", "10106", "10117", "10814", "10703"};
    for (int k = 0; k < 8; k++)
        for (int i = 0; i < A.ncards; i++) if (!strcmp(A.cards[i].key, pick[k])) set_selected(&A.cards[i], true);
    inspect_key(getenv("LIMBEX_DEMO_KEY") ? getenv("LIMBEX_DEMO_KEY") : "10813");
    A.popup = !strcmp(A.demo, "export") ? POP_EXPORT : !strcmp(A.demo, "settings") ? POP_SETTINGS : POP_NONE;
    A.diag = !strcmp(A.demo, "diag");
}
static void maybe_shoot(void) {
    const char *shot = getenv("LIMBEX_SHOT");
    if (!shot) return;
    double at = getenv("LIMBEX_SHOT_AT") ? atof(getenv("LIMBEX_SHOT_AT")) : 0;
    static double t0; if (!t0) t0 = now_s();
    bool due = at > 0 ? now_s() - t0 > at : demo_applied && now_s() - demo_t > 6;
    if (!due) return;
    rlDrawRenderBatchActive();  // draws since the last flush are still batched
    Image im = LoadImageFromScreen();
    ExportImage(im, shot);
    UnloadImage(im);
    ipc_shutdown(2);
    exit(0);
}

int app_run(void) {
#if defined(__APPLE__)
    SetConfigFlags(FLAG_WINDOW_RESIZABLE | FLAG_WINDOW_HIGHDPI | FLAG_VSYNC_HINT | FLAG_MSAA_4X_HINT);
#else  // real pixels; ui_frame scales the UI to the monitor (raylib's HiDPI breaks moving between monitors)
    SetConfigFlags(FLAG_WINDOW_RESIZABLE | FLAG_VSYNC_HINT | FLAG_MSAA_4X_HINT);
#endif
    InitWindow(1440, 900, "limbex");
    lines_init();
    float s0 = getenv("LIMBEX_UI_SCALE") ? (float)atof(getenv("LIMBEX_UI_SCALE")) : GetWindowScaleDPI().x;  // same apparent size
    if (s0 > 1.01f) SetWindowSize((int)(1440 * s0), (int)(900 * s0));
    if (getenv("LIMBEX_MONITOR")) {  // testing on a multi-monitor desk: open on that monitor (0 = primary)
        int m = atoi(getenv("LIMBEX_MONITOR"));
        if (m >= 0 && m < GetMonitorCount()) SetWindowMonitor(m);
    }
    SetWindowMinSize((int)(1040 * fmaxf(s0, 1)), (int)(660 * fmaxf(s0, 1)));
    SetExitKey(KEY_NULL);
    SetTargetFPS(60);
    snprintf(fallback_dir, sizeof fallback_dir, "%sassets/fallback", GetApplicationDirectory());
    ui_load_skin("", fallback_dir);
    A.demo = getenv("LIMBEX_DEMO");
    ipc_on_event("hello", on_hello, NULL);
    ipc_on_event("job.progress", on_progress, NULL);
    ipc_on_event("job.log", on_log, NULL);
    ipc_on_event("job.done", on_done, NULL);
    if (ipc_init() != 0) A.screen = SCR_CONNECT;
    while (!WindowShouldClose()) {
        ipc_poll();
        lines_update();
        ui_frame();
        apply_demo();
        if (IsKeyPressed(KEY_F1)) A.diag = !A.diag;
        if (A.popup) ui_modal(1);
        BeginDrawing();
        ClearBackground(C_INK);
        BeginMode2D((Camera2D){.zoom = UI_S});  // layout units -> pixels
        DrawRectangleGradientV(0, 0, ui_w(), ui_h(), (Color){24, 20, 16, 255}, C_INK);
        ui_layer(0);
        if (A.screen == SCR_MAIN) screen_main(); else screen_first();
        ui_layer(1);
        if (A.popup == POP_EXPORT) popup_export();
        else if (A.popup == POP_SETTINGS) popup_settings();
        else if (A.popup == POP_CONSENT) popup_consent();
        ui_layer(2);
        if (A.diag) overlay_diag();
        EndMode2D();
        maybe_shoot();
        EndDrawing();
    }
    ipc_shutdown(3.0);
    lines_close();
    CloseWindow();
    return 0;
}
