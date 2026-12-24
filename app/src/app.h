// Shared app state. One UI thread; backend replies arrive through ipc_poll() callbacks.
#pragma once
#include <stdbool.h>
#include "cJSON.h"
#include "ipc.h"
#include "ui.h"

enum { SCR_CONNECT, SCR_FIX, SCR_FIRST, SCR_MAIN };
enum { POP_NONE, POP_EXPORT, POP_SETTINGS, POP_CONSENT };

#define KEYLEN 128  // entity keys: enemy prefab names and encounter keys run past 40 characters
typedef struct {
    const char *key;      // points into the query JSON
    cJSON *o;             // {kind, key, names, rank, facets}
    const char *thumb[2]; // card art files (UT1, UT3), once the backend made them
    int thumb_state[2];   // 0 not asked, 1 asked, 2 have / none, 3 deferred (memory short) until thumb_retry
    double thumb_retry[2];
} Card;

typedef struct { char kind[24], key[KEYLEN], who[64]; } Sel;  // selection survives filtering; who = primary facet label

typedef struct {
    int screen, popup;
    bool diag;
    cJSON *config, *opts, *env, *status, *kinds, *query, *detail, *anim, *deps, *cache, *presets, *consent, *result;
    int kind;              // index into kinds
    char filter[64][96]; int nfilter;   // selected values of the kind's first facet
    int group;             // facet index used for grouping
    char search[96]; bool search_edit;
    Card *cards; int ncards;
    Sel *sel; int nsel, capsel;
    char inspect[KEYLEN];
    char job[16], job_kind[16];          // the running job (rescan / export / fetch) and what it is
    char stage[24]; double done, total; char stage_note[320];  // stage_note: e.g. why a job waits for memory
    char note[256];                      // one-line status in the bar (results, errors)
    char errs[20][256]; int nerrs;
    bool query_dirty;
    const char *demo;
    int art;                             // card art shown: 0 UT1, 1 UT3 (config "card_art")
    char art_key[64][KEYLEN]; char art_val[64]; int nart;  // per-identity overrides from the inspector
} App;
extern App A;

// app.c
void call(const char *method, cJSON *params, ipc_cb cb, void *ud);
void err_push(const char *where, cJSON *e);
const char *jstr(cJSON *o, const char *k);
double jnum(cJSON *o, const char *k, double d);
const char *jlabel(cJSON *labels);   // labels[lang] or en
cJSON *kind_obj(void);
const char *facet_label(const char *facet, const char *value);
void refresh_query(void);
void refresh_deps(void);
void start_rescan(void);
void inspect_key(const char *key);
void bench_init(void); void bench_rec(const char *name, double ms); double bench_elapsed(void); void bench_frame(void); bool bench_on(void); void main_scroll_by(float dy); float main_scroll_get(void); void main_scroll_set(float y); void switch_kind(int k); bool query_pending(void);
extern int bench_query_seq, bench_detail_seq, bench_anim_seq, bench_click_tab; extern double bench_tex_ms;
void open_entity(const char *kind, const char *key);
bool is_selected(const char *key);
void set_selected(Card *c, bool on);
void config_set(const char *k, cJSON *v);
void start_export(void);
void start_anim_export(const char *kind, const char *key, cJSON *anim);
void want_thumb(Card *c);
void want_thumb_ex(Card *c, bool prefetch);
int card_art(const char *key);          // 0 UT1 / 1 UT3 for this identity
// lines.c: playable lines with subtitles
void lines_init(void);
void lines_close(void);
void lines_fetch(void);
void lines_update(void);
void lines_view(float x, float y, float w, float h);
void set_card_art(const char *key, int v);  // key NULL: everyone (clears overrides)
void env_detect(void);
bool content_on(const char *name);
void content_set(const char *name, bool on);

// screens
void screen_main(void);
void screen_first(void);
void popup_export(void);
void popup_settings(void);
void popup_consent(void);
void overlay_diag(void);

// dialogs (dialog_win.c / dialog_posix.c): blocking native pickers; false = cancelled / unavailable
bool dialog_folder(const char *title, char *out, int cap);
bool dialog_file(const char *title, char *out, int cap);
void open_folder(const char *utf8path);
