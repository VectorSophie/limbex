// Main screen: the approved prototype on live data. Header (sinner toggles, grouping, search), grouped card grid,
// inspector with the battle animation, export bar.
#include <ctype.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "app.h"
#include "proc.h"

static int cursor, anchor = -1, clip_i, playing = 1;
static float anim_t, scroll_y;
static char last_inspect[32];

static cJSON *facets(void) { return cJSON_GetObjectItem(kind_obj(), "facets"); }
static const char *facet_name(int i) { return jstr(cJSON_GetArrayItem(facets(), i), "facet"); }
static const char *facet_title(const char *f) {
    if (!strcmp(f, "sinner")) return T("SINNER", "수감자", "囚人");
    if (!strcmp(f, "season")) return T("SEASON", "시즌", "シーズン");
    if (!strcmp(f, "association")) return T("ASSOCIATION", "소속", "所属");
    if (!strcmp(f, "trait")) return T("TRAIT", "특성", "特性");
    if (!strcmp(f, "risk")) return T("RISK LEVEL", "위험도", "危険度");
    return f;
}
static const char *card_name(Card *c) { return jlabel(cJSON_GetObjectItem(c->o, "names")); }
static const char *first_val(cJSON *o, const char *facet) {
    cJSON *v = cJSON_GetArrayItem(cJSON_GetObjectItem(cJSON_GetObjectItem(o, "facets"), facet), 0);
    return cJSON_IsString(v) ? v->valuestring : "";
}

// export contents of the current kind: options.contents[kind], else the kind's defaults
bool content_on(const char *name) {
    const char *k = jstr(kind_obj(), "kind");
    cJSON *list = cJSON_GetObjectItem(cJSON_GetObjectItem(A.opts, "contents"), k);
    if (cJSON_IsArray(list)) {
        cJSON *v; cJSON_ArrayForEach(v, list) if (cJSON_IsString(v) && !strcmp(v->valuestring, name)) return true;
        return false;
    }
    cJSON *c; cJSON_ArrayForEach(c, cJSON_GetObjectItem(kind_obj(), "contents"))
        if (!strcmp(jstr(c, "name"), name)) return cJSON_IsTrue(cJSON_GetObjectItem(c, "default"));
    return false;
}
void content_set(const char *name, bool on) {
    const char *k = jstr(kind_obj(), "kind");
    cJSON *list = cJSON_CreateArray(), *c;
    cJSON_ArrayForEach(c, cJSON_GetObjectItem(kind_obj(), "contents")) {
        const char *n = jstr(c, "name");
        if (!strcmp(n, name) ? on : content_on(n)) cJSON_AddItemToArray(list, cJSON_CreateString(n));
    }
    cJSON *cs = cJSON_GetObjectItem(A.opts, "contents");
    if (!cJSON_IsObject(cs)) { cJSON_DeleteItemFromObject(A.opts, "contents"); cs = cJSON_AddObjectToObject(A.opts, "contents"); }
    cJSON_DeleteItemFromObject(cs, k);
    cJSON_AddItemToObject(cs, k, list);
}

// one preview sprite: its pivot at (mid, base) plus the layer's offset (dx, dy: game pixels, y up) and scale
static void draw_sprite(cJSON *f, float mid, float base, float sc, float dx, float dy, float sx, float sy) {
    Texture2D *t = tex_file(jstr(f, "file"));
    if (!t) return;
    float w = jnum(f, "w", 0) * sc * fabsf(sx), h = jnum(f, "h", 0) * sc * fabsf(sy);
    DrawTexturePro(*t, (Rectangle){0, 0, sx < 0 ? -t->width : t->width, sy < 0 ? -t->height : t->height},
                   // a mirrored sprite mirrors its pivot too (as limbex.render does for exported frames)
                   (Rectangle){mid + dx * sc - (sx < 0 ? w - jnum(f, "px", 0) * sc * fabsf(sx) : jnum(f, "px", 0) * sc * fabsf(sx)),
                               base - dy * sc - (sy < 0 ? h - jnum(f, "py", 0) * sc * fabsf(sy) : jnum(f, "py", 0) * sc * fabsf(sy)), w, h},
                   (Vector2){0}, 0, WHITE);
}

// ── grouping: rows of (header | run of cards). An identity in two associations appears under both.
typedef struct { bool header; char value[48]; int count, first, n; } GRow;
static GRow *grows; static int ngrows, *order, norder;
typedef struct { char value[48]; double num; bool numeric; const char *label; } GKey;
static int gkey_cmp(const void *a, const void *b) {
    const GKey *x = a, *y = b;
    if (x->numeric && y->numeric) return (x->num > y->num) - (x->num < y->num);
    if (x->numeric != y->numeric) return x->numeric ? -1 : 1;
    if (!*x->value != !*y->value) return *x->value ? -1 : 1;  // "none" last
    return strcmp(x->label, y->label);
}
static bool split_general;  // season grouping: general identities (the game's general dispenser) in their own group
static void build_groups(int cols) {
    const char *gf = facet_name(A.group);
    if (split_general && !strcmp(gf, "season")) gf = "season_split";
    static GKey keys[1024]; int nkeys = 0;
    int cap = A.ncards * 4 + 1, nm = 0;
    int *member = malloc(sizeof(int) * cap), *mkey = malloc(sizeof(int) * cap);
    for (int i = 0; i < A.ncards; i++) {
        cJSON *vals = cJSON_GetObjectItem(cJSON_GetObjectItem(A.cards[i].o, "facets"), gf);
        int nv = cJSON_GetArraySize(vals);
        for (int t = 0; t < (nv ? nv : 1); t++) {
            const char *v = nv ? cJSON_GetArrayItem(vals, t)->valuestring : "";
            int k = -1;
            for (int q = 0; q < nkeys; q++) if (!strcmp(keys[q].value, v)) { k = q; break; }
            if (k < 0 && nkeys < 1024) {
                k = nkeys++; GKey *g = &keys[k];
                snprintf(g->value, sizeof g->value, "%s", v);
                char *end; g->num = strtod(v, &end); g->numeric = *v && !*end;
                g->label = !*v ? T("None", "없음", "なし") : strcmp(gf, "season_split") ? facet_label(gf, v)
                         : !strcmp(v, "general") ? T("Standard", "상시", "常設") : facet_label("season", v);
            }
            if (k >= 0 && nm < cap) { member[nm] = i; mkey[nm++] = k; }
        }
    }
    int remap[1024]; GKey sorted[1024];
    memcpy(sorted, keys, sizeof(GKey) * nkeys);
    qsort(sorted, nkeys, sizeof(GKey), gkey_cmp);
    for (int a = 0; a < nkeys; a++) for (int k = 0; k < nkeys; k++) if (!strcmp(sorted[a].value, keys[k].value)) remap[a] = k;
    free(order); order = malloc(sizeof(int) * (nm + 1)); norder = 0;
    free(grows); grows = malloc(sizeof(GRow) * (nm + nkeys + 1)); ngrows = 0;
    for (int a = 0; a < nkeys; a++) {
        int k = remap[a], start = norder;
        for (int m = 0; m < nm; m++) if (mkey[m] == k) order[norder++] = member[m];
        GRow h = {true, "", norder - start, 0, 0}; snprintf(h.value, sizeof h.value, "%s", sorted[a].label);
        grows[ngrows++] = h;
        for (int p = start; p < norder; p += cols) grows[ngrows++] = (GRow){false, "", 0, p, (norder - p) < cols ? (norder - p) : cols};
    }
    free(member); free(mkey);
}

// ── animation clips: the identity's own rig first (game order), then partner rigs drawn with it (e.g. Hanafuda's Meursault)
static int corder[96], ncorder;
static int clip_rank(const char *n) {
    const char *t = strrchr(n, '_') ? strrchr(n, '_') + 1 : n;
    const char *k[] = {"Default", "Move", "S1", "S2", "S3", "Guard", "Evade", "Parrying", "Damaged", "Dead"};
    for (int i = 0; i < 10; i++) if (!strcmp(t, k[i])) return i;
    return strncmp(n, "Recorded", 8) ? 10 : 11;
}
static int rig_len(const char *n) { const char *u = strrchr(n, '_'); return u ? (int)(u - n) : 0; }
static const char *own_rig; static int own_len;
static int clip_cmp(const void *a, const void *b) {
    cJSON *ca = cJSON_GetArrayItem(cJSON_GetObjectItem(A.anim, "clips"), *(const int *)a);
    cJSON *cb = cJSON_GetArrayItem(cJSON_GetObjectItem(A.anim, "clips"), *(const int *)b);
    const char *na = jstr(ca, "name"), *nb = jstr(cb, "name");
    int pa = !(rig_len(na) == own_len && !strncmp(na, own_rig, own_len)), pb = !(rig_len(nb) == own_len && !strncmp(nb, own_rig, own_len));
    if (pa != pb) return pa - pb;
    if (pa && (rig_len(na) != rig_len(nb) || strncmp(na, nb, rig_len(na)))) return strcmp(na, nb);
    return clip_rank(na) - clip_rank(nb);
}
static void order_clips(void) {
    cJSON *clips = cJSON_GetObjectItem(A.anim, "clips");
    ncorder = 0;
    for (int i = 0; i < cJSON_GetArraySize(clips) && ncorder < 96; i++) corder[ncorder++] = i;
    own_rig = ncorder ? jstr(cJSON_GetArrayItem(clips, 0), "name") : ""; own_len = rig_len(own_rig);
    qsort(corder, ncorder, sizeof(int), clip_cmp);
}

static void click_card(int pos) {
    Card *c = &A.cards[order[pos]];
    bool shift = IsKeyDown(KEY_LEFT_SHIFT) || IsKeyDown(KEY_RIGHT_SHIFT), ctrl = IsKeyDown(KEY_LEFT_CONTROL) || IsKeyDown(KEY_RIGHT_CONTROL);
    if (shift && anchor >= 0) for (int p = anchor < pos ? anchor : pos; p <= (anchor < pos ? pos : anchor); p++) set_selected(&A.cards[order[p]], true);
    else if (ctrl) set_selected(c, !is_selected(c->key));
    if (!shift) anchor = pos;
    cursor = pos; inspect_key(c->key);
}

static void header(int W, float PAD) {
    text(F_HEAD, "LIMBEX", PAD + 2, 14, 30, C_CREAM);
    float sx = PAD + 2 + twidth(F_HEAD, "LIMBEX", 30) + 28;
    if (cJSON_GetArraySize(A.kinds) > 1) {  // kind tabs appear once there's more than identities
        for (int k = 0; k < cJSON_GetArraySize(A.kinds); k++) {
            char u[64]; upper(u, jlabel(cJSON_GetObjectItem(cJSON_GetArrayItem(A.kinds, k), "name")), 64);
            Font f = head_or_body(u);
            if (toggle_text(f, u, sx, 24, 14, A.kind == k)) { A.kind = k; A.group = 0; A.nfilter = 0; scroll_y = 0; refresh_query(); }
            sx += twidth(f, u, 14) + 18;
        }
        sx += 16;
    }
    // first facet as toggles (sinners); ctrl adds, plain click picks one
    cJSON *vals = cJSON_GetObjectItem(cJSON_GetArrayItem(facets(), 0), "values");
    int nv = cJSON_GetArraySize(vals), idx[64];
    for (int i = 0; i < nv && i < 64; i++) idx[i] = i;
    for (int a = 0; a < nv && a < 64; a++) for (int b = a + 1; b < nv && b < 64; b++)
        if (atof(jstr(cJSON_GetArrayItem(vals, idx[b]), "value")) < atof(jstr(cJSON_GetArrayItem(vals, idx[a]), "value"))) { int t = idx[a]; idx[a] = idx[b]; idx[b] = t; }
    float right = W - PAD - 150;
    for (int i = 0; i < nv && i < 64 && sx < right; i++) {
        cJSON *v = cJSON_GetArrayItem(vals, idx[i]);
        const char *val = jstr(v, "value");
        char u[64]; upper(u, jlabel(cJSON_GetObjectItem(v, "labels")), 64);
        Font f = head_or_body(u); float sz = f.texture.id == F_HEAD.texture.id ? 14 : 15;
        int on = -1; for (int k = 0; k < A.nfilter; k++) if (!strcmp(A.filter[k], val)) on = k;
        if (toggle_text(f, u, sx, 24, sz, on >= 0)) {
            if (IsKeyDown(KEY_LEFT_CONTROL) || IsKeyDown(KEY_RIGHT_CONTROL)) {
                if (on >= 0) memmove(A.filter[on], A.filter[on + 1], (--A.nfilter - on) * 32);
                else if (A.nfilter < 64) snprintf(A.filter[A.nfilter++], 32, "%s", val);
            } else {
                bool only = on >= 0 && A.nfilter == 1;
                A.nfilter = 0;
                if (!only) snprintf(A.filter[A.nfilter++], 32, "%s", val);
            }
            scroll_y = 0; refresh_query();
        }
        sx += twidth(f, u, sz) + 18;
    }
    // right: settings, language
    const char *st = T("SETTINGS", "설정", "設定");
    Font sf = head_or_body(st);
    if (toggle_text(sf, st, W - PAD - 70 - twidth(sf, st, 13), 24, 13, A.popup == POP_SETTINGS)) A.popup = POP_SETTINGS;
    const char *ln = T("EN", "한국어", "日本語");
    if (toggle_text(F_BODY, ln, W - PAD - twidth(F_BODY, ln, 14), 24, 14, false)) {
        lang = (lang + 1) % 3;
        config_set("lang", cJSON_CreateString(lang_key()));
    }

    float gy = 62;
    DrawLine(PAD, gy - 8, W - PAD, gy - 8, C_LINE);
    float gx = PAD + 2;
    for (int g = 0; g < cJSON_GetArraySize(facets()); g++) {
        const char *t = facet_title(facet_name(g)); Font f = head_or_body(t);
        if (toggle_text(f, t, gx, gy, 13, A.group == g)) { A.group = g; scroll_y = 0; }
        gx += twidth(f, t, 13) + 20;
    }
    if (!strcmp(facet_name(A.group), "season")) {
        const char *l = T("Separate standard", "상시 분리", "常設を分ける");
        if (checkbox(gx + 4, gy - 1, l, &split_general)) scroll_y = 0;
        gx += twidth(F_BODY, l, 14) + 44;
    }
    Rectangle sr = {gx + 20, gy - 5, 280, 24};
    if (IsKeyPressed(KEY_SLASH) && !A.search_edit && !A.popup) { A.search_edit = true; GetCharPressed(); }
    if (text_field(sr, A.search, sizeof A.search, &A.search_edit, T("search  /", "검색  /", "検索  /"))) { scroll_y = 0; refresh_query(); }
    {   // card art for every card (UT1 / UT3); the inspector overrides one identity
        bool ego = !strcmp(jstr(kind_obj(), "kind"), "ego");  // E.G.O art: awakening / corrosion
        const char *cap = T("CARD ART", "카드 아트", "カードアート"), *ut[2] = {ego ? T("AWAKEN", "각성", "覚醒") : "UT1", ego ? T("CORROSION", "침식", "侵蝕") : "UT3"};
        float ax = sr.x + sr.width + 110; Font cf = head_or_body(cap);  // past the "N of M" count
        text(cf, cap, ax, gy, 13, C_DIM);
        int nv = choice(ax + twidth(cf, cap, 13) + 12, gy, ut, 2, A.art);
        if (nv != A.art) set_card_art(NULL, nv);
    }
    char cnt[64]; snprintf(cnt, 64, T("%d of %d", "%d / %d", "%d / %d"), A.ncards, (int)jnum(kind_obj(), "count", 0));
    text(F_BODY, cnt, sr.x + sr.width + 12, gy - 1, 14, C_DIM);
}

static void keyboard(int cols, bool was_editing) {
    if (A.search_edit || was_editing || A.popup || !norder) return;  // esc/enter that ended typing aren't grid keys
    int mv = 0;
    if (IsKeyPressed(KEY_RIGHT) || IsKeyPressedRepeat(KEY_RIGHT)) mv = 1;
    if (IsKeyPressed(KEY_LEFT) || IsKeyPressedRepeat(KEY_LEFT)) mv = -1;
    if (IsKeyPressed(KEY_DOWN) || IsKeyPressedRepeat(KEY_DOWN)) mv = cols;
    if (IsKeyPressed(KEY_UP) || IsKeyPressedRepeat(KEY_UP)) mv = -cols;
    bool shift = IsKeyDown(KEY_LEFT_SHIFT) || IsKeyDown(KEY_RIGHT_SHIFT), ctrl = IsKeyDown(KEY_LEFT_CONTROL) || IsKeyDown(KEY_RIGHT_CONTROL);
    if (mv) {
        int old = cursor; cursor += mv;
        if (cursor < 0) cursor = 0;
        if (cursor >= norder) cursor = norder - 1;
        if (shift) for (int p = old < cursor ? old : cursor; p <= (old < cursor ? cursor : old); p++) set_selected(&A.cards[order[p]], true);
        inspect_key(A.cards[order[cursor]].key);
    }
    if (IsKeyPressed(KEY_SPACE)) { Card *c = &A.cards[order[cursor]]; set_selected(c, !is_selected(c->key)); }
    if (IsKeyPressed(KEY_ESCAPE)) A.nsel = 0;
    if (ctrl && IsKeyPressed(KEY_A)) for (int p = 0; p < norder; p++) set_selected(&A.cards[order[p]], true);
    if (IsKeyPressed(KEY_ENTER) && A.nsel && !*A.job) start_export();
}

static void inspector(Rectangle R) {
    nine(UI_PANEL, R, .6f, WHITE);
    if (!*A.inspect) { text(F_BODY, T("Pick an identity", "인격을 선택하세요", "人格を選んでください"), R.x + 22, R.y + 22, 15, C_DIM); return; }
    float x = R.x + 22, y = R.y + 20, w = R.width - 44;
    if (strcmp(last_inspect, A.inspect)) { snprintf(last_inspect, sizeof last_inspect, "%s", A.inspect); clip_i = 0; anim_t = 0; ncorder = 0; }
    cJSON *d = A.detail;
    if (!d) {  // details on their way: name the clicked identity at once, from its card
        for (int i = 0; i < A.ncards; i++) if (!strcmp(A.cards[i].key, A.inspect)) {
            text_clip(F_BODY, jlabel(cJSON_GetObjectItem(A.cards[i].o, "names")), x, y + 20, 21, w, C_CREAM);
            break;
        }
        text(F_BODY, A.inspect, x, y, 13, C_DIM);
    }
    if (d) {
        cJSON *data = cJSON_GetObjectItem(d, "data");
        const char *who = "", *season = "";
        cJSON *f; cJSON_ArrayForEach(f, cJSON_GetObjectItem(d, "facets")) {
            if (!strcmp(jstr(f, "facet"), facet_name(0))) who = jlabel(cJSON_GetObjectItem(f, "labels"));
            if (!strcmp(jstr(f, "facet"), "season")) season = jlabel(cJSON_GetObjectItem(f, "labels"));
        }
        char su[64]; upper(su, who, 64); Font hf = head_or_body(su);
        brush((Rectangle){x - 10, y - 5, fmaxf(160, twidth(hf, su, 13) + 60), 24}, 255);
        text(hf, su, x, y, hf.texture.id == F_HEAD.texture.id ? 13 : 15, C_CREAM);
        char meta[128]; snprintf(meta, sizeof meta, "%s · %s", jstr(d, "key"), season);
        ui_need(meta);
        text_clip(F_BODY, meta, x + w - fminf(twidth(F_BODY, meta, 13), w - 170), y, 13, w - 170, C_DIM);
        cJSON *names = cJSON_GetObjectItem(d, "names");
        {   // this identity's card art: UT1 / UT3
            bool ego = !strcmp(jstr(kind_obj(), "kind"), "ego");
            const char *ut[2] = {ego ? T("AWAKEN", "각성", "覚醒") : "UT1", ego ? T("CORROSION", "침식", "侵蝕") : "UT3"}; int cur = card_art(A.inspect);
            int nv = choice(x + w - (ego ? 170 : 74), y + 22, ut, 2, cur);
            if (nv != cur) set_card_art(A.inspect, nv);
        }
        text_clip(F_BODY, jlabel(names), x, y + 20, 21, w - 90, C_CREAM);
        const char *alt = lang ? jstr(names, "en") : jstr(names, "kr"); ui_need(alt);
        text_clip(F_BODY, alt, x, y + 46, 14, w, C_DIM);
        float cx = x, cy = y + 70;
        cJSON_ArrayForEach(f, cJSON_GetObjectItem(d, "facets")) {
            bool assoc = !strcmp(jstr(f, "facet"), "association") || !strcmp(jstr(f, "facet"), "risk");
            if (!assoc && strcmp(jstr(f, "facet"), "trait")) continue;
            const char *l = jlabel(cJSON_GetObjectItem(f, "labels")); float tw = twidth(F_BODY, l, 13);
            if (cx + tw > x + w) { cx = x; cy += 18; }
            text(F_BODY, l, cx, cy, 13, assoc ? C_CREAM : C_DIM); cx += tw + 14;
        }
        (void)data;
        y = cy + 28;
    } else y += 98;

    // battle animation from the game's AnimationClips (frames made by the backend on demand)
    Rectangle stg = {x - 6, y, w + 12, R.y + R.height - y - 18};
    nine(UI_INSET, stg, 1, WHITE);
    cJSON *clips = cJSON_GetObjectItem(A.anim, "clips");
    if (A.anim && !ncorder) order_clips();
    if (!A.anim) { text(F_BODY, T("loading animation…", "애니메이션 불러오는 중…", "アニメーション読込中…"), stg.x + 12, stg.y + 12, 13, C_DIM); return; }
    if (!ncorder) { text(F_BODY, T("no battle animation", "전투 애니메이션 없음", "戦闘アニメーションなし"), stg.x + 12, stg.y + 12, 13, C_DIM); return; }
    if (A.demo && getenv("LIMBEX_DEMO_CLIP") && !clip_i) {  // screenshots: a position, or a clip name
        const char *dc = getenv("LIMBEX_DEMO_CLIP");
        clip_i = atoi(dc);
        for (int q = 0; q < ncorder; q++) if (!strcmp(jstr(cJSON_GetArrayItem(clips, corder[q]), "name"), dc)) clip_i = q;
    }
    if (clip_i >= ncorder) clip_i = 0;
    cJSON *cl = cJSON_GetArrayItem(clips, corder[clip_i]), *fr = cJSON_GetObjectItem(cl, "frames");
    int nf = cJSON_GetArraySize(fr);
    if (!nf) return;
    float dur = jnum(cJSON_GetArrayItem(fr, nf - 1), "t", 0) + 0.15f;
    if (playing) anim_t = fmodf(anim_t + GetFrameTime(), dur);
    int k = 0; float up = 1, down = 0, left = 1, right = 1;  // the clip's extent around its pivot (feet)
    for (int q = 0; q < nf; q++) {
        cJSON *f = cJSON_GetArrayItem(fr, q);
        if (jnum(f, "t", 0) <= anim_t) k = q;
        float px = jnum(f, "px", 0), py = jnum(f, "py", 0), fw = jnum(f, "w", 0), fh = jnum(f, "h", 0);
        if (fw > 0) { up = fmaxf(up, py); down = fmaxf(down, fh - py); left = fmaxf(left, px); right = fmaxf(right, fw - px); }
        tex_file(jstr(f, "file"));  // warm the whole clip
    }
    cJSON *f = cJSON_GetArrayItem(fr, k);
    // fill the stage (height or width, whichever runs out first), up to 2x on big windows; feet stay on the floor line
    float sc = fminf(fminf((stg.height - 64) / (up + down), (stg.width - 24) / (left + right)), 2);
    float top = stg.y + 22, room = stg.height - 64;  // between the top edge and the clip name row
    float base = top + (room - (up + down) * sc) / 2 + up * sc;  // centred when width is what limits the scale
    float mid = stg.x + stg.width / 2 + (left - right) * sc / 2;  // centre the clip's box, not its pivot
    DrawEllipse(mid, base, 70, 9, (Color){0, 0, 0, 120});
    ui_scissor(stg.x + 2, stg.y + 2, stg.width - 4, stg.height - 4);
    cJSON *lays = cJSON_GetObjectItem(cl, "layers");
    for (int pass = 0; pass < 3; pass++) {  // layers behind the body, the body, layers in front (the game's sort order)
        if (pass == 1) { draw_sprite(f, mid, base, sc, 0, 0, 1, 1); continue; }
        cJSON *ly; cJSON_ArrayForEach(ly, lays) {
            if (cJSON_IsTrue(cJSON_GetObjectItem(ly, "front")) != (pass == 2)) continue;
            cJSON *lf = cJSON_GetObjectItem(ly, "frames"), *g = NULL, *q;
            cJSON_ArrayForEach(q, lf) { if (jnum(q, "t", 0) <= anim_t) g = q; else break; }
            if (g && cJSON_IsTrue(cJSON_GetObjectItem(g, "on")))
                draw_sprite(g, mid, base, sc, jnum(g, "dx", 0), jnum(g, "dy", 0), jnum(g, "sx", 1), jnum(g, "sy", 1));
        }
    }
    EndScissorMode();
    const char *nm = jstr(cl, "name");
    bool partner = !(rig_len(nm) == own_len && !strncmp(nm, own_rig, own_len));
    char cn[128];
    if (partner) snprintf(cn, sizeof cn, "%.*s · %s   %d/%d", rig_len(nm), nm, nm + rig_len(nm) + 1, k + 1, nf);
    else snprintf(cn, sizeof cn, "%s   %d/%d", nm + (own_len ? own_len + 1 : 0), k + 1, nf);
    ui_need(cn);
    float ny = stg.y + stg.height - 28;
    Rectangle pv = {stg.x + 10, ny - 2, 20, 20}, nx = {stg.x + stg.width - 30, ny - 2, 20, 20};
    text(F_HEAD, "<", pv.x + 5, ny, 15, hit(pv) ? C_ORANGE : C_CREAM);
    text(F_HEAD, ">", nx.x + 5, ny, 15, hit(nx) ? C_ORANGE : C_CREAM);
    if (clicked(pv)) { clip_i = (clip_i + ncorder - 1) % ncorder; anim_t = 0; }
    if (clicked(nx)) { clip_i = (clip_i + 1) % ncorder; anim_t = 0; }
    text(F_BODY, cn, mid - twidth(F_BODY, cn, 13) / 2, ny + 1, 13, partner ? C_DIM : C_TEXT);
    if (clicked((Rectangle){stg.x, stg.y, stg.width, stg.height - 36})) playing = !playing;
    if (!playing) text(F_BODY, T("paused", "일시정지", "一時停止"), stg.x + 12, stg.y + 10, 12, C_DIM);
    float ey = stg.y + 28; cJSON *ef;  // skill timelines: the effects switched on right now (particles aren't drawn yet)
    cJSON_ArrayForEach(ef, cJSON_GetObjectItem(cl, "effects")) {
        float t0 = jnum(ef, "t", 0), d = jnum(ef, "d", 0);
        if (anim_t < t0 || anim_t > t0 + d) continue;
        const char *tg = jstr(ef, "target"), *slash = strrchr(tg, '/');
        char lb[80]; snprintf(lb, sizeof lb, "+ %s", slash ? slash + 1 : tg); ui_need(lb);
        text(F_BODY, lb, stg.x + 12, ey, 12, C_ORANGE); ey += 16;
    }
}

static void export_bar(int W, int H, float PAD, float BOT) {
    float by = H - BOT + 6;
    DrawLine(PAD, by - 6, W - PAD, by - 6, C_LINE);
    // selection, per first-facet value
    char sel[256]; int o = snprintf(sel, sizeof sel, T("%d selected", "%d개 선택", "%d 件選択"), A.nsel);
    char seen[16][64]; int ns = 0;
    for (int i = 0; i < A.nsel && o < 200; i++) {
        bool dup = false; for (int q = 0; q < ns; q++) if (!strcmp(seen[q], A.sel[i].who)) dup = true;
        if (dup || ns >= 16) continue;
        snprintf(seen[ns++], 64, "%s", A.sel[i].who);
        int n = 0; for (int j = 0; j < A.nsel; j++) n += !strcmp(A.sel[j].who, A.sel[i].who);
        o += snprintf(sel + o, sizeof sel - o, "%s%s %d", ns > 1 ? ", " : "   ", facet_label(facet_name(0), A.sel[i].who), n);
    }
    ui_need(sel);
    float left_w = W * 0.34f - PAD;
    text_clip(F_BODY, sel, PAD + 2, by + 4, 15, left_w, A.nsel ? C_ROSE : C_DIM);
    if (*A.note) text_clip(F_BODY, A.note, PAD + 2, by + 26, 12, left_w - 100, C_TEXT);
    else if (A.nsel) text(F_BODY, T("esc clears · enter exports", "esc 해제 · enter 내보내기", "esc 解除 · enter 書き出し"), PAD + 2, by + 26, 12, C_DIM);

    Rectangle btn = {W - PAD - 170, by - 2, 170, 42};
    float ex = W * 0.36f;
    bool bg = *A.job && !strcmp(A.job_kind, "rescan");  // the launch-time update check stays out of the way
    if (bg) {
        char pr[96]; snprintf(pr, sizeof pr, A.total > 0 ? "%s  %.0f / %.0f" : "%s…", T("checking for game updates", "게임 업데이트 확인 중", "ゲーム更新を確認中"), A.done, A.total);
        text(F_BODY, pr, PAD + 2 + left_w - twidth(F_BODY, pr, 11), by + 28, 11, C_DIM);
    }
    if (*A.job && !bg) {  // progress replaces the controls while an export/download runs
        const char *what = strcmp(A.job_kind, "export") ? T("Downloading", "다운로드 중", "ダウンロード中") :
                           !strcmp(A.stage, "plan") ? T("Preparing", "준비 중", "準備中") :
                           !strcmp(A.stage, "place") ? T("Writing files", "파일 쓰는 중", "ファイル書込中") : T("Exporting", "내보내는 중", "書き出し中");
        char pr[128]; snprintf(pr, sizeof pr, A.total > 0 ? "%s  %.0f / %.0f" : "%s…", what, A.done, A.total);
        text(F_BODY, pr, ex, by + 4, 14, C_TEXT);
        Rectangle bar = {ex, by + 26, btn.x - ex - 24, 4};
        DrawRectangleRec(bar, C_LINE);
        if (A.total > 0) DrawRectangle(bar.x, bar.y, bar.width * fminf(1, A.done / A.total), bar.height, C_CRIMSON);
        if (button(btn, T("CANCEL", "취소", "キャンセル"), true, false)) {
            cJSON *p = cJSON_CreateObject(); cJSON_AddStringToObject(p, "job", A.job);
            call("job.cancel", p, NULL, NULL);
        }
        return;
    }
    cJSON *c; cJSON_ArrayForEach(c, cJSON_GetObjectItem(kind_obj(), "contents")) {
        const char *n = jstr(c, "name"), *l = jlabel(cJSON_GetObjectItem(c, "label"));
        bool on = content_on(n);
        if (checkbox(ex, by + 3, l, &on)) content_set(n, on);
        ex += twidth(F_BODY, l, 14) + 38;
    }
    ex += 6;
    const char *ct = jstr(A.opts, "container");
    const char *fm[3] = {T("Folder", "폴더", "フォルダ"), "ZIP", "TAR.GZ"};
    int cur = !strcmp(ct, "zip") ? 1 : !strcmp(ct, "targz") ? 2 : 0;
    int nc = choice(ex, by + 4, fm, 2 + (cur == 2), cur);
    if (nc != cur) { cJSON_DeleteItemFromObject(A.opts, "container"); cJSON_AddStringToObject(A.opts, "container", nc == 1 ? "zip" : nc == 2 ? "targz" : "folder"); }
    for (int i = 0; i < 2 + (cur == 2); i++) ex += twidth(head_or_body(fm[i]), fm[i], 14) + 18;
    Rectangle more = {btn.x - 44, btn.y + 6, 34, 30};
    if (button(more, "···", true, false)) A.popup = POP_EXPORT;
    const char *out = jstr(A.config, "output_dir");
    Rectangle od = {ex + 6, by + 2, more.x - ex - 16, 36};
    ui_need(out);
    text_clip(F_BODY, *out ? out : T("Desktop/LimbusExtract", "바탕화면/LimbusExtract", "デスクトップ/LimbusExtract"), od.x, by + 5, 13, od.width, hit(od) ? C_TEXT : C_DIM);
    text_clip(F_BODY, T("output folder · click to change", "저장 폴더 · 클릭해서 변경", "保存先 · クリックで変更"), od.x, by + 24, 11, od.width, C_DIM);
    if (clicked(od)) {
        char p[1024];
        if (dialog_folder(T("Export to", "내보낼 폴더", "書き出し先"), p, sizeof p)) config_set("output_dir", cJSON_CreateString(p));
    }
    cJSON *res = A.result;
    if (res && *A.note && !*A.job) {  // after an export: open what was written
        const char *dst = cJSON_GetArraySize(cJSON_GetObjectItem(res, "archive")) ? jstr(res, "out") : jstr(res, "out");
        if (button((Rectangle){PAD + 2 + left_w - 90, by + 2, 90, 22}, T("open", "열기", "開く"), true, false)) open_folder(dst);
    }
    if (button(btn, T("EXPORT", "내보내기", "書き出し"), A.nsel > 0 && !bg, true)) start_export();
}

void screen_main(void) {
    int W = ui_w(), H = ui_h();
    const float TOP = 92, RIGHTW = 420, BOT = 64, PAD = 14;
    if (!A.kinds) { text(F_BODY, T("Loading…", "불러오는 중…", "読込中…"), PAD, PAD, 16, C_DIM); return; }
    Rectangle grid = {PAD, TOP, W - RIGHTW - PAD * 2, H - TOP - BOT - PAD};
    const float CW = 132, CH = 196, GAP = 8, HH = 34;
    int cols = (int)((grid.width - 24 + GAP) / (CW + GAP)); if (cols < 1) cols = 1;
    build_groups(cols);
    if (cursor >= norder) cursor = norder ? norder - 1 : 0;
    bool was_editing = A.search_edit;
    header(W, PAD);
    keyboard(cols, was_editing);

    float total = 0; for (int r = 0; r < ngrows; r++) total += grows[r].header ? HH : CH + GAP;
    if (hit(grid)) scroll_y -= GetMouseWheelMove() * 90;
    if (IsKeyPressed(KEY_UP) || IsKeyPressed(KEY_DOWN) || IsKeyPressedRepeat(KEY_UP) || IsKeyPressedRepeat(KEY_DOWN)) {  // keep the cursor in view
        float yy = 0;
        for (int r = 0; r < ngrows; r++) {
            GRow *g = &grows[r]; float h = g->header ? HH : CH + GAP;
            if (!g->header && cursor >= g->first && cursor < g->first + g->n) {
                if (yy < scroll_y) scroll_y = yy - HH;
                if (yy + CH > scroll_y + grid.height) scroll_y = yy + CH - grid.height;
            }
            yy += h;
        }
    }
    if (scroll_y > total - grid.height) scroll_y = total - grid.height;
    if (scroll_y < 0) scroll_y = 0;
    ui_scissor(grid.x, grid.y, grid.width, grid.height);
    float yy = grid.y - scroll_y;
    for (int r = 0; r < ngrows; r++) {
        GRow *g = &grows[r]; float h = g->header ? HH : CH + GAP;
        bool near = yy + h >= grid.y - 2 * (CH + GAP) && yy <= grid.y + grid.height + 2 * (CH + GAP);  // prefetch 2 rows
        if (!g->header && near) for (int c = 0; c < g->n; c++) want_thumb(&A.cards[order[g->first + c]]);
        if (yy + h < grid.y || yy > grid.y + grid.height) { yy += h; continue; }
        if (g->header) {
            char u[64]; upper(u, g->value, 64); Font f = head_or_body(u);
            brush((Rectangle){grid.x - 4, yy + 4, 360, 26}, 230);
            text(f, u, grid.x + 10, yy + 9, f.texture.id == F_HEAD.texture.id ? 15 : 16, C_CREAM);
            char n[16]; snprintf(n, sizeof n, "%d", g->count);
            text(F_BODY, n, grid.x + 372, yy + 10, 13, C_DIM);
        } else for (int c = 0; c < g->n; c++) {
            int pos = g->first + c; Card *cd = &A.cards[order[pos]];
            bool sel = is_selected(cd->key);
            Rectangle cr = {grid.x + c * (CW + GAP), yy, CW, CH};
            bool hot = hit(cr) && hit(grid);
            DrawRectangleRec(cr, (Color){16, 13, 11, 255});
            Rectangle art = {cr.x + 1, cr.y + 1, cr.width - 2, 132};
            int av = card_art(cd->key);  // UT3 still loading (or none: base identities): show UT1 meanwhile
            draw_cover(tex_file(cd->thumb[av] ? cd->thumb[av] : cd->thumb[0]), art);
            DrawRectangleGradientV(art.x, art.y + art.height - 40, art.width, 40, (Color){0, 0, 0, 0}, (Color){10, 8, 6, 230});
            cJSON *risk = cJSON_GetArrayItem(cJSON_GetObjectItem(cJSON_GetObjectItem(cd->o, "facets"), "risk"), 0);
            if (risk) text(F_HEAD, risk->valuestring, art.x + 5, art.y + 4, 13, C_ORANGE);  // E.G.O: risk level
            else {
                int rank = (int)jnum(cd->o, "rank", 1);
                char rk[4] = "000"; rk[rank < 1 ? 1 : rank > 3 ? 3 : rank] = 0;  // rarity the way the game writes it
                text(F_HEAD, rk, art.x + 5, art.y + 4, 14, rank >= 3 ? C_ORANGE : C_CREAM);
            }
            char su[48]; upper(su, facet_label(facet_name(0), first_val(cd->o, facet_name(0))), 48);
            Font sf = head_or_body(su);
            text(sf, su, art.x + 6, art.y + art.height - 18, sf.texture.id == F_HEAD.texture.id ? 11 : 13, C_CREAM);
            const char *t = card_name(cd); char l1[160] = "", l2[160] = ""; float tw = cr.width - 16;
            {   // two lines, wrapped on spaces
                const char *sp = t, *cut = NULL; char tmp[160];
                while ((sp = strchr(sp, ' '))) { snprintf(tmp, sizeof tmp, "%.*s", (int)(sp - t), t); if (twidth(F_BODY, tmp, 13) > tw) break; cut = sp; sp++; }
                if (twidth(F_BODY, t, 13) <= tw || !cut) snprintf(l1, sizeof l1, "%s", t);
                else { snprintf(l1, sizeof l1, "%.*s", (int)(cut - t), t); snprintf(l2, sizeof l2, "%s", cut + 1); }
            }
            text_clip(F_BODY, l1, cr.x + 8, art.y + art.height + 6, 13, tw, C_TEXT);
            text_clip(F_BODY, l2, cr.x + 8, art.y + art.height + 22, 13, tw, C_TEXT);
            text(F_BODY, cd->key, cr.x + 8, cr.y + CH - 20, 11, C_DIM);
            DrawRectangleLinesEx(cr, 1, hot || sel ? C_BRONZE : C_LINE);
            if (sel) { nine(UI_FOCUS, (Rectangle){cr.x - 6, cr.y - 6, cr.width + 12, cr.height + 12}, .42f, WHITE); diamond(cr.x + cr.width - 26, cr.y + CH - 26, 18, true); }
            else if (hot) nine(UI_HOVER, (Rectangle){cr.x - 3, cr.y - 3, cr.width + 6, cr.height + 6}, .5f, (Color){255, 255, 255, 170});
            if (!strcmp(A.inspect, cd->key)) DrawRectangle(cr.x + 8, cr.y + CH - 4, cr.width - 16, 2, C_CREAM);
            if (pos == cursor && !hot && !sel) DrawRectangleLinesEx(cr, 1, C_CREAM);
            if (hot && IsMouseButtonPressed(MOUSE_BUTTON_LEFT)) {
                static double last; static int last_pos = -1;
                if (pos == last_pos && now_s() - last < 0.35) set_selected(cd, !sel); else click_card(pos);
                last = now_s(); last_pos = pos;
            }
        }
        yy += h;
    }
    EndScissorMode();
    if (!A.ncards && A.query) text(F_BODY, T("Nothing matches.", "일치하는 항목이 없습니다.", "該当なし。"), grid.x + 6, grid.y + 10, 15, C_DIM);
    if (total > grid.height) { float k = grid.height / total; DrawRectangle(grid.x + grid.width - 3, grid.y + scroll_y * k, 3, grid.height * k, C_CRIMSON); }
    inspector((Rectangle){W - RIGHTW - PAD + 6, TOP - 6, RIGHTW, H - TOP - BOT - PAD + 6});
    export_bar(W, H, PAD, BOT);
}
