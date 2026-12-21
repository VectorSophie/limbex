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
static char last_inspect[KEYLEN];

static cJSON *facets(void) { return cJSON_GetObjectItem(kind_obj(), "facets"); }
static const char *facet_name(int i) { return jstr(cJSON_GetArrayItem(facets(), i), "facet"); }
static const char *facet_title(const char *f) {
    if (!strcmp(f, "sinner")) return T("SINNER", "수감자", "囚人");
    if (!strcmp(f, "season")) return T("SEASON", "시즌", "シーズン");
    if (!strcmp(f, "association")) return T("ASSOCIATION", "소속", "所属");
    if (!strcmp(f, "trait")) return T("TRAIT", "특성", "特性");
    if (!strcmp(f, "risk")) return T("RISK LEVEL", "위험도", "危険度");
    if (!strcmp(f, "sin")) return T("SIN", "죄악", "罪悪");
    if (!strcmp(f, "type")) return T("TYPE", "종류", "種類");
    if (!strcmp(f, "episode") || !strcmp(f, "chapter")) return T("CHAPTER", "장", "章");
    if (!strcmp(f, "category")) return T("CATEGORY", "분류", "分類");
    if (!strcmp(f, "abnormality")) return T("ABNORMALITY", "환상체", "幻想体");
    if (!strcmp(f, "mode")) return T("APPEARS IN", "등장", "登場");
    if (!strcmp(f, "class")) return T("CLASS", "분류", "分類");
    if (!strcmp(f, "format")) return T("ENCOUNTER", "전투 형식", "戦闘形式");
    if (!strcmp(f, "role")) return T("ROLE", "역할", "役割");
    if (!strcmp(f, "function")) return T("FUNCTION", "기능", "機能");
    if (!strcmp(f, "context")) return T("WHERE", "장소", "場所");
    if (!strcmp(f, "event")) return T("EVENT", "이벤트", "イベント");
    if (!strcmp(f, "tier")) return T("COMMUNITY TIER", "커뮤니티 등급", "コミュニティ分類");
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
typedef struct { bool header; char value[96]; int count, first, n; } GRow;
static GRow *grows; static int ngrows, *order, norder;
typedef struct { char value[96]; double num; bool numeric; const char *label; } GKey;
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
            if (toggle_text(f, u, sx, 24, 14, A.kind == k) || bench_click_tab == k) { switch_kind(k); bench_click_tab = -1; }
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
        if (sx + twidth(f, u, sz) > right) break;  // no room left before Settings: the facet row below lists them all
        int on = -1; for (int k = 0; k < A.nfilter; k++) if (!strcmp(A.filter[k], val)) on = k;
        if (toggle_text(f, u, sx, 24, sz, on >= 0)) {
            if (IsKeyDown(KEY_LEFT_CONTROL) || IsKeyDown(KEY_RIGHT_CONTROL)) {
                if (on >= 0) memmove(A.filter[on], A.filter[on + 1], (--A.nfilter - on) * 32);
                else if (A.nfilter < 64) snprintf(A.filter[A.nfilter++], sizeof A.filter[0], "%s", val);
            } else {
                bool only = on >= 0 && A.nfilter == 1;
                A.nfilter = 0;
                if (!only) snprintf(A.filter[A.nfilter++], sizeof A.filter[0], "%s", val);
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
    if (cJSON_IsTrue(cJSON_GetObjectItem(kind_obj(), "art_variants"))) {   // card art for every card (UT1 / UT3); the inspector overrides one identity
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

// ── an enemy's phases, forms, companions and parts (data: members / member_of / parts; preview: unpreviewable / transitions)
static const char *rel_label(const char *r) {
    if (!strcmp(r, "phase")) return T("Phase", "페이즈", "フェーズ");
    if (!strcmp(r, "transformation")) return T("Transformation", "변신", "変身");
    if (!strcmp(r, "mode_copy")) return T("Mode copy", "모드판", "モード版");
    if (!strcmp(r, "version")) return T("Version", "버전", "バージョン");
    if (!strcmp(r, "actor")) return T("Fights alongside", "함께 싸움", "共闘");
    if (!strcmp(r, "summon")) return T("Summon", "소환", "召喚");
    if (!strcmp(r, "mechanism")) return T("Mechanism", "기믹", "ギミック");
    if (!strcmp(r, "component")) return T("Linked unit", "연결 유닛", "関連ユニット");
    return T("Base", "기본", "基本");
}
static float boss_lines(cJSON *data, float x, float y, float w) {
    char line[256]; cJSON *m;
    cJSON_ArrayForEach(m, cJSON_GetObjectItem(data, "member_of")) {  // this entry belongs to another boss: go there
        snprintf(line, sizeof line, "%s %s  ›", rel_label(jstr(m, "relation")), T("of", "·", "·")); ui_need(line);
        float tw = twidth(F_BODY, line, 13);
        text(F_BODY, line, x, y, 13, C_DIM);
        if (toggle_text(F_BODY, jstr(m, "key"), x + tw + 8, y, 13, false)) { inspect_key(jstr(m, "key")); return y; }
        y += 18;
    }
    cJSON_ArrayForEach(m, cJSON_GetObjectItem(data, "members")) {  // phases merged here; forms and companions are their own entries
        if (!strcmp(jstr(m, "relation"), "base")) continue;
        const char *nm = jlabel(cJSON_GetObjectItem(m, "names")); ui_need(nm);
        char id[16]; snprintf(id, sizeof id, "%.*s", (int)strcspn(jstr(m, "appearance"), "_"), jstr(m, "appearance"));  // same-named prefabs (gondolas) apart
        snprintf(line, sizeof line, "%s · %s · %s", rel_label(jstr(m, "relation")), *nm ? nm : jstr(m, "appearance"), id); ui_need(line);
        if (*jstr(m, "key")) { if (toggle_text(F_BODY, line, x, y, 13, false)) { inspect_key(jstr(m, "key")); return y; } }
        else text_clip(F_BODY, line, x, y, 13, w, C_DIM);
        y += 18;
    }
    int sp = (int)jnum(data, "skill_phases", 0);
    if (sp > 1) { snprintf(line, sizeof line, T("%d phases on this model (skills change, the look doesn't)", "이 모델의 페이즈 %d개 (스킬만 바뀜)",
                                              "このモデルのフェーズ %d 個 (スキルのみ変化)"), sp); ui_need(line); text(F_BODY, line, x, y, 13, C_DIM); y += 18; }
    cJSON *pg; cJSON_ArrayForEach(pg, cJSON_GetObjectItem(data, "parts")) {  // body parts per prefab: "Phase 2 parts: BODY ×2*, LEFT_ARM*"
        const char *who = ""; cJSON_ArrayForEach(m, cJSON_GetObjectItem(data, "members")) if (!strcmp(jstr(m, "appearance"), pg->string)) who = jstr(m, "label");
        int n = snprintf(line, sizeof line, "%s%s%s:", who, *who ? " · " : "", T("parts", "부위", "部位")); cJSON *pt, *q;
        cJSON_ArrayForEach(pt, pg) {
            bool seen = false; for (q = pg->child; q != pt; q = q->next) if (!strcmp(jstr(q, "type"), jstr(pt, "type"))) seen = true;
            if (seen) continue;
            int cnt = 0, br = 0; for (q = pt; q; q = q->next) if (!strcmp(jstr(q, "type"), jstr(pt, "type"))) { cnt++; br |= cJSON_IsTrue(cJSON_GetObjectItem(q, "destroyable")); }
            char c[16] = ""; if (cnt > 1) snprintf(c, sizeof c, " ×%d", cnt);
            n += snprintf(line + n, n < (int)sizeof line ? sizeof line - n : 0, " %s%s%s", jstr(pt, "type"), c, br ? "*" : "");
        }
        ui_need(line); text_clip(F_BODY, line, x, y, 13, w, C_DIM); y += 18;
    }
    cJSON *lost = cJSON_GetObjectItem(A.anim, "unpreviewable"), *v;
    cJSON_ArrayForEach(v, lost) { snprintf(line, sizeof line, T("%s: frame-object motions, not previewed yet (exported as sprites)", "%s: 프레임 오브젝트 모션, 미리보기 미지원 (스프라이트로 내보냄)", "%s: フレームオブジェクトモーション、プレビュー未対応 (スプライトで書き出し)"),
                                           v->valuestring); ui_need(line); text_clip(F_BODY, line, x, y, 13, w, C_DIM); y += 18; }
    cJSON *tr = cJSON_GetObjectItem(A.anim, "transitions");
    cJSON_ArrayForEach(v, tr) { cJSON *first = cJSON_GetArrayItem(v, 0);
        snprintf(line, sizeof line, T("%s: transition effect %s", "%s: 전환 이펙트 %s", "%s: 転換エフェクト %s"), *v->string ? v->string : "-",
                 cJSON_IsString(first) ? first->valuestring : ""); ui_need(line); text_clip(F_BODY, line, x, y, 13, w, C_DIM); y += 18; }
    return y;
}

// ── an encounter's waves: map, then every unit as a chip (name ×count Lv) that opens its Enemies entry
static void encounter_lines(cJSON *data, float x, float y, float w, float bottom) {
    char line[256]; int wi = 0; cJSON *wv;
    double lv = jnum(data, "level", 0);
    if (lv > 0) { snprintf(line, sizeof line, T("Level %d · %s", "레벨 %d · %s", "レベル %d · %s"), (int)lv, jstr(data, "context")); ui_need(line); text(F_BODY, line, x, y, 13, C_DIM); y += 20; }
    cJSON_ArrayForEach(wv, cJSON_GetObjectItem(data, "waves")) {
        if (y > bottom) break;
        snprintf(line, sizeof line, T("Wave %d · %s", "웨이브 %d · %s", "ウェーブ %d · %s"), ++wi, *jstr(wv, "map") ? jstr(wv, "map") : "-"); ui_need(line);
        text(F_HEAD, line, x, y, 12, C_CREAM); y += 20;
        float cx = x; cJSON *us = cJSON_GetObjectItem(wv, "units");
        for (int i = 0; i < cJSON_GetArraySize(us); i++) {
            cJSON *u = cJSON_GetArrayItem(us, i);
            #define SAME(a, b) (jnum(a, "id", 0) == jnum(b, "id", 0) && jnum(a, "level", 0) == jnum(b, "level", 0) && !strcmp(jstr(a, "place"), jstr(b, "place")))
            bool dup = false; int count = 0;  // separate refill entries of one unit read as one chip "×N"
            for (int j = 0; j < i && !dup; j++) dup = SAME(cJSON_GetArrayItem(us, j), u);
            if (dup) continue;
            for (int j = i; j < cJSON_GetArraySize(us); j++) if (SAME(cJSON_GetArrayItem(us, j), u)) count += (int)jnum(cJSON_GetArrayItem(us, j), "count", 1);
            #undef SAME
            const char *nm = jlabel(cJSON_GetObjectItem(u, "name")); char chip[160];
            int n = snprintf(chip, sizeof chip, "%s", *nm ? nm : "?");
            if (count > 1) n += snprintf(chip + n, sizeof chip - n, " ×%d", count);
            if (jnum(u, "level", 0) > 0) n += snprintf(chip + n, sizeof chip - n, " Lv%d", (int)jnum(u, "level", 0));
            if (strcmp(jstr(u, "place"), "main")) snprintf(chip + n, sizeof chip - n, " (%s)", jstr(u, "place"));
            ui_need(chip); float tw = twidth(F_BODY, chip, 13);
            if (cx + tw > x + w) { cx = x; y += 18; if (y > bottom) return; }
            if (!*jstr(u, "enemy") && *jstr(u, "cutscene")) {  // no battle prefab left: its appearance survives in a cutscene
                int m = (int)strlen(chip); snprintf(chip + m, sizeof chip - m, "%s", T(" (cutscene art only)", " (연출 그림만)", " (演出の絵のみ)"));
                ui_need(chip); tw = twidth(F_BODY, chip, 13);
            }
            if (*jstr(u, "enemy")) { if (toggle_text(F_BODY, chip, cx, y, 13, false)) { open_entity("enemy", jstr(u, "enemy")); return; } }
            else if (*jstr(u, "cutscene")) { if (toggle_text(F_BODY, chip, cx, y, 13, false)) { open_entity("story", jstr(u, "cutscene")); return; } }
            else text(F_BODY, chip, cx, y, 13, C_DIM);
            cx += tw + 14;
        }
        y += 24;
    }
}

// ── animation explorer: actions grouped, contextual variants, playback (data: preview.anim clips)
static int view_i = 2, grp_i = 0, loop_on = 1, speed_i = 2, advanced, scrubbing;
static char act_key[96], psel[8][2][64];  // psel: chosen value per parameter name (a Form stays across actions)
static int npsel;
static const char *GROUPS[] = {"idle/move", "skills", "defense", "reactions", "extra", "clips"};
static const char *group_title(int g) {
    const char *t[6][3] = {{"IDLE/MOVE", "대기/이동", "待機/移動"}, {"SKILLS", "스킬", "スキル"}, {"DEFENSE", "방어", "防御"},
                           {"REACTIONS", "반응", "リアクション"}, {"EXTRA", "기타", "その他"}, {"CLIPS", "클립", "クリップ"}};
    return T(t[g][0], t[g][1], t[g][2]);
}
static const char *clip_key(cJSON *c) { const char *a = jstr(c, "action"); return *a ? a : jstr(c, "name"); }
static int clip_group(cJSON *c) {
    const char *g = jstr(c, "group");
    if (*g) for (int i = 0; i < 5; i++) if (!strcmp(g, GROUPS[i])) return i;
    const char *n = jstr(c, "name");
    return strstr(n, "_Default") || strstr(n, "_Move") ? 0 : 5;  // raw clips: idle/move, the rest in CLIPS (advanced)
}
static const char *clip_label(cJSON *c) {  // curated or game label, else the internal name
    cJSON *l = cJSON_GetObjectItem(c, "label");
    if (cJSON_IsObject(l)) return jlabel(l);
    const char *a = jstr(c, "action"); if (*a) return a;
    const char *n = jstr(c, "name"), *u = strrchr(n, '_'); return u ? u + 1 : n;
}
static const char *sel_get(const char *name) {
    for (int i = 0; i < npsel; i++) if (!strcmp(psel[i][0], name)) return psel[i][1];
    return NULL;
}
static void sel_set(const char *name, const char *v) {
    int i = 0; while (i < npsel && strcmp(psel[i][0], name)) i++;
    if (i == 8) return;
    if (i == npsel) npsel++;
    snprintf(psel[i][0], 64, "%s", name); snprintf(psel[i][1], 64, "%s", v);
}
static int clip_nframes(cJSON *c, int fps) {  // what an export writes: one frame per 1/fps over the clip (render.times)
    double end = 0; cJSON *f, *ly;
    cJSON_ArrayForEach(f, cJSON_GetObjectItem(c, "frames")) if (jnum(f, "t", 0) > end) end = jnum(f, "t", 0);
    cJSON_ArrayForEach(ly, cJSON_GetObjectItem(c, "layers")) cJSON_ArrayForEach(f, cJSON_GetObjectItem(ly, "frames")) if (jnum(f, "t", 0) > end) end = jnum(f, "t", 0);
    return (int)(end * fps) + 1;
}
static int pick_clip(cJSON *clips) {  // act_key's clip whose choice matches the most selected parameter values; -1 if absent
    int n = cJSON_GetArraySize(clips), best = -1, bs = -1;
    for (int i = 0; i < n; i++) {
        cJSON *c = cJSON_GetArrayItem(clips, i);
        if (strcmp(clip_key(c), act_key)) continue;
        cJSON *ps = cJSON_GetObjectItem(c, "params"), *ch = cJSON_GetObjectItem(c, "choice");
        int sc = 0, k = 0; cJSON *p;
        cJSON_ArrayForEach(p, ps) {
            const char *v = sel_get(jstr(p, "name")); cJSON *cv = cJSON_GetArrayItem(ch, k++);
            sc += v && cJSON_IsString(cv) && !strcmp(v, cv->valuestring);
        }
        if (sc > bs) { bs = sc; best = i; }
    }
    return best;
}

static void inspector(Rectangle R) {
    nine(UI_PANEL, R, .6f, WHITE);
    if (!*A.inspect) { text(F_BODY, T("Pick an identity", "인격을 선택하세요", "人格を選んでください"), R.x + 22, R.y + 22, 15, C_DIM); return; }
    float x = R.x + 22, y = R.y + 20, w = R.width - 44;
    if (strcmp(last_inspect, A.inspect)) { snprintf(last_inspect, sizeof last_inspect, "%s", A.inspect); act_key[0] = 0; anim_t = 0; }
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
        if (cJSON_IsTrue(cJSON_GetObjectItem(kind_obj(), "art_variants"))) {   // this identity's card art: UT1 / UT3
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
            bool assoc = !strcmp(jstr(f, "facet"), "association") || !strcmp(jstr(f, "facet"), "risk") || !strcmp(jstr(f, "facet"), "sin")
                      || !strcmp(jstr(f, "facet"), "abnormality") || !strcmp(jstr(f, "facet"), "class") || !strcmp(jstr(f, "facet"), "mode") || !strcmp(jstr(f, "facet"), "role")
                      || !strcmp(jstr(f, "facet"), "function") || !strcmp(jstr(f, "facet"), "tier") || !strcmp(jstr(f, "facet"), "event");
            if (!assoc && strcmp(jstr(f, "facet"), "trait")) continue;
            const char *l = jlabel(cJSON_GetObjectItem(f, "labels")); float tw = twidth(F_BODY, l, 13);
            if (cx + tw > x + w) { cx = x; cy += 18; }
            text(F_BODY, l, cx, cy, 13, assoc && !strcmp(jstr(f, "source"), "game") ? C_CREAM : C_DIM); cx += tw + 14;  // curated / inferred: dimmer
        }
        y = boss_lines(data, x, cy + 22, w) + 6;
        if (!strcmp(jstr(kind_obj(), "kind"), "encounter")) { encounter_lines(data, x, y, w, R.y + R.height - 40); return; }
        cJSON *apps = cJSON_GetObjectItem(data, "appearances"), *a;
        cJSON_ArrayForEach(a, apps) {  // a cutscene carrying the appearance of units whose battle prefab is gone
            char l[320]; int n = snprintf(l, sizeof l, T("Carries %s (units", "%s 포함 (유닛", "%s を含む (ユニット"), jstr(a, "object")); cJSON *u;
            cJSON_ArrayForEach(u, cJSON_GetObjectItem(a, "units")) if (n < 280) n += snprintf(l + n, sizeof l - n, " %d", u->valueint);
            snprintf(l + n, sizeof l - n, "%s", T("): cutscene art, no battle prefab in this install", "): 연출용 그림, 전투 프리팹 없음", "): 演出用の絵、戦闘プレハブなし"));
            ui_need(l); text_clip(F_BODY, l, x, y, 13, w, C_TEXT); y += 18;
            if (!strcmp(jstr(a, "match"), "id")) {
                snprintf(l, sizeof l, T("matched by id: the units name %s", "ID로 대응: 유닛 데이터는 %s", "IDで対応: ユニットは %s"), jstr(a, "expected"));
                ui_need(l); text_clip(F_BODY, l, x, y, 13, w, C_DIM); y += 18;
            }
        }
        if (!strcmp(jstr(data, "type"), "dialogue")) {  // text first: what survives besides it is said, not implied by blanks
            char l[320]; const char *ep = jstr(data, "episode_name"), *basis = jstr(data, "basis");
            snprintf(l, sizeof l, "%s%s", *ep ? ep : T("No episode in the data", "데이터에 에피소드 없음", "データにエピソードなし"),
                     !strcmp(basis, "family") ? T(" (placed by its id, inferred)", " (ID로 추정 배치)", " (IDから推定)") :
                     !strcmp(basis, "stage") ? T(" (from its stage)", " (스테이지 기준)", " (ステージから)") : "");
            ui_need(l); text(F_BODY, l, x, y, 13, C_TEXT); y += 18;
            int nl = (int)jnum(data, "lines", 0); char langs[32] = ""; cJSON *g;
            cJSON_ArrayForEach(g, cJSON_GetObjectItem(data, "langs")) { strcat(langs, " "); strncat(langs, g->valuestring, 3); }
            snprintf(l, sizeof l, T("%d lines ·%s · %s", "대사 %d줄 ·%s · %s", "セリフ %d行 ·%s · %s"), nl, langs,
                     cJSON_IsTrue(cJSON_GetObjectItem(data, "voiced")) ? T("voiced", "음성 있음", "ボイスあり") : T("no voice in this install", "이 설치본에 음성 없음", "このインストールにボイスなし"));
            ui_need(l); text(F_BODY, l, x, y, 13, C_DIM); y += 18;
            cJSON *miss = cJSON_GetObjectItem(data, "missing_art");
            if (cJSON_GetArraySize(miss)) {
                int n = snprintf(l, sizeof l, "%s", T("No standing art: ", "스탠딩 없음: ", "立ち絵なし: "));
                cJSON_ArrayForEach(g, miss) if (n < (int)sizeof l - 40) n += snprintf(l + n, sizeof l - n, "%s%s", g == miss->child ? "" : ", ", g->valuestring);
                ui_need(l); text_clip(F_BODY, l, x, y, 13, w, C_DIM); y += 18;
            }
            lines_view(x, y + 6, w, R.y + R.height - y - 24);
            return;
        }
    } else y += 98;

    bool has_lines = cJSON_IsTrue(cJSON_GetObjectItem(kind_obj(), "lines"))
                     && strcmp(jstr(kind_obj(), "kind"), "story");  // story: only dialogue has lines, shown in its own view
    if (cJSON_IsFalse(cJSON_GetObjectItem(kind_obj(), "previews")) && has_lines) {  // sound banks: their clips, playable
        lines_view(x, y, w, R.y + R.height - y - 18);
        return;
    }
    if (cJSON_IsFalse(cJSON_GetObjectItem(kind_obj(), "previews"))) {  // sound banks: nothing to look at
        const char *nt = T("Export decodes every clip in this bank to WAV.", "내보내면 이 뱅크의 모든 클립을 WAV로 변환합니다.",
                           "書き出すとこのバンクの全クリップを WAV に変換します。");
        ui_need(nt); text(F_BODY, nt, x, y, 13, C_DIM);
        return;
    }
    // ART · SPRITES · ANIMATION
    const char *views[4] = {T("ART", "아트", "アート"), T("SPRITES", "스프라이트", "スプライト"), T("ANIMATION", "애니메이션", "アニメーション"), T("LINES", "대사", "セリフ")};
    static bool demo_view;  // screenshots: LIMBEX_DEMO_VIEW=0|1|2
    if (A.demo && getenv("LIMBEX_DEMO_VIEW") && !demo_view) { view_i = atoi(getenv("LIMBEX_DEMO_VIEW")); demo_view = true; }
    if (!has_lines && view_i == 3) view_i = 0;
    view_i = choice(x, y, views, has_lines ? 4 : 3, view_i); y += 26;
    if (view_i == 3) { lines_view(x, y, w, R.y + R.height - y - 18); return; }
    cJSON *clips = cJSON_GetObjectItem(A.anim, "clips");
    if (view_i == 0) {  // card art (the UT1/UT3 or awakening/corrosion switch above picks it)
        Rectangle art = {x - 6, y, w + 12, R.y + R.height - y - 18};
        nine(UI_INSET, art, 1, WHITE);
        for (int i = 0; i < A.ncards; i++) if (!strcmp(A.cards[i].key, A.inspect)) {
            Card *c = &A.cards[i]; want_thumb(c); int av = card_art(c->key);
            Texture2D *t = tex_file(c->thumb[av] ? c->thumb[av] : c->thumb[0]);
            if (t) { float k = fminf((art.width - 16) / t->width, (art.height - 16) / t->height);
                     DrawTexturePro(*t, (Rectangle){0, 0, t->width, t->height}, (Rectangle){art.x + (art.width - t->width * k) / 2, art.y + 8, t->width * k, t->height * k}, (Vector2){0}, 0, WHITE); }
        }
        return;
    }
    if (!A.anim) {  // the elapsed time shows a long first build is progressing (selecting another entity moves on)
        static char was[KEYLEN]; static double t0; char l[96];
        if (strcmp(was, A.inspect)) { snprintf(was, sizeof was, "%s", A.inspect); t0 = now_s(); }
        int sec = (int)(now_s() - t0);
        if (sec < 1) snprintf(l, sizeof l, "%s", T("loading animation…", "애니메이션 불러오는 중…", "アニメーション読込中…"));
        else snprintf(l, sizeof l, T("loading animation… %d s", "애니메이션 불러오는 중… %d초", "アニメーション読込中… %d 秒"), sec);
        ui_need(l); text(F_BODY, l, x, y + 6, 13, C_DIM); return;
    }
    int nclips = cJSON_GetArraySize(clips);
    if (!nclips) { text(F_BODY, T("no battle animation", "전투 애니메이션 없음", "戦闘アニメーションなし"), x, y + 6, 13, C_DIM); return; }
    bool present[6] = {0};
    for (int i = 0; i < nclips; i++) present[clip_group(cJSON_GetArrayItem(clips, i))] = true;
    if (!advanced) present[5] = false;
    if (!present[grp_i]) for (grp_i = 0; grp_i < 5 && !present[grp_i]; grp_i++) {}
    float gx = x;  // group row
    for (int g = 0; g < 6; g++) {
        if (!present[g]) continue;
        const char *t = group_title(g); Font f = head_or_body(t);
        if (toggle_text(f, t, gx, y, 12, grp_i == g)) { grp_i = g; act_key[0] = 0; anim_t = 0; }
        gx += twidth(f, t, 12) + 14;
    }
    y += 22;
    if (A.demo && getenv("LIMBEX_DEMO_CLIP") && !act_key[0]) {  // screenshots: an action or clip name
        snprintf(act_key, sizeof act_key, "%s", getenv("LIMBEX_DEMO_CLIP"));
        char sel[256]; snprintf(sel, sizeof sel, "%s", getenv("LIMBEX_DEMO_SEL") ? getenv("LIMBEX_DEMO_SEL") : "");  // name=value,...
        for (char *t = strtok(sel, ","); t; t = strtok(NULL, ",")) { char *eq = strchr(t, '='); if (eq) { *eq = 0; sel_set(t, eq + 1); } }
        for (int i = 0; i < nclips; i++) if (!strcmp(clip_key(cJSON_GetArrayItem(clips, i)), act_key)) grp_i = clip_group(cJSON_GetArrayItem(clips, i));
    }
    float ax = x;  // action chips of the group (unique keys, in the backend's order)
    char shown[48][96]; int nshown = 0, any = 0;
    for (int i = 0; i < nclips && nshown < 48; i++) {
        cJSON *c = cJSON_GetArrayItem(clips, i);
        if (clip_group(c) != grp_i) continue;
        const char *k = clip_key(c); bool dup = false;
        for (int q = 0; q < nshown; q++) if (!strcmp(shown[q], k)) dup = true;
        if (dup) continue;
        snprintf(shown[nshown++], 96, "%s", k);
        if (!act_key[0] || (!any && pick_clip(clips) >= 0 && clip_group(cJSON_GetArrayItem(clips, pick_clip(clips))) != grp_i)) snprintf(act_key, sizeof act_key, "%s", k);
        any = 1;
        const char *l = clip_label(c); ui_need(l);
        float tw = twidth(F_BODY, l, 13);
        if (ax + tw > x + w) { ax = x; y += 18; }
        if (toggle_text(F_BODY, l, ax, y, 13, !strcmp(act_key, k))) { snprintf(act_key, sizeof act_key, "%s", k); anim_t = 0; }
        ax += tw + 14;
    }
    y += 22;
    int ci = pick_clip(clips);
    if (ci < 0) return;
    cJSON *cl = cJSON_GetArrayItem(clips, ci), *ps = cJSON_GetObjectItem(cl, "params"), *p;
    int pk = 0;
    cJSON_ArrayForEach(p, ps) {  // one row per parameter (curated labels, internal names otherwise)
        cJSON *vals = cJSON_GetObjectItem(p, "values"), *labs = cJSON_GetObjectItem(p, "labels"), *v;
        cJSON *cv = cJSON_GetArrayItem(cJSON_GetObjectItem(cl, "choice"), pk++);
        const char *cur = cJSON_IsString(cv) ? cv->valuestring : "", *pn = jstr(p, "name");
        if (cJSON_GetArraySize(vals) < 2) continue;
        bool generic = !strcmp(pn, "set") || !strcmp(pn, "#") || !strcmp(pn, "branch");
        const char *pl = cJSON_IsObject(cJSON_GetObjectItem(p, "label")) ? jlabel(cJSON_GetObjectItem(p, "label"))
                       : generic ? T("Variant", "변형", "バリエーション") : !strcmp(pn, "state") ? T("State", "상태", "状態") : !strcmp(pn, "expression") ? T("Expression", "표정", "表情") : !strcmp(pn, "form") ? (!strcmp(jstr(kind_obj(), "kind"), "enemy") ? T("Phase / form", "페이즈 / 형태", "フェーズ / 形態") : T("Form", "형태", "形態")) : pn;
        // how sure the choice is: curated as inferred, or alternatives only by guess (unknown names)
        const char *conf = !strcmp(jstr(p, "confidence"), "inferred") ? T(" (inferred)", " (추정)", " (推定)")
                         : (!*jstr(p, "confidence") && !strcmp(jstr(p, "basis"), "unknown")) ? T(" (unconfirmed)", " (미확인)", " (未確認)") : "";
        char plb[96]; snprintf(plb, sizeof plb, "%s%s", pl, conf); pl = plb;
        ui_need(pl); text(F_BODY, pl, x, y + 1, 12, C_DIM);
        float vx0 = x + twidth(F_BODY, pl, 12) + 12, vx = vx0;  // values wrap like the action chips
        cJSON_ArrayForEach(v, vals) {
            cJSON *l = cJSON_GetObjectItem(labs, v->valuestring), *mu;
            const char *lab = cJSON_IsObject(l) ? jlabel(l) : v->valuestring;
            bool muted = false;
            cJSON_ArrayForEach(mu, cJSON_GetObjectItem(p, "muted")) if (cJSON_IsString(mu) && !strcmp(mu->valuestring, v->valuestring)) muted = true;
            char mlab[128];
            if (muted) { snprintf(mlab, sizeof mlab, "%s%s", lab, T(" (muted)", " (음소거)", " (ミュート)")); lab = mlab; }  // authored muted: maybe unused
            ui_need(lab);
            Font vf = head_or_body(lab); float tw = twidth(vf, lab, 13);
            if (vx + tw > x + w) { vx = vx0; y += 20; }
            bool on = !strcmp(cur, v->valuestring);
            if (toggle_text(vf, lab, vx, y, 13, on) && !on) { sel_set(pn, v->valuestring); anim_t = 0; }
            vx += tw + 14;
        }
        y += 22;
    }
    {  // Part: All | each part a layer names (frame-object motions with a part map): inspect one part alone
        char ids[16][24]; int nids = 0; cJSON *ly;
        cJSON_ArrayForEach(ly, cJSON_GetObjectItem(cl, "layers")) {
            if (!cJSON_IsNumber(cJSON_GetObjectItem(ly, "part"))) continue;
            char pid[24]; snprintf(pid, sizeof pid, "%d", (int)jnum(ly, "part", 0)); bool dup = false;
            for (int q = 0; q < nids; q++) if (!strcmp(ids[q], pid)) dup = true;
            if (!dup && nids < 16) snprintf(ids[nids++], 24, "%s", pid);
        }
        if (nids > 1) {
            const char *pl = T("Part", "부위", "部位"); ui_need(pl); text(F_BODY, pl, x, y + 1, 12, C_DIM);
            float vx = x + twidth(F_BODY, pl, 12) + 12; const char *cur = sel_get("part"); if (!cur) cur = "All";
            for (int q = -1; q < nids; q++) {
                const char *v = q < 0 ? "All" : ids[q], *lab = q < 0 ? T("All", "전체", "全体") : v;
                if (q >= 0 && *jstr(cJSON_GetObjectItem(A.anim, "part_labels"), v)) lab = jstr(cJSON_GetObjectItem(A.anim, "part_labels"), v);
                ui_need(lab); float tw = twidth(F_BODY, lab, 13);
                if (vx + tw > x + w) { vx = x + 40; y += 20; }
                if (toggle_text(F_BODY, lab, vx, y, 13, !strcmp(cur, v))) sel_set("part", v);
                vx += tw + 14;
            }
            y += 22;
        }
    }
    if (pk) y += 2;
    if (*jstr(cl, "action")) {  // export what's on screen, or every variant of this action; sizes said up front
        int fps = (int)jnum(cJSON_GetObjectItem(A.opts, "animation"), "fps", 30), na = 0, fa = 0, f1 = clip_nframes(cl, fps);
        for (int i = 0; i < nclips; i++) {
            cJSON *c = cJSON_GetArrayItem(clips, i);
            if (!strcmp(clip_key(c), act_key) && *jstr(c, "action")) { na++; fa += clip_nframes(c, fps); }
        }
        char b1[96], b2[96];
        snprintf(b1, sizeof b1, T("EXPORT THIS · %d frames", "현재 설정 내보내기 · %d프레임", "これを書き出し · %dフレーム"), f1);
        snprintf(b2, sizeof b2, T("EXPORT ACTION · %d animations · %d frames", "행동 전체 · %d개 · %d프레임", "行動すべて · %d件 · %dフレーム"), na, fa);
        ui_need(b1); ui_need(b2);
        float bx = x;
        if (toggle_text(F_BODY, b1, bx, y, 12, false) && !*A.job) {
            cJSON *an = cJSON_CreateObject(), *acts = cJSON_AddArrayToObject(an, "actions"), *ch = cJSON_AddObjectToObject(an, "choice");
            cJSON_AddItemToArray(acts, cJSON_CreateString(act_key));
            cJSON *pp; int k = 0;
            cJSON_ArrayForEach(pp, ps) {
                cJSON *cv = cJSON_GetArrayItem(cJSON_GetObjectItem(cl, "choice"), k++);
                if (cJSON_IsString(cv)) cJSON_AddStringToObject(ch, jstr(pp, "name"), cv->valuestring);
            }
            start_anim_export(jstr(kind_obj(), "kind"), A.inspect, an);
        }
        bx += twidth(F_BODY, b1, 12) + 22;
        if (na > 1) {
            Color warn = fa > 3000 ? C_ROSE : C_DIM;  // thousands of frames: said before anything is written
            if (toggle_text(F_BODY, b2, bx, y, 12, false) && !*A.job) {
                cJSON *an = cJSON_CreateObject(), *acts = cJSON_AddArrayToObject(an, "actions");
                cJSON_AddItemToArray(acts, cJSON_CreateString(act_key));
                start_anim_export(jstr(kind_obj(), "kind"), A.inspect, an);
            }
            if (fa > 3000) DrawRectangle(bx, y + 16, twidth(F_BODY, b2, 12), 1, warn);
        }
        y += 22;
    }
    Rectangle stg = {x - 6, y, w + 12, R.y + R.height - y - 18};
    nine(UI_INSET, stg, 1, WHITE);
    cJSON *fr = cJSON_GetObjectItem(cl, "frames");
    if (view_i == 1) {  // the raw sprites this action shows: body frames and its layers, each once
        const char *seen[96]; int ns = 0;
        cJSON *f2; cJSON_ArrayForEach(f2, fr) {
            const char *fl = jstr(f2, "file"); bool dup = !*fl;
            for (int q = 0; q < ns && !dup; q++) dup = !strcmp(seen[q], fl);
            if (!dup && ns < 96) seen[ns++] = fl;
        }
        cJSON *ly; cJSON_ArrayForEach(ly, cJSON_GetObjectItem(cl, "layers")) cJSON_ArrayForEach(f2, cJSON_GetObjectItem(ly, "frames")) {
            const char *fl = jstr(f2, "file"); bool dup = !*fl;
            for (int q = 0; q < ns && !dup; q++) dup = !strcmp(seen[q], fl);
            if (!dup && ns < 96) seen[ns++] = fl;
        }
        int cols = 4; float cw = (stg.width - 16) / cols, chh = cw;
        ui_scissor(stg.x + 2, stg.y + 2, stg.width - 4, stg.height - 4);
        for (int q = 0; q < ns; q++) {
            Rectangle cell = {stg.x + 8 + (q % cols) * cw, stg.y + 8 + (q / cols) * chh, cw - 6, chh - 6};
            DrawRectangleRec(cell, (Color){0, 0, 0, 90});
            Texture2D *t = tex_file(seen[q]);
            if (t) { float k = fminf(cell.width / t->width, cell.height / t->height);
                     DrawTexturePro(*t, (Rectangle){0, 0, t->width, t->height}, (Rectangle){cell.x + (cell.width - t->width * k) / 2, cell.y + (cell.height - t->height * k) / 2, t->width * k, t->height * k}, (Vector2){0}, 0, WHITE); }
        }
        EndScissorMode();
        char cnt[48]; snprintf(cnt, sizeof cnt, T("%d sprites", "스프라이트 %d개", "スプライト %d枚"), ns); ui_need(cnt);
        text(F_BODY, cnt, stg.x + 10, stg.y + stg.height - 22, 11, C_DIM);
        return;
    }
    int nf = cJSON_GetArraySize(fr);
    if (!nf) return;
    float dur = jnum(cJSON_GetArrayItem(fr, nf - 1), "t", 0) + 0.15f;
    const float speeds[4] = {0.25f, 0.5f, 1, 2};
    if (playing && !scrubbing) {
        anim_t += GetFrameTime() * speeds[speed_i];
        if (anim_t >= dur) anim_t = loop_on ? fmodf(anim_t, dur) : (playing = 0, dur - 0.001f);
    }
    int k = 0; float up = 1, down = 0, left = 1, right = 1;  // the clip's extent around its pivot (feet)
    for (int q = 0; q < nf; q++) {
        cJSON *f = cJSON_GetArrayItem(fr, q);
        if (jnum(f, "t", 0) <= anim_t) k = q;
        float px = jnum(f, "px", 0), py = jnum(f, "py", 0), fw = jnum(f, "w", 0), fh = jnum(f, "h", 0);
        if (fw > 0) { up = fmaxf(up, py); down = fmaxf(down, fh - py); left = fmaxf(left, px); right = fmaxf(right, fw - px); }
        tex_file(jstr(f, "file"));  // warm the whole clip
    }
    const char *iso = sel_get("part");  // part isolation: only that part's renderers
    bool bodiless = true; for (int q = 0; q < nf; q++) if (*jstr(cJSON_GetArrayItem(fr, q), "file")) bodiless = false;
    if (bodiless) {  // frame-object motions: everything is a placed layer, so frame the layers
        cJSON *ly; cJSON_ArrayForEach(ly, cJSON_GetObjectItem(cl, "layers")) { cJSON *g;
            cJSON_ArrayForEach(g, cJSON_GetObjectItem(ly, "frames")) {
                if (!cJSON_IsTrue(cJSON_GetObjectItem(g, "on")) || jnum(g, "w", 0) <= 0) continue;
                float ax = fabsf(jnum(g, "sx", 1)), ay = fabsf(jnum(g, "sy", 1)), dx = jnum(g, "dx", 0), dy = jnum(g, "dy", 0);
                float px = jnum(g, "px", 0), py = jnum(g, "py", 0), w = jnum(g, "w", 0), h = jnum(g, "h", 0);
                left = fmaxf(left, px * ax - dx); right = fmaxf(right, dx + (w - px) * ax);
                up = fmaxf(up, dy + py * ay); down = fmaxf(down, (h - py) * ay - dy);
                tex_file(jstr(g, "file"));
            }
        }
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
            if (*jstr(ly, "role") && strcmp(jstr(ly, "role"), "unit")) continue;  // backdrop map / camera overlays: not the character
            if (iso && strcmp(iso, "All")) { char pid[24]; snprintf(pid, sizeof pid, "%d", (int)jnum(ly, "part", 0)); if (strcmp(pid, iso)) continue; }
            cJSON *lf = cJSON_GetObjectItem(ly, "frames"), *g = NULL, *q;
            cJSON_ArrayForEach(q, lf) { if (jnum(q, "t", 0) <= anim_t) g = q; else break; }
            if (g && cJSON_IsTrue(cJSON_GetObjectItem(g, "on")))
                draw_sprite(g, mid, base, sc, jnum(g, "dx", 0), jnum(g, "dy", 0), jnum(g, "sx", 1), jnum(g, "sy", 1));
        }
    }
    EndScissorMode();
    float ny = stg.y + stg.height - 28, bx = stg.x + 10;  // ▶/❚❚ · loop · speed · scrubber · time
    Rectangle pb = {bx, ny - 2, 18, 18};
    if (playing) { DrawRectangle(pb.x + 4, pb.y + 3, 4, 12, hit(pb) ? C_ORANGE : C_CREAM); DrawRectangle(pb.x + 11, pb.y + 3, 4, 12, hit(pb) ? C_ORANGE : C_CREAM); }
    else DrawTriangle((Vector2){pb.x + 4, pb.y + 2}, (Vector2){pb.x + 4, pb.y + 16}, (Vector2){pb.x + 16, pb.y + 9}, hit(pb) ? C_ORANGE : C_CREAM);
    if (clicked(pb) || (IsKeyPressed(KEY_SPACE) && !A.search_edit && !A.popup)) { playing = !playing; if (playing && anim_t >= dur - 0.01f) anim_t = 0; }
    bx += 26;
    const char *lp = T("LOOP", "반복", "ループ"); Font lf = head_or_body(lp);
    if (toggle_text(lf, lp, bx, ny, 11, loop_on)) loop_on = !loop_on;
    bx += twidth(lf, lp, 11) + 10;
    const char *sp[4] = {".25", ".5", "1x", "2x"};
    speed_i = choice(bx, ny, sp, 4, speed_i);
    for (int i = 0; i < 4; i++) bx += twidth(head_or_body(sp[i]), sp[i], 14) + 18;
    char tm[32]; snprintf(tm, sizeof tm, "%.2f / %.2f", fminf(anim_t, dur), dur);
    float tmw = twidth(F_BODY, tm, 11), ix = stg.x + stg.width - 24;
    const char *inf = advanced ? "i*" : "i";  // internal names
    if (toggle_text(F_HEAD, inf, ix, ny, 12, advanced)) advanced = !advanced;
    Rectangle sb = {bx, ny + 6, ix - tmw - 14 - bx, 5};
    DrawRectangleRec(sb, (Color){0, 0, 0, 150});
    DrawRectangle(sb.x, sb.y, sb.width * fminf(anim_t / dur, 1), sb.height, C_CRIMSON);
    DrawCircle(sb.x + sb.width * fminf(anim_t / dur, 1), sb.y + 2, 5, C_CREAM);
    Rectangle sbh = {sb.x - 4, sb.y - 8, sb.width + 8, 21};
    if (IsMouseButtonPressed(MOUSE_BUTTON_LEFT) && hit(sbh)) scrubbing = 1;
    if (!IsMouseButtonDown(MOUSE_BUTTON_LEFT)) scrubbing = 0;
    if (scrubbing) anim_t = fmaxf(0, fminf((GetMousePosition().x - sb.x) / sb.width, 1)) * (dur - 0.001f);
    text(F_BODY, tm, ix - tmw - 8, ny + 1, 11, C_DIM);
    if (advanced) {  // internal identifiers: clip / action, variant, timelines
        char in[256]; snprintf(in, sizeof in, "%s%s%s  ·  %s", jstr(cl, "name"), *jstr(cl, "variant") ? " · group " : "", jstr(cl, "variant"),
                               cJSON_GetArraySize(cJSON_GetObjectItem(cl, "timelines")) ? cJSON_GetArrayItem(cJSON_GetObjectItem(cl, "timelines"), 0)->valuestring : "clip");
        ui_need(in); text_clip(F_BODY, in, stg.x + 10, ny - 18, 11, stg.width - 20, C_DIM);
    }
    if (clicked((Rectangle){stg.x, stg.y, stg.width, stg.height - 40})) playing = !playing;
    if (!playing) text(F_BODY, T("paused", "일시정지", "一時停止"), stg.x + 12, stg.y + 10, 12, C_DIM);
    float ey = stg.y + 28; cJSON *ef;  // skill timelines: the effects switched on right now (particles aren't drawn yet)
    if (cJSON_GetArraySize(cJSON_GetObjectItem(cl, "effects"))) {  // never pass this off as the complete animation
        const char *nt = T("Effects not drawn: sprites only", "이펙트 미표시: 스프라이트만", "エフェクト未描画: スプライトのみ");
        ui_need(nt); text(F_BODY, nt, stg.x + stg.width - 12 - twidth(F_BODY, nt, 11), stg.y + 10, 11, C_DIM);
    }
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
        const char *what = !strcmp(A.stage, "memory") ? T("Waiting for memory", "메모리 대기 중", "メモリ待ち") :
                           strcmp(A.job_kind, "export") ? T("Downloading", "다운로드 중", "ダウンロード中") :
                           !strcmp(A.stage, "plan") ? T("Preparing", "준비 중", "準備中") :
                           !strcmp(A.stage, "place") ? T("Writing files", "파일 쓰는 중", "ファイル書込中") : T("Exporting", "내보내는 중", "書き出し中");
        char pr[128]; snprintf(pr, sizeof pr, A.total > 0 ? "%s  %.0f / %.0f" : "%s…", what, A.done, A.total);
        text(F_BODY, pr, ex, by + 4, 14, !strcmp(A.stage, "memory") ? C_ROSE : C_TEXT);
        if (!strcmp(A.stage, "memory") && *A.stage_note) { ui_need(A.stage_note); text_clip(F_BODY, A.stage_note, ex, by + 34, 11, btn.x - ex - 24, C_DIM); }
        Rectangle bar = {ex, by + 26, btn.x - ex - 24, 4};
        DrawRectangleRec(bar, C_LINE);
        if (A.total > 0) DrawRectangle(bar.x, bar.y, bar.width * fminf(1, A.done / A.total), bar.height, C_CRIMSON);
        if (button(btn, T("CANCEL", "취소", "キャンセル"), true, false)) {
            cJSON *p = cJSON_CreateObject(); cJSON_AddStringToObject(p, "job", A.job);
            call("job.cancel", p, NULL, NULL);
        }
        return;
    }
    // contents wrap onto a second row instead of running under the folder / archive controls
    float ex0 = ex, limit = btn.x - 44 - 330, row_y = by - 6, widest = ex;
    cJSON *c; int nct = cJSON_GetArraySize(cJSON_GetObjectItem(kind_obj(), "contents"));
    float total = 0; cJSON_ArrayForEach(c, cJSON_GetObjectItem(kind_obj(), "contents")) total += twidth(F_BODY, jlabel(cJSON_GetObjectItem(c, "label")), 14) + 38;
    if (ex0 + total <= limit || nct < 2) row_y = by + 3;  // one row fits: keep it centred as before
    cJSON_ArrayForEach(c, cJSON_GetObjectItem(kind_obj(), "contents")) {
        const char *n = jstr(c, "name"), *l = jlabel(cJSON_GetObjectItem(c, "label"));
        float w = twidth(F_BODY, l, 14) + 38;
        if (ex + w > limit && ex > ex0) { ex = ex0; row_y += 20; }
        bool on = content_on(n);
        if (checkbox(ex, row_y, l, &on)) content_set(n, on);
        ex += w; if (ex > widest) widest = ex;
    }
    ex = widest + 6;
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

float main_scroll_get(void) { return scroll_y; }
void main_scroll_set(float y) { scroll_y = y; }
void main_scroll_by(float dy) { scroll_y += dy; if (scroll_y < 0) scroll_y = 0; }
void screen_main(void) {
    int W = ui_w(), H = ui_h();
    const float TOP = 92, RIGHTW = 420, BOT = 64, PAD = 14;
    if (!A.kinds) { text(F_BODY, T("Loading…", "불러오는 중…", "読込中…"), PAD, PAD, 16, C_DIM); return; }
    Rectangle grid = {PAD, TOP, W - RIGHTW - PAD * 2, H - TOP - BOT - PAD};
    if (!jnum(kind_obj(), "count", 0) && *jstr(kind_obj(), "state")) {  // a first launch: this category is still being built
        header(W, PAD);
        const char *st = jstr(kind_obj(), "state"); char l[200];
        cJSON *wf = cJSON_GetObjectItem(kind_obj(), "waiting_for");
        if (!strcmp(st, "building")) snprintf(l, sizeof l, "%s", T("Building this category… it opens as soon as it's ready.", "이 분류를 만드는 중… 준비되면 바로 열립니다.", "このカテゴリを作成中… できしだい開きます。"));
        else if (cJSON_GetArraySize(wf)) snprintf(l, sizeof l, T("Waiting for %s, which this category reads; it's next.", "이 분류가 읽는 %s 대기 중, 다음 순서입니다.", "このカテゴリが読む %s を待機中、次に作成します。"), jlabel(cJSON_GetArrayItem(wf, 0)));
        else snprintf(l, sizeof l, "%s", T("Queued: it's built next, now that you opened it.", "대기 중: 열었으니 다음에 만듭니다.", "待機中: 開いたので次に作成します。"));
        ui_need(l); text(F_BODY, l, grid.x + 8, grid.y + 20, 15, C_DIM);
        return;
    }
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
    if (!query_pending() && scroll_y > total - grid.height) scroll_y = total - grid.height;  // a restored tab's cards may still be on their way
    if (scroll_y < 0) scroll_y = 0;
    ui_scissor(grid.x, grid.y, grid.width, grid.height);
    // thumbnails: visible cards first, then a bounded prefetch ahead of the scroll (a screen) and a row behind; the
    // backend drops queued ones the window stops wanting (preview.focus)
    static float last_scroll; static int dir = 1;
    if (scroll_y > last_scroll + 0.5f) dir = 1; else if (scroll_y < last_scroll - 0.5f) dir = -1;
    last_scroll = scroll_y;
    {
        float y0 = grid.y - scroll_y, ahead = grid.height, behind = CH + GAP;
        for (int pass = 0; pass < 2; pass++) {
            float yv = y0;
            for (int r = 0; r < ngrows; r++) {
                GRow *g = &grows[r]; float h = g->header ? HH : CH + GAP;
                bool vis = yv + h >= grid.y && yv <= grid.y + grid.height;
                bool pre = !vis && (dir > 0 ? (yv > grid.y && yv <= grid.y + grid.height + ahead) || (yv + h < grid.y && yv + h >= grid.y - behind)
                                            : (yv + h < grid.y && yv + h >= grid.y - ahead) || (yv > grid.y + grid.height && yv <= grid.y + grid.height + behind));
                if (!g->header && (pass == 0 ? vis : pre)) for (int c = 0; c < g->n; c++) want_thumb_ex(&A.cards[order[g->first + c]], pass == 1);
                yv += h;
            }
        }
        static unsigned sent_hash; static double sent_t;  // tell the backend what's wanted now, when it changes
        unsigned hsh = 2166136261u; int nk = 0; cJSON *keys = cJSON_CreateArray(); float yv = y0;
        for (int r = 0; r < ngrows; r++) {
            GRow *g = &grows[r]; float h = g->header ? HH : CH + GAP;
            if (!g->header && yv + h >= grid.y - (dir < 0 ? ahead : behind) && yv <= grid.y + grid.height + (dir > 0 ? ahead : behind))
                for (int c = 0; c < g->n; c++) {
                    Card *cd = &A.cards[order[g->first + c]]; cJSON *pair = cJSON_CreateArray();
                    cJSON_AddItemToArray(pair, cJSON_CreateString(cd->key)); cJSON_AddItemToArray(pair, cJSON_CreateString(card_art(cd->key) ? "ut3" : "ut1"));
                    cJSON_AddItemToArray(keys, pair); nk++;
                    for (const char *q = cd->key; *q; q++) hsh = (hsh ^ (unsigned char)*q) * 16777619u;
                }
            yv += h;
        }
        if (hsh != sent_hash && now_s() - sent_t > 0.25 && nk) {
            cJSON *p = cJSON_CreateObject(); cJSON_AddStringToObject(p, "kind", jstr(kind_obj(), "kind")); cJSON_AddItemToObject(p, "keys", keys);
            call("preview.focus", p, NULL, NULL); sent_hash = hsh; sent_t = now_s();
        } else cJSON_Delete(keys);
    }
    float yy = grid.y - scroll_y;
    for (int r = 0; r < ngrows; r++) {
        GRow *g = &grows[r]; float h = g->header ? HH : CH + GAP;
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
            else if (cJSON_IsNumber(cJSON_GetObjectItem(cd->o, "rank"))) {  // identities only
                int rank = (int)jnum(cd->o, "rank", 1);
                char rk[4] = "000"; rk[rank < 1 ? 1 : rank > 3 ? 3 : rank] = 0;  // rarity the way the game writes it
                text(F_HEAD, rk, art.x + 5, art.y + 4, 14, rank >= 3 ? C_ORANGE : C_CREAM);
            }
            char su[48]; upper(su, facet_label(facet_name(0), first_val(cd->o, facet_name(0))), 48);
            int nvals = cJSON_GetArraySize(cJSON_GetObjectItem(cJSON_GetObjectItem(cd->o, "facets"), facet_name(0)));
            if (nvals > 1) { size_t l = strlen(su); snprintf(su + l, sizeof su - l, " +%d", nvals - 1); }  // more modes than the first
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
