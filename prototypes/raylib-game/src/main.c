// limbex prototype, "game-native": one screen, drawn with Limbus Company's own UI sprites and fonts read from
// the user's install (copied into the private data pack, never shipped). Throwaway: exports nothing.
#include "raylib.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>

// palette sampled from the game's formation UI
#define C_INK    (Color){ 8, 7, 7, 255 }
#define C_CREAM  (Color){ 236, 202, 162, 255 }
#define C_BRONZE (Color){ 173, 117, 74, 255 }
#define C_DIM    (Color){ 128, 112, 92, 255 }
#define C_TEXT   (Color){ 222, 214, 200, 255 }
#define C_ORANGE (Color){ 255, 133, 0, 255 }
#define C_LINE   (Color){ 71, 61, 44, 255 }
#define C_CRIMSON (Color){ 152, 0, 0, 255 }     // the game's popup / tooltip red
#define C_ROSE   (Color){ 214, 92, 82, 255 }    // crimson lifted for text on black

// ── data pack (same TSVs as the other prototypes)
typedef struct { char *id, *sinner, *sinner_kr, *title, *title_kr, *assoc, *keywords, *thumb; int nn, rank, season, poses, icons, portraits, fx, spine, other; bool sel; } Ident;
typedef struct { float t, px, py, w, h; char *sprite; } Frame;
typedef struct { int ident; char *name; int first, count; } Clip;
typedef struct { char *key, *en, *kr; } Label;
static Ident *ids; static int nids, cap_i;
static Frame *frames; static int nframes, cap_f;
static Clip *clips; static int nclips;
static Label *labels; static int nlabels, cap_l;
static char pack[512];
#define GROW(arr, n, cap) if (n >= cap) { cap = cap ? cap * 2 : 1024; arr = realloc(arr, cap * sizeof *arr); }

static void tsv(const char *rel, void (*fn)(char **, int)) {
    char p[1024]; snprintf(p, sizeof p, "%s/%s", pack, rel);
    FILE *f = fopen(p, "rb"); if (!f) { fprintf(stderr, "missing %s\n", p); exit(1); }
    fseek(f, 0, SEEK_END); long len = ftell(f); fseek(f, 0, SEEK_SET);
    char *b = malloc(len + 1); fread(b, 1, len, f); b[len] = 0; fclose(f);
    char *line = b, *fl[32];
    while (line && *line) {
        char *nl = strchr(line, '\n'); if (nl) *nl = 0;
        int n = 0; char *q = line; fl[n++] = q;
        while ((q = strchr(q, '\t')) && n < 32) { *q++ = 0; fl[n++] = q; }
        fn(fl, n); line = nl ? nl + 1 : NULL;
    }
}
static int find_ident(const char *id) { for (int i = 0; i < nids; i++) if (!strcmp(ids[i].id, id)) return i; return -1; }
static void on_ident(char **f, int n) {
    if (n < 18 || !strcmp(f[0], "id")) return; GROW(ids, nids, cap_i);
    ids[nids++] = (Ident){ f[0], f[2], f[3], f[4], f[5], f[8], f[9], f[17], atoi(f[1]), atoi(f[6]), *f[7] ? atoi(f[7]) : -1,
        atoi(f[11]), atoi(f[12]), atoi(f[13]), atoi(f[14]), atoi(f[15]), atoi(f[16]), false };
}
static void on_frame(char **f, int n) {
    if (n < 8 || !*f[3]) return; GROW(frames, nframes, cap_f);
    frames[nframes] = (Frame){ atof(f[2]), atof(f[4]), atof(f[5]), atof(f[6]), atof(f[7]), f[3] };
    if (!nclips || strcmp(clips[nclips - 1].name, f[1]) || strcmp(ids[clips[nclips - 1].ident].id, f[0])) {
        clips = realloc(clips, (nclips + 1) * sizeof *clips); clips[nclips++] = (Clip){ find_ident(f[0]), f[1], nframes, 0 };
    }
    clips[nclips - 1].count++; nframes++;
}
static void on_label(char **f, int n) { if (n < 3) return; GROW(labels, nlabels, cap_l); labels[nlabels++] = (Label){ f[0], f[1], f[2] }; }
static bool kr;
static const char *label(const char *key) {
    for (int i = 0; i < nlabels; i++) if (!strcmp(labels[i].key, key)) return kr && *labels[i].kr ? labels[i].kr : labels[i].en;
    return key;
}
static const char *season_name(int s) {
    static char b[32];
    if (s < 0) return kr ? "미분류" : "Unlisted"; if (s == 0) return kr ? "기본" : "Base"; if (s == 8000) return kr ? "콜라보" : "Collaboration";
    if (s > 9100) snprintf(b, sizeof b, kr ? "발푸르기스 %d" : "Walpurgis %d", s - 9100); else snprintf(b, sizeof b, kr ? "시즌 %d" : "Season %d", s);
    return b;
}

// ── textures: art from the pack (loads spread over frames), UI sprites loaded once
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
    tslots[h].ok = FileExists(p) && (tslots[h].tex = LoadTexture(p)).id != 0;
    if (tslots[h].ok) { GenTextureMipmaps(&tslots[h].tex); SetTextureFilter(tslots[h].tex, TEXTURE_FILTER_TRILINEAR); }
    return tslots[h].ok ? &tslots[h].tex : NULL;
}
static void draw_fit(Texture2D *t, Rectangle r, Color tint) {
    if (!t) return;
    float k = fminf(r.width / t->width, r.height / t->height);
    DrawTexturePro(*t, (Rectangle){ 0, 0, t->width, t->height }, (Rectangle){ r.x + (r.width - t->width * k) / 2, r.y + (r.height - t->height * k) / 2, t->width * k, t->height * k }, (Vector2){ 0 }, 0, tint);
}
// fill: crop to cover r, keeping the top (identity art is a full-body portrait)
static void draw_cover(Texture2D *t, Rectangle r) {
    if (!t) return;
    float k = fmaxf(r.width / t->width, r.height / t->height), sw = r.width / k, sh = r.height / k;
    DrawTexturePro(*t, (Rectangle){ (t->width - sw) / 2, 0, sw, sh }, r, (Vector2){ 0 }, 0, WHITE);
}

enum { UI_PANEL, UI_CARD, UI_BTN, UI_HOVER, UI_FOCUS, UI_STRIP, UI_INSET, UI_CHECK, UI_TICK, UI_BRUSH, UI_REDBTN, UI_N };
static const char *ui_files[UI_N] = { "back_frame", "FormationPanel", "FormationPanelBtn", "FormationPanelBtn_hover", "FormationPanelBtn_focused", "sub-title", "popup_inner_bg", "checkbox", "icon_check", "tooltip_title", "New_MainUI_PersonalityList_2_39" };
static const int ui_margin[UI_N] = { 26, 22, 20, 22, 30, 0, 8, 0, 0, 0, 16 };  // 9-slice border in source pixels
static Texture2D ui[UI_N]; static bool ui_ok[UI_N];
// 9-slice with the border scaled by k (the game's sprites are authored for 1080p+ panels)
static void nine(int which, Rectangle r, float k, Color tint) {
    if (!ui_ok[which]) { DrawRectangleLinesEx(r, 1, C_LINE); return; }
    Texture2D t = ui[which]; float m = ui_margin[which], d = m * k;
    float sx[4] = { 0, m, t.width - m, t.width }, sy[4] = { 0, m, t.height - m, t.height };
    float dx[4] = { r.x, r.x + d, r.x + r.width - d, r.x + r.width }, dy[4] = { r.y, r.y + d, r.y + r.height - d, r.y + r.height };
    for (int j = 0; j < 3; j++) for (int i = 0; i < 3; i++)
        DrawTexturePro(t, (Rectangle){ sx[i], sy[j], sx[i + 1] - sx[i], sy[j + 1] - sy[j] }, (Rectangle){ dx[i], dy[j], dx[i + 1] - dx[i], dy[j + 1] - dy[j] }, (Vector2){ 0 }, 0, tint);
}

// ── fonts: Mikodacs (game headings) + Pretendard (game body, Hangul). Baked with every codepoint used.
static Font head, body;
static int *cps, ncps, capcps;
static void add_cps(const char *s) {
    for (int i = 0, len = (int)strlen(s); i < len;) {
        int sz, cp = GetCodepointNext(s + i, &sz); i += sz;
        bool seen = false; for (int k = 0; k < ncps; k++) if (cps[k] == cp) { seen = true; break; }
        if (!seen) { GROW(cps, ncps, capcps); cps[ncps++] = cp; }
    }
}
static Font load_font(const char *file, int px) {
    char p[1024]; snprintf(p, sizeof p, "%s/fonts/game/%s", pack, file);
    Font f = FileExists(p) ? LoadFontEx(p, px, cps, ncps) : GetFontDefault();
    GenTextureMipmaps(&f.texture); SetTextureFilter(f.texture, TEXTURE_FILTER_TRILINEAR);
    return f;
}
static void text(Font f, const char *s, float x, float y, float size, Color c) { DrawTextEx(f, s, (Vector2){ roundf(x), roundf(y) }, size, f.baseSize == head.baseSize ? 1 : 0, c); }
static float twidth(Font f, const char *s, float size) { return MeasureTextEx(f, s, size, f.baseSize == head.baseSize ? 1 : 0).x; }
static void text_clip(Font f, const char *s, float x, float y, float size, float maxw, Color c) {
    char b[256]; snprintf(b, sizeof b, "%s", s);
    if (twidth(f, b, size) > maxw) { int l = (int)strlen(b); while (l > 0 && twidth(f, b, size) > maxw - 10) { do { l--; } while (l > 0 && (b[l] & 0xC0) == 0x80); b[l] = 0; } strcat(b, "…"); }
    text(f, b, x, y, size, c);
}
static void upper(char *dst, const char *s, int n) {
    int o = 0;
    for (int i = 0, sz; s[i] && o < n - 5; i += sz) {
        int cp = GetCodepointNext(s + i, &sz);
        if (cp < 128) cp = toupper(cp); else if (cp >= 0x100 && cp < 0x180 && (cp & 1)) cp--;
        int bl; const char *u = CodepointToUTF8(cp, &bl); memcpy(dst + o, u, bl); o += bl;
    }
    dst[o] = 0;
}

// ── state
static bool sinner_on[13]; static int group, cursor, anchor = -1, inspect = -1, clip_i, playing = 1, fmt;
static bool want[5] = { true, true, true, false, true };  // poses, skill icons, portraits, fx, spine
static float anim_t, scroll_y; static char search[64]; static bool search_edit;
static char outdir[256];
static int *order, norder; static bool debug;

static bool has_tok(const char *list, const char *tok) { char b[512]; snprintf(b, sizeof b, "%s", list); for (char *t = strtok(b, ","); t; t = strtok(NULL, ",")) if (!strcmp(t, tok)) return true; return false; }
static bool ci_contains(const char *h, const char *n) {
    if (!*n) return true;
    for (; *h; h++) { const char *a = h, *b = n; while (*a && *b && tolower((unsigned char)*a) == tolower((unsigned char)*b)) { a++; b++; } if (!*b) return true; }
    return false;
}
static bool visible(Ident *i) {
    bool any = false; for (int k = 1; k <= 12; k++) any |= sinner_on[k];
    if (any && !sinner_on[i->nn]) return false;
    if (!*search) return true;
    if (ci_contains(i->id, search) || ci_contains(i->sinner, search) || strstr(i->sinner_kr, search) || ci_contains(i->title, search) || strstr(i->title_kr, search)) return true;
    char b[768]; snprintf(b, sizeof b, "%s,%s", i->assoc, i->keywords);
    for (char *t = strtok(b, ","); t; t = strtok(NULL, ",")) { bool k0 = kr; kr = false; bool m = ci_contains(label(t), search); kr = true; m |= strstr(label(t), search) != NULL; kr = k0; if (m) return true; }
    return false;
}

// grouped layout: rows of (header | card run); an identity in two factions appears under both
typedef struct { bool header; char text[160]; int count, first, n; } GRow;
static GRow *grows; static int ngrows;
static void build_groups(int cols) {
    static char keys[1024][160]; static int sortk[1024]; int nkeys = 0;
    int *member = malloc(sizeof(int) * nids * 8), *mkey = malloc(sizeof(int) * nids * 8), nm = 0;
    for (int i = 0; i < nids; i++) {
        if (!visible(&ids[i])) continue;
        char toks[16][160]; int nt = 0, sk[16];
        if (group == 0) { snprintf(toks[nt], 160, "%s", kr ? ids[i].sinner_kr : ids[i].sinner); sk[nt++] = ids[i].nn; }
        else if (group == 1) { snprintf(toks[nt], 160, "%s", season_name(ids[i].season)); sk[nt++] = ids[i].season < 0 ? 99999 : ids[i].season > 9000 ? 100 + ids[i].season % 100 : ids[i].season; }
        else {
            char b[512]; snprintf(b, sizeof b, "%s", ids[i].assoc);
            for (char *t = strtok(b, ","); t && nt < 16; t = strtok(NULL, ",")) { snprintf(toks[nt], 160, "%s", label(t)); sk[nt++] = 0; }
            if (!nt) { snprintf(toks[nt], 160, kr ? "소속 없음" : "No association"); sk[nt++] = 1; }
        }
        for (int t = 0; t < nt; t++) {
            int k = -1; for (int q = 0; q < nkeys; q++) if (!strcmp(keys[q], toks[t])) { k = q; break; }
            if (k < 0 && nkeys < 1024) { k = nkeys++; snprintf(keys[k], 160, "%s", toks[t]); sortk[k] = sk[t]; }
            if (k >= 0) { member[nm] = i; mkey[nm++] = k; }
        }
    }
    int ko[1024]; for (int k = 0; k < nkeys; k++) ko[k] = k;
    for (int a = 0; a < nkeys; a++) for (int b = a + 1; b < nkeys; b++) { int x = ko[a], y = ko[b];
        if (sortk[y] < sortk[x] || (sortk[y] == sortk[x] && strcmp(keys[y], keys[x]) < 0)) { ko[a] = y; ko[b] = x; } }
    free(order); order = malloc(sizeof(int) * (nm + 1)); norder = 0;
    free(grows); grows = malloc(sizeof(GRow) * (nm + nkeys + 1)); ngrows = 0;
    for (int a = 0; a < nkeys; a++) {
        int k = ko[a], start = norder;
        for (int m = 0; m < nm; m++) if (mkey[m] == k) order[norder++] = member[m];
        GRow h = { true, "", norder - start, 0, 0 }; snprintf(h.text, 160, "%s", keys[k]); grows[ngrows++] = h;
        for (int p = start; p < norder; p += cols) grows[ngrows++] = (GRow){ false, "", 0, p, (norder - p) < cols ? (norder - p) : cols };
    }
    free(member); free(mkey);
}

static int corder[64], ncorder;
static int clip_rank(const char *n) {
    const char *k[] = { "Default", "Move", "S1", "S2", "S3", "Guard", "Evade", "Parrying", "Damaged", "Dead" };
    for (int i = 0; i < 10; i++) if (strstr(n, k[i])) return i;
    return strncmp(n, "Recorded", 8) ? 10 : 11;
}
static void inspect_ident(int id) {
    if (inspect != id) { clip_i = 0; anim_t = 0; }
    inspect = id; ncorder = 0;
    for (int c = 0; c < nclips && ncorder < 64; c++) if (clips[c].ident == id) corder[ncorder++] = c;
    for (int a = 0; a < ncorder; a++) for (int b = a + 1; b < ncorder; b++)
        if (clip_rank(clips[corder[b]].name) < clip_rank(clips[corder[a]].name)) { int t = corder[a]; corder[a] = corder[b]; corder[b] = t; }
}
static void click_card(int pos) {
    int id = order[pos];
    if (IsKeyDown(KEY_LEFT_SHIFT) && anchor >= 0) { int a = anchor < pos ? anchor : pos, b = anchor < pos ? pos : anchor; for (int p = a; p <= b; p++) ids[order[p]].sel = true; }
    else if (IsKeyDown(KEY_LEFT_CONTROL)) ids[id].sel = !ids[id].sel;
    if (!IsKeyDown(KEY_LEFT_SHIFT)) anchor = pos;
    cursor = pos; inspect_ident(id);
}
static void brush(Rectangle r, unsigned char a) {
    if (ui_ok[UI_BRUSH]) DrawTexturePro(ui[UI_BRUSH], (Rectangle){ 0, 0, ui[UI_BRUSH].width, ui[UI_BRUSH].height }, r, (Vector2){ 0 }, 0, (Color){ 255, 255, 255, a });
    else DrawRectangleRec(r, (Color){ 152, 0, 0, a });
}
static bool hit(Rectangle r) { return CheckCollisionPointRec(GetMousePosition(), r); }
static bool clicked(Rectangle r) { return hit(r) && IsMouseButtonPressed(MOUSE_BUTTON_LEFT); }
// the game's diamond checkbox
static void diamond(float x, float y, float s, bool on) {
    draw_fit(ui_ok[UI_CHECK] ? &ui[UI_CHECK] : NULL, (Rectangle){ x, y, s, s }, C_CREAM);
    if (on) draw_fit(ui_ok[UI_TICK] ? &ui[UI_TICK] : NULL, (Rectangle){ x + s * .22f, y + s * .22f, s * .56f, s * .56f }, C_ORANGE);
}
// a text toggle: cream when on, dim otherwise, orange rule under the active one
static bool toggle_text(Font f, const char *s, float x, float y, float size, bool on) {
    float w = twidth(f, s, size); Rectangle r = { x - 4, y - 3, w + 8, size + 8 };
    text(f, s, x, y, size, on ? C_CREAM : hit(r) ? C_TEXT : C_DIM);
    if (on) DrawRectangle(x, y + size + 3, w, 2, C_CRIMSON);
    return clicked(r);
}

int main(int argc, char **argv) {
    const char *env = getenv("LIMBEX_PACK");
    snprintf(pack, sizeof pack, "%s", env ? env : argc > 1 ? argv[1] : "proto-data");
    snprintf(outdir, sizeof outdir, "%s/LimbusExtract", getenv("HOME") ? getenv("HOME") : ".");
    tsv("identities.tsv", on_ident); tsv("frames.tsv", on_frame); tsv("labels.tsv", on_label);

    SetConfigFlags(FLAG_WINDOW_RESIZABLE | FLAG_MSAA_4X_HINT | FLAG_VSYNC_HINT);
    InitWindow(1440, 900, "limbex");
    SetTargetFPS(60); SetExitKey(KEY_NULL);
    for (int k = 0; k < UI_N; k++) {
        char p[1024]; snprintf(p, sizeof p, "%s/ui/%s.png", pack, ui_files[k]);
        if ((ui_ok[k] = FileExists(p))) { ui[k] = LoadTexture(p); GenTextureMipmaps(&ui[k]); SetTextureFilter(ui[k], TEXTURE_FILTER_TRILINEAR); }
    }
    for (int c = 32; c < 127; c++) { GROW(cps, ncps, capcps); cps[ncps++] = c; }
    add_cps("…·ōūŌŪ—–’한국어검색내보내기폴더압축파일선택됨식별자시즌소속기본미분류콜라보발푸르기스없음포즈스킬아이콘초상이펙트스파인정렬수감자전체");
    for (int i = 0; i < nids; i++) { add_cps(ids[i].sinner_kr); add_cps(ids[i].title_kr); add_cps(ids[i].title); add_cps(ids[i].sinner); }
    for (int i = 0; i < nlabels; i++) { add_cps(labels[i].kr); add_cps(labels[i].en); }
    head = load_font("Mikodacs.otf", 48); body = load_font("Pretendard-Regular.ttf", 30);

    const char *demo = getenv("LIMBEX_DEMO");
    if (demo) {
        const char *pick[] = { "10813", "10808", "10715", "10716", "10106", "10117", "10814", "10703" };
        for (int k = 0; k < 8; k++) { int i = find_ident(pick[k]); if (i >= 0) ids[i].sel = true; }
        inspect_ident(find_ident("10813")); playing = 0; anim_t = 0.55f;
        for (int q = 0; q < ncorder; q++) if (clip_rank(clips[corder[q]].name) == 4) clip_i = q;
        debug = !strcmp(demo, "3");
        if (!strcmp(demo, "2")) { kr = true; group = 2; sinner_on[8] = sinner_on[7] = true; }
    }

    while (!WindowShouldClose()) {
        loads = 0;
        int W = GetScreenWidth(), H = GetScreenHeight();
        const float TOP = 92, RIGHTW = 420, BOT = 64, PAD = 14;
        Rectangle grid = { PAD, TOP, W - RIGHTW - PAD * 2, H - TOP - BOT - PAD };
        const float CW = 132, CH = 196, GAP = 8, HH = 34;
        int cols = (int)((grid.width - 24 + GAP) / (CW + GAP)); if (cols < 1) cols = 1;
        build_groups(cols);
        if (cursor >= norder) cursor = norder ? norder - 1 : 0;

        // keyboard
        if (search_edit) {
            int ch; while ((ch = GetCharPressed())) { int l = (int)strlen(search); int sz; const char *u = CodepointToUTF8(ch, &sz); if (l + sz < 63) { memcpy(search + l, u, sz); search[l + sz] = 0; } }
            if (IsKeyPressed(KEY_BACKSPACE) || IsKeyPressedRepeat(KEY_BACKSPACE)) { int l = (int)strlen(search); while (l > 0 && (search[--l] & 0xC0) == 0x80) {} search[l] = 0; }
            if (IsKeyPressed(KEY_ENTER) || IsKeyPressed(KEY_ESCAPE)) search_edit = false;
        } else if (norder) {
            int mv = 0;
            if (IsKeyPressed(KEY_RIGHT)) mv = 1; if (IsKeyPressed(KEY_LEFT)) mv = -1;
            if (IsKeyPressed(KEY_DOWN)) mv = cols; if (IsKeyPressed(KEY_UP)) mv = -cols;
            if (mv) { int old = cursor; cursor += mv; if (cursor < 0) cursor = 0; if (cursor >= norder) cursor = norder - 1;
                if (IsKeyDown(KEY_LEFT_SHIFT)) for (int p = old < cursor ? old : cursor; p <= (old < cursor ? cursor : old); p++) ids[order[p]].sel = true;
                inspect_ident(order[cursor]); }
            if (IsKeyPressed(KEY_SPACE)) ids[order[cursor]].sel = !ids[order[cursor]].sel;
            if (IsKeyPressed(KEY_ESCAPE)) for (int i = 0; i < nids; i++) ids[i].sel = false;
            if (IsKeyDown(KEY_LEFT_CONTROL) && IsKeyPressed(KEY_A)) for (int p = 0; p < norder; p++) ids[order[p]].sel = true;
            if (IsKeyPressed(KEY_SLASH)) search_edit = true;
        }

        BeginDrawing();
        ClearBackground(C_INK);
        // faint warm vignette like the formation screen
        DrawRectangleGradientV(0, 0, W, H, (Color){ 24, 20, 16, 255 }, C_INK);

        // ── header: wordmark, sinners, grouping, search, language
        text(head, "LIMBEX", PAD + 2, 14, 30, C_CREAM);
        float sx = PAD + 2 + twidth(head, "LIMBEX", 30) + 28;
        for (int nn = 1; nn <= 12; nn++) {
            const char *nm = ""; for (int i = 0; i < nids; i++) if (ids[i].nn == nn) { nm = kr ? ids[i].sinner_kr : ids[i].sinner; break; }
            char u[64]; upper(u, nm, 64);
            Font f = kr ? body : head; float sz = kr ? 15 : 14;
            if (toggle_text(f, u, sx, 24, sz, sinner_on[nn])) {
                if (!IsKeyDown(KEY_LEFT_CONTROL)) { bool was = sinner_on[nn]; memset(sinner_on, 0, sizeof sinner_on); sinner_on[nn] = !was; }
                else sinner_on[nn] = !sinner_on[nn];
                scroll_y = 0;
            }
            sx += twidth(f, u, sz) + 18;
        }
        if (toggle_text(body, kr ? "EN" : "한국어", W - PAD - 40, 24, 14, false)) kr = !kr;

        float gy = 62;
        DrawLine(PAD, gy - 8, W - PAD, gy - 8, C_LINE);
        const char *gl[3] = { kr ? "수감자" : "SINNER", kr ? "시즌" : "SEASON", kr ? "소속" : "ASSOCIATION" };
        float gx = PAD + 2;
        for (int g = 0; g < 3; g++) { Font f = kr ? body : head; if (toggle_text(f, gl[g], gx, gy, 13, group == g)) { group = g; scroll_y = 0; } gx += twidth(f, gl[g], 13) + 20; }
        Rectangle sr = { gx + 20, gy - 5, 260, 24 };
        DrawRectangleRec(sr, (Color){ 0, 0, 0, 140 }); DrawRectangleLinesEx(sr, 1, search_edit ? C_ORANGE : C_LINE);
        if (*search || search_edit) text(body, search, sr.x + 8, sr.y + 4, 15, C_TEXT); else text(body, kr ? "검색  /" : "search  /", sr.x + 8, sr.y + 4, 15, C_DIM);
        if (search_edit && fmodf(GetTime(), 1) < .5f) DrawRectangle(sr.x + 9 + twidth(body, search, 15), sr.y + 5, 1, 15, C_CREAM);
        if (IsMouseButtonPressed(MOUSE_BUTTON_LEFT)) search_edit = hit(sr);
        char cnt[64]; int uniq = 0; for (int i = 0; i < nids; i++) uniq += visible(&ids[i]);
        snprintf(cnt, 64, kr ? "%d / %d" : "%d of %d", uniq, nids); text(body, cnt, sr.x + sr.width + 12, gy - 1, 14, C_DIM);

        // ── identity grid
        float total = 0; for (int r = 0; r < ngrows; r++) total += grows[r].header ? HH : CH + GAP;
        if (hit(grid)) scroll_y -= GetMouseWheelMove() * 90;
        if (scroll_y > total - grid.height) scroll_y = total - grid.height; if (scroll_y < 0) scroll_y = 0;
        // keep the keyboard cursor on screen
        { float yy = 0; for (int r = 0; r < ngrows; r++) { GRow *g = &grows[r]; float h = g->header ? HH : CH + GAP;
            if (!g->header && cursor >= g->first && cursor < g->first + g->n && (IsKeyPressed(KEY_DOWN) || IsKeyPressed(KEY_UP))) {
                if (yy < scroll_y) scroll_y = yy - HH; if (yy + CH > scroll_y + grid.height) scroll_y = yy + CH - grid.height; }
            yy += h; } }
        BeginScissorMode((int)grid.x, (int)grid.y, (int)grid.width, (int)grid.height);
        float yy = grid.y - scroll_y;
        for (int r = 0; r < ngrows; r++) {
            GRow *g = &grows[r]; float h = g->header ? HH : CH + GAP;
            if (yy + h < grid.y || yy > grid.y + grid.height) { yy += h; continue; }
            if (g->header) {
                brush((Rectangle){ grid.x - 4, yy + 4, 360, 26 }, 230);
                char u[160]; upper(u, g->text, 160); bool latin = !(u[0] & 0x80);
                text(latin && !kr ? head : body, u, grid.x + 10, yy + 9, latin && !kr ? 15 : 16, C_CREAM);
            } else for (int c = 0; c < g->n; c++) {
                int pos = g->first + c; Ident *i = &ids[order[pos]];
                Rectangle cr = { grid.x + c * (CW + GAP), yy, CW, CH };
                bool hot = hit(cr) && hit(grid);
                DrawRectangleRec(cr, (Color){ 16, 13, 11, 255 });
                Rectangle art = { cr.x + 1, cr.y + 1, cr.width - 2, 132 };
                draw_cover(tex(i->thumb), art);
                DrawRectangleGradientV(art.x, art.y + art.height - 40, art.width, 40, (Color){ 0, 0, 0, 0 }, (Color){ 10, 8, 6, 230 });
                // rarity the way the game writes it: 0 / 00 / 000
                char rk[4] = "000"; rk[i->rank < 1 ? 1 : i->rank > 3 ? 3 : i->rank] = 0;
                text(head, rk, art.x + 5, art.y + 4, 14, i->rank >= 3 ? C_ORANGE : C_CREAM);
                const char *sn = kr ? i->sinner_kr : i->sinner; char su[48]; upper(su, sn, 48);
                text(kr ? body : head, su, art.x + 6, art.y + art.height - 18, kr ? 13 : 11, C_CREAM);
                // title: two lines, wrapped on spaces
                const char *t = kr && *i->title_kr ? i->title_kr : i->title; char l1[128] = "", l2[128] = ""; float tw = cr.width - 16;
                { const char *sp = t, *cut = NULL; char tmp[128];
                  while ((sp = strchr(sp, ' '))) { int n = (int)(sp - t); snprintf(tmp, sizeof tmp, "%.*s", n, t); if (twidth(body, tmp, 13) > tw) break; cut = sp; sp++; }
                  if (twidth(body, t, 13) <= tw || !cut) snprintf(l1, sizeof l1, "%s", t); else { snprintf(l1, sizeof l1, "%.*s", (int)(cut - t), t); snprintf(l2, sizeof l2, "%s", cut + 1); } }
                text_clip(body, l1, cr.x + 8, art.y + art.height + 6, 13, tw, C_TEXT);
                text_clip(body, l2, cr.x + 8, art.y + art.height + 22, 13, tw, C_TEXT);
                text(body, i->id, cr.x + 8, cr.y + CH - 20, 11, C_DIM);
                DrawRectangleLinesEx(cr, 1, hot || i->sel ? C_BRONZE : C_LINE);
                if (i->sel) { nine(UI_FOCUS, (Rectangle){ cr.x - 6, cr.y - 6, cr.width + 12, cr.height + 12 }, .42f, WHITE); diamond(cr.x + cr.width - 26, cr.y + CH - 26, 18, true); }
                else if (hot) nine(UI_HOVER, (Rectangle){ cr.x - 3, cr.y - 3, cr.width + 6, cr.height + 6 }, .5f, (Color){ 255, 255, 255, 170 });
                if (inspect == order[pos]) DrawRectangle(cr.x + 8, cr.y + CH - 4, cr.width - 16, 2, C_CREAM);
                if (pos == cursor && !hot && !i->sel) DrawRectangleLinesEx(cr, 1, C_CREAM);
                if (hot && IsMouseButtonPressed(MOUSE_BUTTON_LEFT)) {
                    static double last; static int last_pos = -1;
                    if (pos == last_pos && GetTime() - last < 0.35) i->sel = !i->sel; else click_card(pos);
                    last = GetTime(); last_pos = pos;
                }
            }
            yy += h;
        }
        EndScissorMode();
        if (total > grid.height) { float k = grid.height / total; DrawRectangle(grid.x + grid.width - 3, grid.y + scroll_y * k, 3, grid.height * k, C_CRIMSON); }

        // ── inspector
        Rectangle R = { W - RIGHTW - PAD + 6, TOP - 6, RIGHTW, H - TOP - BOT - PAD + 6 };
        nine(UI_PANEL, R, .6f, WHITE);
        if (inspect >= 0) {
            Ident *i = &ids[inspect]; float x = R.x + 22, y = R.y + 20, w = R.width - 44;
            char su[64]; upper(su, kr ? i->sinner_kr : i->sinner, 64);
            brush((Rectangle){ x - 10, y - 5, fmaxf(160, twidth(kr ? body : head, su, kr ? 15 : 13) + 60), 24 }, 255);
            text(kr ? body : head, su, x, y, kr ? 15 : 13, C_CREAM);
            char meta[96]; snprintf(meta, 96, "%s · %s", i->id, season_name(i->season));
            text(body, meta, x + w - twidth(body, meta, 13), y, 13, C_DIM);
            text_clip(body, kr && *i->title_kr ? i->title_kr : i->title, x, y + 20, 21, w, C_CREAM);
            text_clip(body, kr ? i->title : i->title_kr, x, y + 46, 14, w, C_DIM);
            // association + traits from the game's own keyword table
            float cx = x, cy = y + 70; char b[768]; snprintf(b, sizeof b, "%s,%s", i->assoc, i->keywords);
            for (char *t = strtok(b, ","); t; t = strtok(NULL, ",")) {
                if (!strcmp(t, "SMALL") || !strcmp(t, "BASE_APPEARANCE")) continue;
                const char *l = label(t); float tw2 = twidth(body, l, 13);
                if (cx + tw2 > x + w) { cx = x; cy += 18; }
                text(body, l, cx, cy, 13, has_tok(i->assoc, t) ? C_CREAM : C_DIM); cx += tw2 + 14;
            }
            cy += 28;
            // battle animation, decoded from the game's AnimationClips
            int nc = ncorder;
            Rectangle stg = { x - 6, cy, w + 12, fmaxf(260, R.y + R.height - cy - 140) };
            nine(UI_INSET, stg, 1, WHITE);
            if (nc) {
                if (clip_i >= nc) clip_i = 0;
                Clip *cl = &clips[corder[clip_i]]; Frame *fr = &frames[cl->first];
                float dur = fr[cl->count - 1].t + 0.15f;
                if (playing) anim_t = fmodf(anim_t + GetFrameTime(), dur);
                int k = 0; for (int q = 0; q < cl->count; q++) if (fr[q].t <= anim_t) k = q;
                float maxh = 1; for (int q = 0; q < cl->count; q++) { float hq = fmaxf(fr[q].h, fr[q].py); if (hq > maxh) maxh = hq; }
                float sc = fminf((stg.height - 70) / maxh, 1), base = stg.y + stg.height - 42, mid = stg.x + stg.width / 2;
                DrawEllipse(mid, base, 70, 9, (Color){ 0, 0, 0, 120 });
                Texture2D *t = tex(fr[k].sprite);
                if (t) { BeginScissorMode((int)stg.x + 2, (int)stg.y + 2, (int)stg.width - 4, (int)stg.height - 4);
                    DrawTexturePro(*t, (Rectangle){ 0, 0, t->width, t->height }, (Rectangle){ mid - fr[k].px * sc, base - fr[k].py * sc, fr[k].w * sc, fr[k].h * sc }, (Vector2){ 0 }, 0, WHITE);
                    EndScissorMode(); }
                // clip name with < > and frame position; click the stage to pause
                const char *nm = strrchr(cl->name, '_') ? strrchr(cl->name, '_') + 1 : cl->name;  // drop the internal rig prefix
                float ny = stg.y + stg.height - 28;
                Rectangle pv = { stg.x + 10, ny - 2, 20, 20 }, nx = { stg.x + stg.width - 30, ny - 2, 20, 20 };
                text(head, "<", pv.x + 5, ny, 15, hit(pv) ? C_ORANGE : C_CREAM); text(head, ">", nx.x + 5, ny, 15, hit(nx) ? C_ORANGE : C_CREAM);
                if (clicked(pv)) { clip_i = (clip_i + nc - 1) % nc; anim_t = 0; } if (clicked(nx)) { clip_i = (clip_i + 1) % nc; anim_t = 0; }
                char cn[96]; snprintf(cn, 96, "%s   %d/%d", nm, k + 1, cl->count);
                text(body, cn, mid - twidth(body, cn, 13) / 2, ny + 1, 13, C_TEXT);
                if (clicked((Rectangle){ stg.x, stg.y, stg.width, stg.height - 36 })) playing = !playing;
                if (!playing) text(body, kr ? "일시정지" : "paused", stg.x + 12, stg.y + 10, 12, C_DIM);
            } else text(body, kr ? "전투 애니메이션 없음" : "no battle animation", stg.x + 12, stg.y + 12, 13, C_DIM);
            cy += stg.height + 18;
            // what an export of this identity contains (counts from the extraction, not estimates)
            const char *kn[5] = { kr ? "포즈" : "Poses", kr ? "스킬 아이콘" : "Skill icons", kr ? "초상" : "Portraits", kr ? "이펙트" : "Effects", kr ? "스파인" : "Spine rigs" };
            int kv[5] = { i->poses, i->icons, i->portraits, i->fx, i->spine };
            for (int q = 0; q < 5; q++) {
                char v[16]; snprintf(v, 16, "%d", kv[q]);
                text(body, kn[q], x, cy, 14, kv[q] ? C_TEXT : C_DIM); text(body, v, x + 140 - twidth(body, v, 14), cy, 14, kv[q] ? C_CREAM : C_DIM);
                cy += 20;
            }
        } else text(body, kr ? "인격을 선택하세요" : "Pick an identity", R.x + 22, R.y + 22, 15, C_DIM);

        // ── export bar
        float by = H - BOT + 6;
        DrawLine(PAD, by - 6, W - PAD, by - 6, C_LINE);
        int nsel = 0, files = 0, per[13] = { 0 };
        for (int i = 0; i < nids; i++) if (ids[i].sel) { nsel++; per[ids[i].nn]++;
            int kv[5] = { ids[i].poses, ids[i].icons, ids[i].portraits, ids[i].fx, ids[i].spine }; for (int q = 0; q < 5; q++) if (want[q]) files += kv[q]; }
        char sel[256]; int o = snprintf(sel, sizeof sel, kr ? "%d개 선택" : "%d selected", nsel);
        for (int nn = 1, shown = 0; nn <= 12 && o < 200; nn++) if (per[nn]) { const char *nm = ""; for (int i = 0; i < nids; i++) if (ids[i].nn == nn) { nm = kr ? ids[i].sinner_kr : ids[i].sinner; break; }
            o += snprintf(sel + o, sizeof sel - o, "%s%s %d", shown++ ? ", " : "   ", nm, per[nn]); }
        text(body, sel, PAD + 2, by + 4, 15, nsel ? C_ROSE : C_DIM);
        if (nsel) text(body, kr ? "esc 해제" : "esc clears", PAD + 2, by + 26, 12, C_DIM);
        // contents
        const char *kn[5] = { kr ? "포즈" : "Poses", kr ? "아이콘" : "Icons", kr ? "초상" : "Portraits", kr ? "이펙트" : "Effects", kr ? "스파인" : "Spine" };
        float ex = W * 0.36f;
        for (int q = 0; q < 5; q++) { Rectangle cr = { ex, by + 2, twidth(body, kn[q], 14) + 26, 22 };
            diamond(ex, by + 3, 18, want[q]); text(body, kn[q], ex + 22, by + 4, 14, want[q] ? C_TEXT : C_DIM);
            if (clicked(cr)) want[q] = !want[q]; ex += cr.width + 12; }
        // output
        ex += 14; const char *fm[2] = { kr ? "폴더" : "Folder", "ZIP" };
        for (int q = 0; q < 2; q++) { if (toggle_text(q ? head : body, fm[q], ex, by + 4, q ? 13 : 14, fmt == q)) fmt = q; ex += twidth(q ? head : body, fm[q], 14) + 16; }
        Rectangle btn = { W - PAD - 170, by - 2, 170, 42 };
        text_clip(body, outdir, ex + 10, by + 5, 13, btn.x - ex - 24, C_DIM);
        char nf[64]; snprintf(nf, 64, kr ? "파일 %d개" : "%d files", files); if (nsel) text(body, nf, ex + 10, by + 24, 12, C_DIM);
        nine(UI_REDBTN, btn, .6f, nsel ? (hit(btn) ? (Color){ 255, 200, 190, 255 } : WHITE) : (Color){ 110, 110, 110, 160 });
        const char *bl = kr ? "내보내기" : "EXPORT"; Font bf = kr ? body : head;
        text(bf, bl, btn.x + (btn.width - twidth(bf, bl, 17)) / 2, btn.y + 12, 17, nsel ? C_CREAM : C_DIM);
        if (IsKeyPressed(KEY_F1)) debug = !debug;
        if (debug) {
            static char lines[12][200]; static int nl = -1;
            if (nl < 0) {  // run the checks once
                nl = 0; const char *home = getenv("HOME") ? getenv("HOME") : "", *g = getenv("LIMBEX_GAME"), *c = getenv("LIMBEX_CACHE"); char p[1024];
                snprintf(p, sizeof p, "%s/.steam/steam/steamapps/libraryfolders.vdf", home);
                snprintf(lines[nl++], 200, "steam library list  %s", FileExists(p) ? p : "not found");
                if (g) { snprintf(p, sizeof p, "%s/LimbusCompany_Data", g); snprintf(lines[nl++], 200, "game  %s  %s", g, DirectoryExists(p) ? "ok" : "LimbusCompany_Data missing"); }
                else snprintf(lines[nl++], 200, "game  (LIMBEX_GAME not set)");
                if (c) { FilePathList l = LoadDirectoryFiles(c); snprintf(lines[nl++], 200, "cache  %s  %u entries", c, l.count); UnloadDirectoryFiles(l); }
                else snprintf(lines[nl++], 200, "cache  (LIMBEX_CACHE not set)");
                snprintf(lines[nl++], 200, "data pack  %s", pack);
                snprintf(lines[nl++], 200, "identities %d   clips %d   frames %d   labels %d", nids, nclips, nframes, nlabels);
                int nui = 0; for (int k = 0; k < UI_N; k++) nui += ui_ok[k];
                snprintf(lines[nl++], 200, "game ui sprites %d/%d   fonts %s, %s", nui, UI_N, head.baseSize == 48 ? "Mikodacs" : "default", body.baseSize == 30 ? "Pretendard" : "default");
            }
            Rectangle d = { PAD, H - BOT - 30 - 20 * (nl + 1), 620, 20 * (nl + 1) + 16 };
            DrawRectangleRec(d, (Color){ 0, 0, 0, 225 }); DrawRectangleLinesEx(d, 1, C_CRIMSON);
            for (int k = 0; k < nl; k++) text(body, lines[k], d.x + 10, d.y + 8 + 20 * k, 13, C_TEXT);
            char f[64]; snprintf(f, 64, "%d fps   %dx%d", GetFPS(), W, H); text(body, f, d.x + 10, d.y + 8 + 20 * nl, 13, C_DIM);
        }
        EndDrawing();
    }
    CloseWindow();
    return 0;
}
