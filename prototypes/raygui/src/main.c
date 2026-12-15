// limbex raylib + raygui prototype — "retro dev tool" direction. Throwaway: reads the private data pack, exports nothing.
#define RAYGUI_IMPLEMENTATION
#include "raylib.h"
#include "raygui.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>

// ── palette
#define C_BG     (Color){ 22, 26, 34, 255 }
#define C_PANEL  (Color){ 28, 33, 43, 255 }
#define C_RAISED (Color){ 36, 42, 54, 255 }
#define C_LINE   (Color){ 58, 66, 82, 255 }
#define C_TEXT   (Color){ 196, 204, 214, 255 }
#define C_DIM    (Color){ 112, 122, 140, 255 }
#define C_TEAL   (Color){ 86, 196, 170, 255 }
#define C_TEALD  (Color){ 32, 70, 64, 255 }
#define C_AMBER  (Color){ 226, 170, 84, 255 }

// ── data
typedef struct { char *id, *sinner, *sinner_kr, *title, *title_kr, *assoc, *keywords, *thumb; int nn, rank, season, poses, icons, portraits, fx, spine, other; bool sel; } Ident;
typedef struct { int ident; char *kind, *name, *thumb; int w, h; } Asset;
typedef struct { float t, px, py, w, h; char *sprite; } Frame;
typedef struct { int ident; char *name; int first, count; } Clip;
typedef struct { char *name, *kind, *container, *bundle; } Row;
typedef struct { char *key, *en, *kr; } Label;

static Ident *ids; static int nids;
static Asset *assets; static int nassets;
static Frame *frames; static int nframes;
static Clip *clips; static int nclips;
static Row *rows; static int nrows;
static Label *labels; static int nlabels;
static char pack[512];

static char *slurp(const char *rel, long *len) {
    char p[1024]; snprintf(p, sizeof p, "%s/%s", pack, rel);
    FILE *f = fopen(p, "rb"); if (!f) { fprintf(stderr, "missing %s\n", p); exit(1); }
    fseek(f, 0, SEEK_END); *len = ftell(f); fseek(f, 0, SEEK_SET);
    char *b = malloc(*len + 1); fread(b, 1, *len, f); b[*len] = 0; fclose(f); return b;
}
// split a TSV buffer in place; calls fn(fields, n) per line
static void tsv(const char *rel, void (*fn)(char **, int)) {
    long len; char *b = slurp(rel, &len), *line = b;
    char *f[32];
    while (line && *line) {
        char *nl = strchr(line, '\n'); if (nl) *nl = 0;
        int n = 0; char *p = line; f[n++] = p;
        while ((p = strchr(p, '\t')) && n < 32) { *p++ = 0; f[n++] = p; }
        fn(f, n);
        line = nl ? nl + 1 : NULL;
    }
}
static int cap_i, cap_a, cap_f, cap_r, cap_l;
#define GROW(arr, n, cap) if (n >= cap) { cap = cap ? cap * 2 : 1024; arr = realloc(arr, cap * sizeof *arr); }
static int find_ident(const char *id) { for (int i = 0; i < nids; i++) if (!strcmp(ids[i].id, id)) return i; return -1; }
static void on_ident(char **f, int n) {
    if (n < 18 || !strcmp(f[0], "id")) return; GROW(ids, nids, cap_i);
    ids[nids++] = (Ident){ f[0], f[2], f[3], f[4], f[5], f[8], f[9], f[17], atoi(f[1]), atoi(f[6]), *f[7] ? atoi(f[7]) : -1,
        atoi(f[11]), atoi(f[12]), atoi(f[13]), atoi(f[14]), atoi(f[15]), atoi(f[16]), false };
}
static void on_asset(char **f, int n) { if (n < 8) return; GROW(assets, nassets, cap_a); assets[nassets++] = (Asset){ find_ident(f[0]), f[1], f[2], f[4], atoi(f[5]), atoi(f[6]) }; }
static void on_frame(char **f, int n) {
    if (n < 8 || !*f[3]) return; GROW(frames, nframes, cap_f);
    frames[nframes] = (Frame){ atof(f[2]), atof(f[4]), atof(f[5]), atof(f[6]), atof(f[7]), f[3] };
    if (!nclips || strcmp(clips[nclips - 1].name, f[1]) || strcmp(ids[clips[nclips - 1].ident].id, f[0])) {
        clips = realloc(clips, (nclips + 1) * sizeof *clips); clips[nclips++] = (Clip){ find_ident(f[0]), f[1], nframes, 0 };
    }
    clips[nclips - 1].count++; nframes++;
}
static void on_row(char **f, int n) { if (n < 5) return; GROW(rows, nrows, cap_r); rows[nrows++] = (Row){ f[0], f[1], f[2], f[3] }; }
static void on_label(char **f, int n) { if (n < 3) return; GROW(labels, nlabels, cap_l); labels[nlabels++] = (Label){ f[0], f[1], f[2] }; }
static bool kr;
static const char *label(const char *key) {
    for (int i = 0; i < nlabels; i++) if (!strcmp(labels[i].key, key)) return kr && *labels[i].kr ? labels[i].kr : labels[i].en;
    return key;
}
static const char *season_name(int s) {
    static char b[32];
    if (s < 0) return "unknown"; if (s == 0) return "Base"; if (s == 8000) return "Collab";
    if (s > 9100) snprintf(b, sizeof b, "Walpurgis %d", s - 9100); else snprintf(b, sizeof b, "Season %d", s);
    return b;
}

// ── texture cache (path -> texture), loads spread over frames
typedef struct { char *key; Texture2D tex; bool ok; } TexSlot;
#define TSLOTS 65536
static TexSlot tslots[TSLOTS]; static int loads;
static unsigned hash(const char *s) { unsigned h = 2166136261u; while (*s) h = (h ^ (unsigned char)*s++) * 16777619u; return h; }
static Texture2D *tex(const char *rel) {
    if (!rel || !*rel) return NULL;
    unsigned h = hash(rel) & (TSLOTS - 1);
    while (tslots[h].key) { if (!strcmp(tslots[h].key, rel)) return tslots[h].ok ? &tslots[h].tex : NULL; h = (h + 1) & (TSLOTS - 1); }
    if (loads > 40) return NULL;
    loads++;
    char p[1024]; snprintf(p, sizeof p, "%s/%s", pack, rel);
    tslots[h].key = strdup(rel);
    tslots[h].tex = LoadTexture(p); tslots[h].ok = tslots[h].tex.id != 0;
    if (tslots[h].ok) SetTextureFilter(tslots[h].tex, TEXTURE_FILTER_BILINEAR);
    return tslots[h].ok ? &tslots[h].tex : NULL;
}
static void draw_fit(Texture2D *t, Rectangle r) {
    if (!t) return;
    float k = fminf(r.width / t->width, r.height / t->height);
    Rectangle d = { r.x + (r.width - t->width * k) / 2, r.y + (r.height - t->height * k) / 2, t->width * k, t->height * k };
    DrawTexturePro(*t, (Rectangle){ 0, 0, t->width, t->height }, d, (Vector2){ 0 }, 0, WHITE);
}

// ── fonts: bake every codepoint the data uses (raylib has no glyph fallback)
static Font font;
static void add_cps(int **cps, int *n, int *cap, const char *s) {
    int len = (int)strlen(s), i = 0;
    while (i < len) {
        int sz; int cp = GetCodepointNext(s + i, &sz); i += sz;
        bool seen = false; for (int k = 0; k < *n; k++) if ((*cps)[k] == cp) { seen = true; break; }
        if (!seen) { if (*n >= *cap) { *cap *= 2; *cps = realloc(*cps, *cap * sizeof(int)); } (*cps)[(*n)++] = cp; }
    }
}
static void load_font(void) {
    int cap = 4096, n = 0; int *cps = malloc(cap * sizeof(int));
    for (int c = 32; c < 127; c++) cps[n++] = c;
    add_cps(&cps, &n, &cap, "·…↑↓←→●○▶❚■□×≈—–‘’“”ōūéÖöü한국어이름필터");
    for (int i = 0; i < nids; i++) { add_cps(&cps, &n, &cap, ids[i].sinner_kr); add_cps(&cps, &n, &cap, ids[i].title_kr); add_cps(&cps, &n, &cap, ids[i].title); }
    for (int i = 0; i < nlabels; i++) { add_cps(&cps, &n, &cap, labels[i].kr); add_cps(&cps, &n, &cap, labels[i].en); }
    char p[1024]; snprintf(p, sizeof p, "%s/fonts/NanumGothicCoding.ttf", pack);
    font = LoadFontEx(p, 26, cps, n);   // baked at 2x, drawn at 13px: crisp without a blurry atlas
    SetTextureFilter(font.texture, TEXTURE_FILTER_BILINEAR);
    TraceLog(LOG_INFO, "font: %d glyphs", n);
    free(cps);
}
static void text(const char *s, float x, float y, float size, Color c) { DrawTextEx(font, s, (Vector2){ (int)x, (int)y }, size, 0, c); }
static float twidth(const char *s, float size) { return MeasureTextEx(font, s, size, 0).x; }
static void text_clip(const char *s, float x, float y, float size, float maxw, Color c) {
    char b[256]; snprintf(b, sizeof b, "%s", s);
    if (twidth(b, size) > maxw) { int l = (int)strlen(b); while (l > 0 && twidth(b, size) > maxw - 8) { do { l--; } while (l > 0 && (b[l] & 0xC0) == 0x80); b[l] = 0; } strcat(b, "…"); }
    text(b, x, y, size, c);
}

// ── state
static int tab, group, view, cursor, anchor = -1, inspect = -1, clip_i, playing = 1;
static float anim_t, scroll_y, list_scroll, all_scroll, insp_scroll; static float scrub = -1;
static char search[128], all_q[128]; static bool search_edit, all_edit;
static bool f_sinner[13], f_season[10000]; static char f_fac[64][48]; static int nfac_on;
static int *order, norder;
static int kinds[8] = { 1, 1, 1, 0, 1, 0, 0, 0 }, fmt = 1, png, layout = 1; static bool orig = true, skel, manifest = true;
static char outdir[256] = "~/Desktop/LimbusExtract"; static bool out_edit;
static int *all_hits, nall_hits;

static bool ci_contains(const char *h, const char *n) {
    if (!*n) return true;
    for (; *h; h++) { const char *a = h, *b = n; while (*a && *b && tolower((unsigned char)*a) == tolower((unsigned char)*b)) { a++; b++; } if (!*b) return true; }
    return false;
}
static bool fac_on(const char *k) { for (int i = 0; i < nfac_on; i++) if (!strcmp(f_fac[i], k)) return true; return false; }
static bool has_tok(const char *list, const char *tok) { char b[512]; snprintf(b, sizeof b, "%s", list); for (char *t = strtok(b, ","); t; t = strtok(NULL, ",")) if (!strcmp(t, tok)) return true; return false; }
static bool visible(Ident *i) {
    bool anys = false; for (int k = 1; k <= 12; k++) anys |= f_sinner[k];
    if (anys && !f_sinner[i->nn]) return false;
    bool anyse = false; for (int k = 0; k < 10000; k++) if (f_season[k]) { anyse = true; break; }
    if (anyse && (i->season < 0 || !f_season[i->season])) return false;
    if (nfac_on) { bool hit = false; for (int k = 0; k < nfac_on; k++) hit |= has_tok(i->assoc, f_fac[k]); if (!hit) return false; }
    if (*search) {
        if (ci_contains(i->id, search) || ci_contains(i->sinner, search) || strstr(i->sinner_kr, search) || ci_contains(i->title, search) || strstr(i->title_kr, search)) return true;
        char b[768]; snprintf(b, sizeof b, "%s,%s", i->assoc, i->keywords);
        for (char *t = strtok(b, ","); t; t = strtok(NULL, ",")) { bool k0 = kr; kr = false; bool m = ci_contains(label(t), search); kr = true; m |= strstr(label(t), search) != NULL; kr = k0; if (m) return true; }
        return false;
    }
    return true;
}

// grouping: rows of (header | card run)
typedef struct { bool header; char text[160]; int count; int first, n; } GRow;
static GRow *grows; static int ngrows;
static void build_groups(int cols) {
    char keys[2048][160]; int nkeys = 0; int sortk[2048];
    int *member = malloc(sizeof(int) * nids * 8), *mkey = malloc(sizeof(int) * nids * 8), nm = 0;
    for (int i = 0; i < nids; i++) {
        if (!visible(&ids[i])) continue;
        char toks[16][160]; int nt = 0, sk[16];
        if (group == 0) { snprintf(toks[nt], 160, "%02d  %s  %s", ids[i].nn, ids[i].sinner, ids[i].sinner_kr); sk[nt++] = ids[i].nn; }
        else if (group == 1) { snprintf(toks[nt], 160, "%s", season_name(ids[i].season)); sk[nt++] = ids[i].season > 9000 ? 100 + ids[i].season % 100 : ids[i].season; }
        else {
            char b[512]; snprintf(b, sizeof b, "%s", group == 2 ? ids[i].assoc : ids[i].keywords);
            for (char *t = strtok(b, ","); t && nt < 16; t = strtok(NULL, ",")) { if (!strcmp(t, "SMALL")) continue;
                bool k0 = kr; kr = false; char en[80]; snprintf(en, 80, "%s", label(t)); kr = true; snprintf(toks[nt], 160, "%s  %s", en, label(t)); kr = k0; sk[nt++] = 0; }
            if (!nt && group == 2) { snprintf(toks[nt], 160, "unaffiliated"); sk[nt++] = 999; }
        }
        for (int t = 0; t < nt; t++) {
            int k = -1; for (int q = 0; q < nkeys; q++) if (!strcmp(keys[q], toks[t])) { k = q; break; }
            if (k < 0 && nkeys < 2048) { k = nkeys++; snprintf(keys[k], 160, "%s", toks[t]); sortk[k] = sk[t]; }
            if (k >= 0) { member[nm] = i; mkey[nm++] = k; }
        }
    }
    int korder[2048]; for (int k = 0; k < nkeys; k++) korder[k] = k;
    for (int a = 0; a < nkeys; a++) for (int b = a + 1; b < nkeys; b++) {
        int x = korder[a], y = korder[b];
        if (sortk[y] < sortk[x] || (sortk[y] == sortk[x] && strcmp(keys[y], keys[x]) < 0)) { korder[a] = y; korder[b] = x; }
    }
    free(order); order = malloc(sizeof(int) * (nm + 1)); norder = 0;
    free(grows); grows = malloc(sizeof(GRow) * (nm + nkeys + 1)); ngrows = 0;
    for (int a = 0; a < nkeys; a++) {
        int k = korder[a], start = norder;
        for (int m = 0; m < nm; m++) if (mkey[m] == k) order[norder++] = member[m];
        GRow h = { true, "", norder - start, 0, 0 }; snprintf(h.text, 160, "%s", keys[k]); grows[ngrows++] = h;
        for (int p = start; p < norder; p += cols) grows[ngrows++] = (GRow){ false, "", 0, p, (norder - p) < cols ? (norder - p) : cols };
    }
    free(member); free(mkey);
}

static void click_card(int pos) {
    int id = order[pos];
    if (IsKeyDown(KEY_LEFT_SHIFT) && anchor >= 0) { int a = anchor < pos ? anchor : pos, b = anchor < pos ? pos : anchor; for (int p = a; p <= b; p++) ids[order[p]].sel = true; }
    else if (IsKeyDown(KEY_LEFT_CONTROL)) { ids[id].sel = !ids[id].sel; anchor = pos; }
    else anchor = pos;
    if (inspect != id) { clip_i = 0; scrub = -1; anim_t = 0; }
    cursor = pos; inspect = id;
}

static void caps(const char *s, float x, float y) { char b[128]; int i = 0; for (; s[i] && i < 127; i++) b[i] = toupper((unsigned char)s[i]); b[i] = 0; text(b, x, y, 11, C_DIM); }
static void frame_box(Rectangle r, Color fill, Color line) { DrawRectangleRec(r, fill); DrawRectangleLinesEx(r, 1, line); }

int main(int argc, char **argv) {
    const char *env = getenv("LIMBEX_PACK");
    snprintf(pack, sizeof pack, "%s", env ? env : argc > 1 ? argv[1] : "proto-data");
    tsv("identities.tsv", on_ident); tsv("assets.tsv", on_asset); tsv("frames.tsv", on_frame); tsv("all.tsv", on_row); tsv("labels.tsv", on_label);
    all_hits = malloc(sizeof(int) * nrows); for (int i = 0; i < nrows; i++) all_hits[i] = i; nall_hits = nrows;
    SetConfigFlags(FLAG_WINDOW_RESIZABLE | FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(1440, 900, "limbex — raylib + raygui prototype");
    SetTargetFPS(60);
    load_font();
    GuiSetFont(font);
    GuiSetStyle(DEFAULT, TEXT_SIZE, 13); GuiSetStyle(DEFAULT, TEXT_SPACING, 0); GuiSetStyle(DEFAULT, BORDER_WIDTH, 1);
    GuiSetStyle(DEFAULT, BACKGROUND_COLOR, ColorToInt(C_PANEL)); GuiSetStyle(DEFAULT, LINE_COLOR, ColorToInt(C_LINE));
    GuiSetStyle(DEFAULT, BASE_COLOR_NORMAL, ColorToInt(C_RAISED)); GuiSetStyle(DEFAULT, BORDER_COLOR_NORMAL, ColorToInt(C_LINE)); GuiSetStyle(DEFAULT, TEXT_COLOR_NORMAL, ColorToInt(C_TEXT));
    GuiSetStyle(DEFAULT, BASE_COLOR_FOCUSED, ColorToInt((Color){ 44, 54, 66, 255 })); GuiSetStyle(DEFAULT, BORDER_COLOR_FOCUSED, ColorToInt(C_TEAL)); GuiSetStyle(DEFAULT, TEXT_COLOR_FOCUSED, ColorToInt(C_TEAL));
    GuiSetStyle(DEFAULT, BASE_COLOR_PRESSED, ColorToInt(C_TEALD)); GuiSetStyle(DEFAULT, BORDER_COLOR_PRESSED, ColorToInt(C_TEAL)); GuiSetStyle(DEFAULT, TEXT_COLOR_PRESSED, ColorToInt((Color){ 220, 255, 245, 255 }));
    GuiSetStyle(DEFAULT, TEXT_COLOR_DISABLED, ColorToInt(C_DIM)); GuiSetStyle(DEFAULT, BASE_COLOR_DISABLED, ColorToInt(C_PANEL)); GuiSetStyle(DEFAULT, BORDER_COLOR_DISABLED, ColorToInt(C_LINE));
    GuiSetStyle(TOGGLE, GROUP_PADDING, 0); GuiSetStyle(CHECKBOX, TEXT_PADDING, 6);

    if (getenv("LIMBEX_DEMO")) {
        group = 2;
        const char *demo[] = { "10813", "10808", "10715", "10716", "10106", "10117", "10814", "10703" };
        for (int k = 0; k < 8; k++) { int i = find_ident(demo[k]); if (i >= 0) ids[i].sel = true; }
        inspect = find_ident("10813"); clip_i = 4; playing = 0; scrub = 0.55f;
        if (!strcmp(getenv("LIMBEX_DEMO"), "2")) { view = 1; kr = true; group = 0; }
        if (!strcmp(getenv("LIMBEX_DEMO"), "3")) { tab = 4; snprintf(all_q, 128, "ishmael"); nall_hits = 0;
            for (int i = 0; i < nrows; i++) if (ci_contains(rows[i].name, all_q) || ci_contains(rows[i].container, all_q)) all_hits[nall_hits++] = i; }
    }
    double last_click = 0; int last_pos = -1;
    while (!WindowShouldClose()) {
        loads = 0;
        int W = GetScreenWidth(), H = GetScreenHeight();
        const int TOP = 26, LEFTW = 236, RIGHTW = 384, BOT = 172;
        Rectangle centre = { LEFTW, TOP, W - LEFTW - RIGHTW, H - TOP - BOT };
        int cols = (int)((centre.width - 16) / 122); if (cols < 1) cols = 1;
        build_groups(cols);
        // keyboard (when not typing)
        if (!search_edit && !all_edit && !out_edit && tab == 0 && norder) {
            int mv = 0;
            if (IsKeyPressed(KEY_RIGHT)) mv = 1; if (IsKeyPressed(KEY_LEFT)) mv = -1;
            if (IsKeyPressed(KEY_DOWN)) mv = view ? 1 : cols; if (IsKeyPressed(KEY_UP)) mv = view ? -1 : -cols;
            if (mv) { int old = cursor; cursor += mv; if (cursor < 0) cursor = 0; if (cursor >= norder) cursor = norder - 1;
                if (IsKeyDown(KEY_LEFT_SHIFT)) for (int p = old < cursor ? old : cursor; p <= (old < cursor ? cursor : old); p++) ids[order[p]].sel = true;
                if (inspect != order[cursor]) { clip_i = 0; scrub = -1; } inspect = order[cursor]; }
            if (IsKeyPressed(KEY_SPACE)) ids[order[cursor]].sel = !ids[order[cursor]].sel;
            if (IsKeyPressed(KEY_ESCAPE)) for (int i = 0; i < nids; i++) ids[i].sel = false;
            if (IsKeyDown(KEY_LEFT_CONTROL) && IsKeyPressed(KEY_A)) for (int p = 0; p < norder; p++) ids[order[p]].sel = true;
            if (IsKeyPressed(KEY_SLASH)) search_edit = true;
        }
        if (cursor >= norder) cursor = norder ? norder - 1 : 0;

        BeginDrawing();
        ClearBackground(C_BG);

        // ── top bar
        DrawRectangle(0, 0, W, TOP, (Color){ 14, 17, 23, 255 });
        DrawLine(0, TOP - 1, W, TOP - 1, C_LINE);
        text("LIMBEX", 10, 6, 14, C_TEAL); text("// workbench", 66, 7, 12, C_DIM);
        const char *tabs[] = { "IDENTITIES", "E.G.O", "ENEMIES", "AUDIO", "ALL ASSETS", "QUEUE" };
        float tx = 190;
        for (int t = 0; t < 6; t++) {
            char lb[64]; if (t == 4) snprintf(lb, 64, "%s %d", tabs[t], nrows); else snprintf(lb, 64, "%s", tabs[t]);
            float w = twidth(lb, 12) + 18; Rectangle r = { tx, 3, w, TOP - 6 };
            bool hot = CheckCollisionPointRec(GetMousePosition(), r);
            if (tab == t) frame_box(r, C_TEALD, C_TEAL); else if (hot) DrawRectangleLinesEx(r, 1, C_LINE);
            text(lb, tx + 9, 7, 12, tab == t ? (Color){ 220, 255, 245, 255 } : C_TEXT);
            if (hot && IsMouseButtonPressed(MOUSE_BUTTON_LEFT)) tab = t;
            tx += w + 2;
        }
        char st[128]; snprintf(st, 128, "STEAM OK  CACHE 1644  %d IDENT", nids);
        text(st, W - twidth(st, 11) - 90, 8, 11, C_DIM);
        GuiCheckBox((Rectangle){ W - 80, 7, 12, 12 }, "한국어", &kr);

        if (tab == 0) {
            // ── left: filters
            Rectangle L = { 0, TOP, LEFTW, H - TOP - BOT };
            frame_box(L, C_PANEL, C_LINE);
            if (GuiTextBox((Rectangle){ 8, TOP + 8, LEFTW - 16, 22 }, search, 127, search_edit)) search_edit = !search_edit;
            if (!*search && !search_edit) text("/ search  이름 id faction", 14, TOP + 13, 12, C_DIM);
            caps("group by", 8, TOP + 38);
            GuiToggleGroup((Rectangle){ 8, TOP + 52, (LEFTW - 16) / 4.0f, 20 }, "SINNER;SEASON;FACTION;TRAIT", &group);
            DrawLine(8, TOP + 80, LEFTW - 8, TOP + 80, C_LINE);
            float y = TOP + 88;
            caps("sinner", 8, y); y += 16;
            for (int nn = 1; nn <= 12; nn++) {
                int c = 0; const char *en = "", *k = ""; for (int i = 0; i < nids; i++) if (ids[i].nn == nn) { c++; en = ids[i].sinner; k = ids[i].sinner_kr; }
                char lb[96]; snprintf(lb, 96, "%02d %s", nn, kr ? k : en);
                GuiCheckBox((Rectangle){ 10, y + 2, 11, 11 }, lb, &f_sinner[nn]);
                char cnt[8]; snprintf(cnt, 8, "%d", c); text(cnt, LEFTW - 10 - twidth(cnt, 11), y + 2, 11, C_DIM);
                y += 16;
            }
            y += 6; caps("season", 8, y); y += 16;
            int seasons[64], ns = 0;
            for (int i = 0; i < nids; i++) { bool f = false; for (int k = 0; k < ns; k++) f |= seasons[k] == ids[i].season; if (!f && ns < 64) seasons[ns++] = ids[i].season; }
            for (int a = 0; a < ns; a++) for (int b = a + 1; b < ns; b++) if (seasons[b] < seasons[a]) { int t = seasons[a]; seasons[a] = seasons[b]; seasons[b] = t; }
            float sx = 8;
            for (int k = 0; k < ns; k++) {
                char lb[16]; int s = seasons[k];
                if (s < 0) snprintf(lb, 16, "?"); else if (s == 0) snprintf(lb, 16, "BASE"); else if (s > 9100) snprintf(lb, 16, "W%d", s - 9100); else if (s == 8000) snprintf(lb, 16, "COL"); else snprintf(lb, 16, "S%d", s);
                float w = twidth(lb, 12) + 10; if (sx + w > LEFTW - 8) { sx = 8; y += 20; }
                bool on = s >= 0 && f_season[s];
                if (GuiToggle((Rectangle){ sx, y, w, 18 }, lb, &on) && s >= 0) {} if (s >= 0) f_season[s] = on;
                sx += w + 2;
            }
            y += 26; caps("faction", 8, y); y += 16;
            // faction list: unique assoc keys by count
            static char fk[256][48]; static int fc[256]; int nf = 0;
            for (int i = 0; i < nids; i++) { char b[256]; snprintf(b, 256, "%s", ids[i].assoc);
                for (char *t = strtok(b, ","); t; t = strtok(NULL, ",")) { int q = -1; for (int k = 0; k < nf; k++) if (!strcmp(fk[k], t)) q = k; if (q < 0 && nf < 256) { q = nf++; snprintf(fk[q], 48, "%s", t); fc[q] = 0; } if (q >= 0) fc[q]++; } }
            for (int a = 0; a < nf; a++) for (int b = a + 1; b < nf; b++) if (fc[b] > fc[a]) { int t = fc[a]; fc[a] = fc[b]; fc[b] = t; char tt[48]; memcpy(tt, fk[a], 48); memcpy(fk[a], fk[b], 48); memcpy(fk[b], tt, 48); }
            BeginScissorMode(0, (int)y, LEFTW, (int)(H - BOT - y));
            for (int k = 0; k < nf && y < H - BOT; k++) {
                bool on = fac_on(fk[k]), was = on;
                GuiCheckBox((Rectangle){ 10, y + 2, 11, 11 }, label(fk[k]), &on);
                if (on != was) { if (on && nfac_on < 64) snprintf(f_fac[nfac_on++], 48, "%s", fk[k]); else for (int q = 0; q < nfac_on; q++) if (!strcmp(f_fac[q], fk[k])) { memmove(f_fac[q], f_fac[q + 1], (nfac_on - q - 1) * 48); nfac_on--; break; } }
                char cnt[8]; snprintf(cnt, 8, "%d", fc[k]); text(cnt, LEFTW - 10 - twidth(cnt, 11), y + 2, 11, C_DIM);
                y += 16;
            }
            EndScissorMode();

            // ── centre: grid / list
            int nsel = 0, sn[13] = { 0 }, nsn = 0; for (int i = 0; i < nids; i++) if (ids[i].sel) { nsel++; if (!sn[ids[i].nn]++) nsn++; }
            char hdr[128]; snprintf(hdr, 128, "%d IDENTITIES", norder); text(hdr, centre.x + 8, TOP + 8, 12, C_TEXT);
            snprintf(hdr, 128, "%d SELECTED / %d SINNERS", nsel, nsn); text(hdr, centre.x + 16 + twidth("000 IDENTITIES", 12), TOP + 8, 12, C_AMBER);
            GuiToggleGroup((Rectangle){ centre.x + centre.width - 108, TOP + 4, 50, 18 }, "GRID;LIST", &view);
            text("ARROWS SPACE SHIFT CTRL+A ESC", centre.x + centre.width - 128 - twidth("ARROWS SPACE SHIFT CTRL+A ESC", 11), TOP + 8, 11, C_DIM);
            Rectangle area = { centre.x, TOP + 28, centre.width, centre.height - 28 };
            DrawLine(area.x, area.y - 1, area.x + area.width, area.y - 1, C_LINE);
            const float CW = 118, CH = 150, HH = 24;
            float total = 0; for (int r = 0; r < ngrows; r++) total += grows[r].header ? HH : (view ? 20 * grows[r].n : CH + 4);
            if (CheckCollisionPointRec(GetMousePosition(), area)) scroll_y -= GetMouseWheelMove() * 60;
            if (scroll_y > total - area.height) scroll_y = total - area.height; if (scroll_y < 0) scroll_y = 0;
            BeginScissorMode((int)area.x, (int)area.y, (int)area.width, (int)area.height);
            float yy = area.y - scroll_y;
            for (int r = 0; r < ngrows; r++) {
                GRow *g = &grows[r];
                float h = g->header ? HH : (view ? 20 * g->n : CH + 4);
                if (yy + h < area.y || yy > area.y + area.height) { yy += h; continue; }   // virtualised: only rows on screen
                if (g->header) {
                    text(g->text, area.x + 8, yy + 8, 13, C_TEAL);
                    char c[8]; snprintf(c, 8, "%d", g->count); text(c, area.x + area.width - 12 - twidth(c, 11), yy + 9, 11, C_DIM);
                    DrawLine(area.x + 8, yy + HH - 2, area.x + area.width - 8, yy + HH - 2, C_LINE);
                } else if (!view) {
                    for (int c = 0; c < g->n; c++) {
                        int pos = g->first + c; Ident *i = &ids[order[pos]];
                        Rectangle cr = { area.x + 8 + c * (CW + 4), yy, CW, CH };
                        bool hot = CheckCollisionPointRec(GetMousePosition(), cr) && CheckCollisionPointRec(GetMousePosition(), area);
                        frame_box(cr, i->sel ? (Color){ 26, 52, 50, 255 } : hot ? (Color){ 42, 49, 62, 255 } : C_RAISED,
                                  inspect == order[pos] ? C_AMBER : i->sel ? C_TEAL : pos == cursor ? C_DIM : C_LINE);
                        draw_fit(tex(i->thumb), (Rectangle){ cr.x + 3, cr.y + 3, cr.width - 6, 108 });
                        text(i->id, cr.x + 5, cr.y + 115, 11, i->sel ? C_TEAL : C_DIM);
                        const char *sname = kr ? i->sinner_kr : i->sinner; text(sname, cr.x + cr.width - 5 - twidth(sname, 11), cr.y + 115, 11, C_DIM);
                        text_clip(kr && *i->title_kr ? i->title_kr : i->title, cr.x + 5, cr.y + 131, 12, cr.width - 8, C_TEXT);
                        if (i->sel) DrawRectangle(cr.x, cr.y, 3, cr.height, C_TEAL);
                        if (hot && IsMouseButtonPressed(MOUSE_BUTTON_LEFT)) {
                            if (pos == last_pos && GetTime() - last_click < 0.35) i->sel = !i->sel; else click_card(pos);
                            last_pos = pos; last_click = GetTime(); search_edit = false;
                        }
                    }
                } else {
                    for (int c = 0; c < g->n; c++) {
                        int pos = g->first + c; Ident *i = &ids[order[pos]]; float ry = yy + c * 20;
                        Rectangle rr = { area.x + 4, ry, area.width - 8, 20 };
                        bool hot = CheckCollisionPointRec(GetMousePosition(), rr);
                        if (i->sel || inspect == order[pos]) DrawRectangleRec(rr, i->sel ? (Color){ 26, 52, 50, 255 } : (Color){ 44, 40, 30, 255 }); else if (hot) DrawRectangleRec(rr, C_RAISED);
                        bool s = i->sel; GuiCheckBox((Rectangle){ rr.x + 4, ry + 4, 11, 11 }, NULL, &s); i->sel = s;
                        draw_fit(tex(i->thumb), (Rectangle){ rr.x + 22, ry + 1, 18, 18 });
                        text(i->id, rr.x + 46, ry + 4, 12, C_DIM);
                        text_clip(i->sinner, rr.x + 96, ry + 4, 12, 90, C_TEXT);
                        text_clip(i->title, rr.x + 190, ry + 4, 12, 200, C_TEXT);
                        text_clip(i->title_kr, rr.x + 396, ry + 4, 12, 150, C_DIM);
                        text_clip(season_name(i->season), rr.x + 552, ry + 4, 12, 90, C_DIM);
                        char n[64]; snprintf(n, 64, "%4d %3d %3d %3d", i->poses, i->icons, i->fx, i->spine); text(n, rr.x + 650, ry + 4, 12, C_TEXT);
                        if (hot && IsMouseButtonPressed(MOUSE_BUTTON_LEFT) && GetMouseX() > rr.x + 20) click_card(pos);
                    }
                }
                yy += h;
            }
            EndScissorMode();
            // scrollbar
            if (total > area.height) { float k = area.height / total; DrawRectangle(area.x + area.width - 5, area.y + scroll_y * k, 4, area.height * k, C_LINE); }

            // ── right: inspector
            Rectangle R = { W - RIGHTW, TOP, RIGHTW, H - TOP - BOT };
            frame_box(R, C_PANEL, C_LINE);
            if (inspect >= 0) {
                Ident *i = &ids[inspect]; float x = R.x + 10, y2 = R.y + 10;
                frame_box((Rectangle){ x, y2, 80, 80 }, C_RAISED, C_LINE); draw_fit(tex(i->thumb), (Rectangle){ x + 1, y2 + 1, 78, 78 });
                char l1[128]; snprintf(l1, 128, "%s  %s  RANK %d", i->id, season_name(i->season), i->rank); text(l1, x + 90, y2, 11, C_DIM);
                text_clip(i->title, x + 90, y2 + 14, 15, RIGHTW - 110, C_TEXT);
                text_clip(i->title_kr, x + 90, y2 + 34, 13, RIGHTW - 110, C_DIM);
                char l2[128]; snprintf(l2, 128, "%s  %s", i->sinner, i->sinner_kr); text(l2, x + 90, y2 + 52, 12, C_TEXT);
                // tags
                float cx = x, cy = y2 + 88; char b[768]; snprintf(b, sizeof b, "%s,%s", i->assoc, i->keywords);
                for (char *t = strtok(b, ","); t; t = strtok(NULL, ",")) { if (!strcmp(t, "SMALL")) continue; const char *l = label(t); float w = twidth(l, 11) + 8;
                    if (cx + w > R.x + RIGHTW - 10) { cx = x; cy += 17; } frame_box((Rectangle){ cx, cy, w, 15 }, C_RAISED, C_LINE); text(l, cx + 4, cy + 2, 11, C_AMBER); cx += w + 3; }
                cy += 24; DrawLine(x, cy, R.x + RIGHTW - 10, cy, C_LINE); cy += 6;
                // animation
                int c0 = -1, nc = 0; for (int c = 0; c < nclips; c++) if (clips[c].ident == inspect) { if (c0 < 0) c0 = c; nc++; }
                caps("battle", x, cy + 4);
                if (nc) {
                    if (clip_i >= nc) clip_i = 0;
                    Clip *cl = &clips[c0 + clip_i];
                    if (GuiButton((Rectangle){ x + 60, cy, 20, 20 }, "<")) { clip_i = (clip_i + nc - 1) % nc; anim_t = 0; scrub = -1; }
                    const char *nm = strchr(cl->name, '_') ? strchr(cl->name, '_') + 1 : cl->name;
                    frame_box((Rectangle){ x + 82, cy, 200, 20 }, C_BG, C_LINE); text_clip(nm, x + 88, cy + 4, 12, 190, C_TEXT);
                    if (GuiButton((Rectangle){ x + 284, cy, 20, 20 }, ">")) { clip_i = (clip_i + 1) % nc; anim_t = 0; scrub = -1; }
                    if (GuiButton((Rectangle){ x + 310, cy, 52, 20 }, playing ? "PAUSE" : "PLAY")) { playing = !playing; scrub = -1; }
                    cy += 26;
                    Rectangle stg = { x, cy, RIGHTW - 20, 232 };
                    frame_box(stg, (Color){ 18, 21, 28, 255 }, C_LINE);
                    // faint grid like an editor viewport
                    for (float gx = stg.x + 16; gx < stg.x + stg.width; gx += 16) DrawLine(gx, stg.y + 1, gx, stg.y + stg.height - 1, (Color){ 26, 30, 38, 255 });
                    for (float gy = stg.y + 16; gy < stg.y + stg.height; gy += 16) DrawLine(stg.x + 1, gy, stg.x + stg.width - 1, gy, (Color){ 26, 30, 38, 255 });
                    Frame *fr = &frames[cl->first]; float dur = fr[cl->count - 1].t + 0.15f;
                    if (playing) anim_t = fmodf(anim_t + GetFrameTime(), dur); else if (scrub >= 0) anim_t = scrub * dur;
                    int k = 0; for (int q = 0; q < cl->count; q++) if (fr[q].t <= anim_t) k = q;
                    float maxh = 1; for (int q = 0; q < cl->count; q++) { float hq = fr[q].h > fr[q].py ? fr[q].h : fr[q].py; if (hq > maxh) maxh = hq; }
                    float sc = (stg.height - 34) / maxh; if (sc > 1) sc = 1;
                    float base = stg.y + stg.height - 22, mid = stg.x + stg.width / 2;
                    DrawLine(stg.x + 8, base, stg.x + stg.width - 8, base, C_LINE);
                    Texture2D *t = tex(fr[k].sprite);
                    if (t) { BeginScissorMode((int)stg.x + 1, (int)stg.y + 1, (int)stg.width - 2, (int)stg.height - 2);
                        DrawTexturePro(*t, (Rectangle){ 0, 0, t->width, t->height }, (Rectangle){ mid - fr[k].px * sc, base - fr[k].py * sc, fr[k].w * sc, fr[k].h * sc }, (Vector2){ 0 }, 0, WHITE);
                        EndScissorMode(); }
                    DrawLine(mid - 4, base, mid + 4, base, C_AMBER); DrawLine(mid, base - 4, mid, base + 4, C_AMBER);   // pivot marker
                    char inf[64]; snprintf(inf, 64, "FRAME %02d/%02d  T=%.2fS", k + 1, cl->count, anim_t); text(inf, stg.x + 6, stg.y + 5, 11, C_DIM);
                    for (int q = 0; q < cl->count; q++) { float tx2 = stg.x + 8 + (stg.width - 16) * fr[q].t / dur; DrawLine(tx2, stg.y + stg.height - 14, tx2, stg.y + stg.height - 7, q <= k ? C_TEAL : C_LINE); }
                    Rectangle bar = { stg.x + 8, stg.y + stg.height - 5, stg.width - 16, 3 };
                    DrawRectangle(bar.x, bar.y, bar.width * anim_t / dur, bar.height, C_TEAL);
                    Rectangle hit = { stg.x, stg.y + stg.height - 18, stg.width, 18 };
                    if (CheckCollisionPointRec(GetMousePosition(), hit) && IsMouseButtonDown(MOUSE_BUTTON_LEFT)) { playing = 0; scrub = (GetMouseX() - bar.x) / bar.width; if (scrub < 0) scrub = 0; if (scrub > 1) scrub = 1; }
                    cy += stg.height + 8;
                } else { text("no battle clips decoded", x + 60, cy + 4, 12, C_DIM); cy += 26; }
                char cnts[160]; snprintf(cnts, 160, "POSES %d  ICONS %d  PORTRAITS %d  FX %d  SPINE %d  OTHER %d", i->poses, i->icons, i->portraits, i->fx, i->spine, i->other);
                text(cnts, x, cy, 11, C_DIM); cy += 16;
                Rectangle tiles = { x, cy, RIGHTW - 20, R.y + R.height - cy - 6 };
                if (CheckCollisionPointRec(GetMousePosition(), tiles)) insp_scroll -= GetMouseWheelMove() * 50; if (insp_scroll < 0) insp_scroll = 0;
                BeginScissorMode((int)tiles.x, (int)tiles.y, (int)tiles.width, (int)tiles.height);
                int col = 0; float ty = tiles.y - insp_scroll;
                const char *order_k[] = { "skill_icons", "poses", "portraits", "fx" };
                for (int kk = 0; kk < 4; kk++) for (int a = 0; a < nassets; a++) if (assets[a].ident == inspect && !strcmp(assets[a].kind, order_k[kk])) {
                    Rectangle tr = { tiles.x + col * 50, ty, 48, 48 };
                    if (tr.y + 48 >= tiles.y && tr.y <= tiles.y + tiles.height) { frame_box(tr, C_RAISED, C_LINE); draw_fit(tex(assets[a].thumb), (Rectangle){ tr.x + 1, tr.y + 1, 46, 46 }); }
                    if (++col == (int)(tiles.width / 50)) { col = 0; ty += 50; }
                }
                EndScissorMode();
            } else text("select an identity", R.x + 12, R.y + 12, 12, C_DIM);
        } else if (tab == 4) {
            // ── all assets: 270k rows, drawn on demand
            Rectangle a = { 0, TOP, W, H - TOP - BOT };
            if (GuiTextBox((Rectangle){ 8, TOP + 6, 360, 22 }, all_q, 127, all_edit)) {
                all_edit = !all_edit;
                if (!all_edit) { nall_hits = 0; for (int i = 0; i < nrows; i++) if (ci_contains(rows[i].name, all_q) || ci_contains(rows[i].container, all_q)) all_hits[nall_hits++] = i; all_scroll = 0; }
            }
            char c[64]; snprintf(c, 64, "%d ROWS  (ENTER TO FILTER)", nall_hits); text(c, 380, TOP + 11, 11, C_DIM);
            float y0 = TOP + 34; float rh = 18;
            if (CheckCollisionPointRec(GetMousePosition(), a)) all_scroll -= GetMouseWheelMove() * rh * 5;
            float maxs = nall_hits * rh - (a.height - 40); if (all_scroll > maxs) all_scroll = maxs; if (all_scroll < 0) all_scroll = 0;
            int first = (int)(all_scroll / rh), nvis = (int)((a.height - 40) / rh) + 1;
            BeginScissorMode(0, (int)y0, W, (int)(a.height - 40));
            for (int r = first; r < first + nvis && r < nall_hits; r++) {
                Row *rw = &rows[all_hits[r]]; float y = y0 + r * rh - all_scroll;
                if (r % 2) DrawRectangle(0, y, W, rh, (Color){ 26, 30, 39, 255 });
                text_clip(rw->name, 10, y + 3, 12, 270, C_TEXT); text(rw->kind, 290, y + 3, 12, C_DIM); text(rw->bundle, 380, y + 3, 12, C_DIM);
                text_clip(*rw->container ? rw->container : "(no path - reached by reference)", 470, y + 3, 12, W - 480, *rw->container ? C_TEXT : C_DIM);
            }
            EndScissorMode();
        } else {
            text("NOT IN THIS PROTOTYPE - SAME BROWSER OVER A DIFFERENT CATALOG QUERY", 20, TOP + 20, 12, C_DIM);
        }

        // ── bottom: export
        Rectangle B = { 0, H - BOT, W, BOT };
        frame_box(B, C_PANEL, C_LINE); DrawLine(0, B.y, W, B.y, C_TEAL);
        int nsel = 0, sn[13] = { 0 }, nsn = 0, files = 0; for (int i = 0; i < nids; i++) if (ids[i].sel) { nsel++; if (!sn[ids[i].nn]++) nsn++;
            int per[8] = { ids[i].poses, ids[i].icons, ids[i].portraits, ids[i].fx, ids[i].spine, 0, 0, ids[i].other }; for (int k = 0; k < 8; k++) if (kinds[k]) files += per[k]; }
        text("EXPORT", 10, B.y + 8, 14, C_TEAL);
        char el[128]; snprintf(el, 128, "%d IDENTITIES / %d SINNERS", nsel, nsn); text(el, 80, B.y + 9, 12, C_TEXT);
        if (GuiButton((Rectangle){ W - 110, B.y + 5, 100, 22 }, "EXPORT")) {}
        if (GuiButton((Rectangle){ W - 236, B.y + 5, 120, 22 }, "ADD TO QUEUE")) {}
        float bx = 10, by = B.y + 36;
        caps("contents", bx, by); const char *kn[] = { "poses", "skill icons", "portraits", "fx", "spine", "clips", "voice", "other chars" };
        for (int k = 0; k < 8; k++) { bool v = kinds[k]; GuiCheckBox((Rectangle){ bx + (k / 4) * 120, by + 16 + (k % 4) * 18, 11, 11 }, kn[k], &v); kinds[k] = v; }
        bx = 280; caps("formats", bx, by);
        GuiCheckBox((Rectangle){ bx, by + 16, 11, 11 }, "original files (png, spine json/atlas)", &orig);
        GuiCheckBox((Rectangle){ bx, by + 34, 11, 11 }, "convert spine -> .skel 4.2.11", &skel);
        GuiCheckBox((Rectangle){ bx, by + 52, 11, 11 }, "manifest + provenance", &manifest);
        text("PNG", bx, by + 74, 11, C_DIM); GuiToggleGroup((Rectangle){ bx + 30, by + 70, 70, 18 }, "FAST;BALANCED;SMALLEST", &png);
        bx = 640; caps("layout", bx, by);
        GuiToggleGroup((Rectangle){ bx, by + 14, 200, 17 }, "ASSET TYPE / IDENTITY\nSINNER / IDENTITY / TYPE\nFACTION / IDENTITY\nSEASON / SINNER\nORIGINAL GAME PATHS", &layout);
        bx = 880; caps("output", bx, by);
        GuiToggleGroup((Rectangle){ bx, by + 14, 64, 18 }, "FOLDER;ZIP;TAR.GZ", &fmt);
        if (GuiTextBox((Rectangle){ bx, by + 38, W - bx - 12, 22 }, outdir, 255, out_edit)) out_edit = !out_edit;
        char est[128]; snprintf(est, 128, "~ %d FILES  %.0f MB BEFORE COMPRESSION", files, files * 0.21f); text(est, bx, by + 68, 11, C_DIM);
        EndDrawing();
    }
    CloseWindow();
    return 0;
}
