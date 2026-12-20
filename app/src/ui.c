#include <ctype.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "fsutf8.h"
#include "proc.h"
#include "ui.h"
extern double bench_tex_ms;  // bench.c
static void tex_evict(void); static void tex_pump(void); static unsigned frame_no;  // texture cache, below

int lang;
Font F_HEAD, F_BODY;
bool skin_game;
static Font f_kr, f_jp;
static Texture2D ui[UI_N]; static bool ui_ok[UI_N];
static const char *ui_files[UI_N] = {"back_frame", "FormationPanel", "FormationPanelBtn", "FormationPanelBtn_hover",
    "FormationPanelBtn_focused", "sub-title", "popup_inner_bg", "checkbox", "icon_check", "tooltip_title",
    "New_MainUI_PersonalityList_2_39"};
static const int ui_margin[UI_N] = {26, 22, 20, 22, 30, 0, 8, 0, 0, 0, 16};  // 9-slice border in source pixels
static char head_path[1024], kr_path[1024], jp_path[1024];
static int *cps, ncps, capcps; static bool cps_dirty; static double last_bake;
static unsigned char seen_cp[0x110000 / 8];  // which codepoints are already queued for baking
static int layer_now, layer_top;

const char *lang_key(void) { return lang == 1 ? "kr" : lang == 2 ? "jp" : "en"; }

void ui_need(const char *s) {
    if (!s) return;
    for (int i = 0, len = (int)strlen(s); i < len;) {
        int sz, cp = GetCodepointNext(s + i, &sz); i += sz;
        if (cp < 32 || cp >= 0x110000 || seen_cp[cp >> 3] & (1 << (cp & 7))) continue;
        seen_cp[cp >> 3] |= 1 << (cp & 7);
        if (ncps == capcps) cps = realloc(cps, (capcps = capcps ? capcps * 2 : 512) * sizeof *cps);
        cps[ncps++] = cp; cps_dirty = true;
    }
}

static Font bake(const char *path, int px) {
    Font f = *path ? LoadFontUtf8(path, px, cps, ncps) : GetFontDefault();
    if (f.texture.id != GetFontDefault().texture.id) { GenTextureMipmaps(&f.texture); SetTextureFilter(f.texture, TEXTURE_FILTER_TRILINEAR); }
    return f;
}
static void unload(Font *f) { if (f->texture.id && f->texture.id != GetFontDefault().texture.id) UnloadFont(*f); }

static void rebake(void) {
    float dpi = fmaxf(GetWindowScaleDPI().x, 1);  // bake at device pixels so HiDPI text stays sharp
    if (f_jp.texture.id != f_kr.texture.id) unload(&f_jp);  // f_jp aliases f_kr when there is no JP font
    unload(&F_HEAD); unload(&f_kr);
    F_HEAD = bake(head_path, (int)(48 * dpi));
    f_kr = bake(kr_path, (int)(32 * dpi));
    f_jp = *jp_path ? bake(jp_path, (int)(32 * dpi)) : f_kr;
    cps_dirty = false; last_bake = now_s();
}

static int first_existing(char *out, const char *a, const char *b, const char *c) {
    const char *opts[3] = {a, b, c};
    for (int i = 0; i < 3; i++) if (opts[i] && FileExists(opts[i])) { snprintf(out, 1024, "%s", opts[i]); return 1; }
    out[0] = 0;
    return 0;
}

void ui_load_skin(const char *skin, const char *fallback) {
    char p[1024], q[1024], r[1024];
    int n = 0;
    for (int k = 0; k < UI_N; k++) {
        if (ui_ok[k]) UnloadTexture(ui[k]);
        snprintf(p, sizeof p, "%s/ui/%s.png", skin, ui_files[k]);
        ui[k] = LoadTextureUtf8(p);
        if ((ui_ok[k] = ui[k].id != 0)) { GenTextureMipmaps(&ui[k]); SetTextureFilter(ui[k], TEXTURE_FILTER_TRILINEAR); n++; }
    }
    snprintf(p, sizeof p, "%s/fonts/Mikodacs.otf", skin); snprintf(q, sizeof q, "%s/fonts/Mikodacs.ttf", skin);
    first_existing(head_path, p, q, NULL);
    snprintf(p, sizeof p, "%s/fonts/Pretendard-Regular.otf", skin); snprintf(q, sizeof q, "%s/fonts/Pretendard-Regular.ttf", skin);
    snprintf(r, sizeof r, "%s/Pretendard-Regular.otf", fallback);
    first_existing(kr_path, p, q, r);
    snprintf(p, sizeof p, "%s/fonts/HigashiOme-Gothic-C-1.3.ttf", skin); snprintf(q, sizeof q, "%s/fonts/HigashiOme-Gothic-C-1.3.otf", skin);
    first_existing(jp_path, p, q, NULL);
    if (!*head_path) snprintf(head_path, sizeof head_path, "%s", kr_path);  // fallback: Pretendard for headings too
    skin_game = n == UI_N && *head_path;
    for (int c = 32; c < 127; c++) ui_need((char[2]){(char)c, 0});
    ui_need("…·—–’←→ōūŌŪ");
    rebake();
}

float UI_S = 1;  // UI scale: the window's display scale (Windows/Linux); macOS scales through raylib's HiDPI mode
int ui_w(void) { return (int)(GetScreenWidth() / UI_S); }
int ui_h(void) { return (int)(GetScreenHeight() / UI_S); }
void ui_scissor(float x, float y, float w, float h) {
    BeginScissorMode((int)(x * UI_S), (int)(y * UI_S), (int)(w * UI_S), (int)(h * UI_S));
}

void ui_frame(void) {
    // raylib 5.5's HiDPI mode on Windows mishandles moving between monitors of different scales (layout cut off,
    // clicks off target). We draw in real pixels and scale ourselves: layout in logical units = pixels / UI_S, one
    // camera zoom per frame, mouse scaled back, glyphs re-baked when the scale changes.
    static float was = 0;
#if !defined(__APPLE__)
    float s = getenv("LIMBEX_UI_SCALE") ? (float)atof(getenv("LIMBEX_UI_SCALE")) : GetWindowScaleDPI().x;  // override: testing
    UI_S = s >= 0.5f ? s : 1;
#endif
    if (UI_S != was) {
        SetMouseScale(1.0f / UI_S, 1.0f / UI_S);
        if (was) cps_dirty = true, last_bake = 0;  // re-bake below, at the new scale
        was = UI_S;
    }
    if (cps_dirty && now_s() - last_bake > 0.4) rebake();
    F_BODY = lang == 2 ? f_jp : f_kr;
    frame_no++;
    tex_evict();
    tex_pump();
    layer_top = 0;
}

static bool is_head(Font f) { return f.texture.id == F_HEAD.texture.id && f.texture.id != f_kr.texture.id; }
// every drawn string registers its characters (new ones get baked shortly); kana/kanji go to the JP font
static Font pick(Font f, const char *s) {  // Pretendard has no kana/kanji, HigashiOme has no Hangul
    ui_need(s);
    if (f_jp.texture.id == f_kr.texture.id || (f.texture.id != f_kr.texture.id && f.texture.id != f_jp.texture.id)) return f;
    for (int i = 0, sz; s[i]; i += sz) {
        int cp = GetCodepointNext(s + i, &sz);
        if ((cp >= 0x3040 && cp <= 0x30FF) || (cp >= 0x4E00 && cp <= 0x9FFF)) return f_jp;
        if (cp >= 0xAC00 && cp <= 0xD7A3) return f_kr;
    }
    return f;
}
void text(Font f, const char *s, float x, float y, float size, Color c) {
    f = pick(f, s);
    DrawTextEx(f, s, (Vector2){roundf(x), roundf(y)}, size, is_head(f) ? 1 : 0, c);
}
float twidth(Font f, const char *s, float size) { f = pick(f, s); return MeasureTextEx(f, s, size, is_head(f) ? 1 : 0).x; }
void text_clip(Font f, const char *s, float x, float y, float size, float maxw, Color c) {
    char b[512]; snprintf(b, sizeof b, "%s", s);
    if (twidth(f, b, size) > maxw) {
        int l = (int)strlen(b);
        while (l > 0 && twidth(f, b, size) > maxw - 10) { do l--; while (l > 0 && (b[l] & 0xC0) == 0x80); b[l] = 0; }
        strcat(b, "…");
    }
    text(f, b, x, y, size, c);
}
int text_wrap(Font f, const char *s, float x, float y, float size, float maxw, float lh, Color c) {
    char line[512] = ""; int lines = 0;
    const char *w = s;
    while (*w) {
        const char *sp = w; while (*sp && *sp != ' ' && *sp != '\n') sp++;
        char tryl[512]; snprintf(tryl, sizeof tryl, "%s%s%.*s", line, *line ? " " : "", (int)(sp - w), w);
        if (*line && twidth(f, tryl, size) > maxw) { text(f, line, x, y + lines++ * lh, size, c); snprintf(line, sizeof line, "%.*s", (int)(sp - w), w); }
        else snprintf(line, sizeof line, "%s", tryl);
        if (*sp == '\n') { text(f, line, x, y + lines++ * lh, size, c); line[0] = 0; }
        w = *sp ? sp + 1 : sp;
    }
    if (*line) text(f, line, x, y + lines++ * lh, size, c);
    return lines;
}
void upper(char *dst, const char *s, int n) {
    int o = 0;
    for (int i = 0, sz; s[i] && o < n - 5; i += sz) {
        int cp = GetCodepointNext(s + i, &sz);
        if (cp < 128) cp = toupper(cp); else if (cp >= 0x100 && cp < 0x180 && (cp & 1)) cp--;
        int bl; const char *u = CodepointToUTF8(cp, &bl); memcpy(dst + o, u, bl); o += bl;
    }
    dst[o] = 0;
}
Font head_or_body(const char *s) {  // Mikodacs covers Latin incl. accents (RYŌSHŪ); Hangul/kana go to the body font
    if (lang) return F_BODY;
    for (int i = 0, sz; s[i]; i += sz) if (GetCodepointNext(s + i, &sz) > 0x17F) return F_BODY;
    return F_HEAD;
}

void nine(int which, Rectangle r, float k, Color tint) {
    if (!ui_ok[which]) { DrawRectangleLinesEx(r, 1, which == UI_REDBTN ? C_CRIMSON : C_LINE); if (which == UI_REDBTN) DrawRectangleRec(r, (Color){80, 0, 0, tint.a}); return; }
    Texture2D t = ui[which]; float m = ui_margin[which], d = m * k;
    float sx[4] = {0, m, t.width - m, t.width}, sy[4] = {0, m, t.height - m, t.height};
    float dx[4] = {r.x, r.x + d, r.x + r.width - d, r.x + r.width}, dy[4] = {r.y, r.y + d, r.y + r.height - d, r.y + r.height};
    for (int j = 0; j < 3; j++)
        for (int i = 0; i < 3; i++)
            DrawTexturePro(t, (Rectangle){sx[i], sy[j], sx[i + 1] - sx[i], sy[j + 1] - sy[j]},
                           (Rectangle){dx[i], dy[j], dx[i + 1] - dx[i], dy[j + 1] - dy[j]}, (Vector2){0}, 0, tint);
}
void brush(Rectangle r, unsigned char a) {
    if (ui_ok[UI_BRUSH]) DrawTexturePro(ui[UI_BRUSH], (Rectangle){0, 0, ui[UI_BRUSH].width, ui[UI_BRUSH].height}, r, (Vector2){0}, 0, (Color){255, 255, 255, a});
    else DrawRectangleRec(r, (Color){152, 0, 0, a});
}
void draw_fit(Texture2D *t, Rectangle r, Color tint) {
    if (!t) return;
    float k = fminf(r.width / t->width, r.height / t->height);
    DrawTexturePro(*t, (Rectangle){0, 0, t->width, t->height},
                   (Rectangle){r.x + (r.width - t->width * k) / 2, r.y + (r.height - t->height * k) / 2, t->width * k, t->height * k}, (Vector2){0}, 0, tint);
}
void draw_cover(Texture2D *t, Rectangle r) {  // crop to cover r, keeping the top (portraits)
    if (!t) return;
    float k = fmaxf(r.width / t->width, r.height / t->height), sw = r.width / k, sh = r.height / k;
    DrawTexturePro(*t, (Rectangle){(t->width - sw) / 2, 0, sw, sh}, r, (Vector2){0}, 0, WHITE);
}
void diamond(float x, float y, float s, bool on) {
    if (ui_ok[UI_CHECK]) draw_fit(&ui[UI_CHECK], (Rectangle){x, y, s, s}, C_CREAM);
    else DrawPoly((Vector2){x + s / 2, y + s / 2}, 4, s * .42f, 0, (Color){40, 34, 26, 255});
    if (on) {
        if (ui_ok[UI_TICK]) draw_fit(&ui[UI_TICK], (Rectangle){x + s * .22f, y + s * .22f, s * .56f, s * .56f}, C_ORANGE);
        else DrawPoly((Vector2){x + s / 2, y + s / 2}, 4, s * .22f, 0, C_ORANGE);
    }
}

// ── texture cache. The window thread only uploads: a decode thread reads and decodes the PNGs (a 2000x1200 map took
// ~90 ms of one frame), the most recently drawn first, a few at a time so scrolling past never builds a backlog.
// Bounded by GPU bytes; past the budget the least recently drawn textures go (they reload if seen again).
typedef struct { char *key; Texture2D tex; char state; unsigned used; size_t bytes; } Slot;  // state: T_*
enum { T_WANT = 1, T_DECODING, T_OK, T_FAIL };
#define SLOTS 16384
#define TEX_BUDGET ((size_t)384 << 20)  // ~1,000 card thumbnails, or a few long animations at full size
#define UPLOAD_MS 6.0
#define DECODING_MAX 3
static Slot slots[SLOTS]; static int nslots, decoding; static size_t tex_bytes;
typedef struct { char *key; Image im; } Done;
static void *qlock; static char *req[DECODING_MAX * 2]; static int nreq; static Done done[DECODING_MAX * 2]; static int ndone;
static unsigned hash(const char *s) { unsigned h = 2166136261u; while (*s) h = (h ^ (unsigned char)*s++) * 16777619u; return h; }
static int by_use(const void *a, const void *b) { return (int)(((const Slot *)a)->used - ((const Slot *)b)->used); }
static Slot *find(const char *p) {
    for (unsigned h = hash(p) & (SLOTS - 1); slots[h].key; h = (h + 1) & (SLOTS - 1)) if (!strcmp(slots[h].key, p)) return &slots[h];
    return NULL;
}
static const char *ext_of(const char *p) { const char *d = strrchr(p, '.'); return d ? d : ".png"; }
static void decoder(void *arg) {
    (void)arg;
    for (;;) {
        char *k = NULL;
        mutex_lock(qlock); if (nreq) k = req[--nreq]; mutex_unlock(qlock);
        if (!k) { sleep_ms(2); continue; }
        Image im = {0}; int n; unsigned char *b = fs_read_all(k, &n);
        if (b) { im = LoadImageFromMemory(ext_of(k), b, n); free(b); }
        mutex_lock(qlock); done[ndone++] = (Done){k, im}; mutex_unlock(qlock);
    }
}
static void tex_evict(void) {  // at frame start, so no pointer handed out this frame moves
    if (tex_bytes <= TEX_BUDGET && nslots < SLOTS / 2) return;
    static Slot keep[SLOTS]; int n = 0;
    for (int i = 0; i < SLOTS; i++) if (slots[i].key) keep[n++] = slots[i];
    qsort(keep, n, sizeof *keep, by_use);
    int i = 0;
    while (i < n && (tex_bytes > TEX_BUDGET * 3 / 4 || n - i > SLOTS / 4) && frame_no - keep[i].used > 2) {
        if (keep[i].state == T_OK) UnloadTexture(keep[i].tex);  // a decode in flight finds no slot and is dropped
        tex_bytes -= keep[i].bytes; free(keep[i].key); i++;
    }
    memset(slots, 0, sizeof slots); nslots = 0;
    for (; i < n; i++) { unsigned h = hash(keep[i].key) & (SLOTS - 1); while (slots[h].key) h = (h + 1) & (SLOTS - 1); slots[h] = keep[i]; nslots++; }
}
static void tex_pump(void) {  // once per frame: upload what's decoded (within budget), then ask for more
    if (!qlock) { qlock = mutex_new(); thread_start(decoder, NULL); }
    double t0 = now_s();
    for (;;) {
        Done d = {0};
        mutex_lock(qlock); if (ndone && (now_s() - t0) * 1000 < UPLOAD_MS) d = done[--ndone]; mutex_unlock(qlock);
        if (!d.key) break;
        decoding--;
        Slot *sl = find(d.key);
        if (sl && sl->state == T_DECODING && d.im.data) {
            sl->tex = LoadTextureFromImage(d.im);
            if (sl->tex.id) {
                GenTextureMipmaps(&sl->tex); SetTextureFilter(sl->tex, TEXTURE_FILTER_TRILINEAR);
                sl->bytes = (size_t)sl->tex.width * sl->tex.height * 4 * 4 / 3; tex_bytes += sl->bytes; sl->state = T_OK;
            } else sl->state = T_FAIL;
        } else if (sl && sl->state == T_DECODING) sl->state = T_FAIL;
        if (d.im.data) UnloadImage(d.im);
        free(d.key);
    }
    bench_tex_ms += (now_s() - t0) * 1000;
    while (decoding < DECODING_MAX) {  // the most recently drawn wanted texture next; ones scrolled away wait
        Slot *best = NULL;
        for (int i = 0; i < SLOTS; i++)
            if (slots[i].key && slots[i].state == T_WANT && frame_no - slots[i].used <= 2 && (!best || slots[i].used > best->used)) best = &slots[i];
        if (!best) break;
        best->state = T_DECODING; decoding++;
        mutex_lock(qlock); req[nreq++] = strdup(best->key); mutex_unlock(qlock);
    }
}
Texture2D *tex_file(const char *p) {
    if (!p || !*p) return NULL;
    Slot *sl = find(p);
    if (sl) {
        sl->used = frame_no;
        return sl->state == T_OK ? &sl->tex : NULL;
    }
    if (nslots > SLOTS * 3 / 4) return NULL;
    unsigned h = hash(p) & (SLOTS - 1); while (slots[h].key) h = (h + 1) & (SLOTS - 1);
    slots[h] = (Slot){.key = strdup(p), .state = T_WANT, .used = frame_no}; nslots++;
    return NULL;
}

// ── input
void ui_layer(int l) { layer_now = l; }
void ui_modal(int l) { if (l > layer_top) layer_top = l; }
bool hit(Rectangle r) { return layer_now >= layer_top && CheckCollisionPointRec(GetMousePosition(), r); }
bool clicked(Rectangle r) { return hit(r) && IsMouseButtonPressed(MOUSE_BUTTON_LEFT); }
bool toggle_text(Font f, const char *s, float x, float y, float size, bool on) {
    float w = twidth(f, s, size); Rectangle r = {x - 4, y - 3, w + 8, size + 8};
    text(f, s, x, y, size, on ? C_CREAM : hit(r) ? C_TEXT : C_DIM);
    if (on) DrawRectangle(x, y + size + 3, w, 2, C_CRIMSON);
    return clicked(r);
}
bool button(Rectangle r, const char *label, bool enabled, bool primary) {
    bool h = enabled && hit(r);
    if (primary) nine(UI_REDBTN, r, .5f, enabled ? (h ? (Color){255, 200, 190, 255} : WHITE) : (Color){110, 110, 110, 160});
    else { DrawRectangleRec(r, (Color){0, 0, 0, 120}); DrawRectangleLinesEx(r, 1, h ? C_BRONZE : C_LINE); }
    Font f = head_or_body(label); float sz = primary ? 16 : 14;
    text(f, label, r.x + (r.width - twidth(f, label, sz)) / 2, r.y + (r.height - sz) / 2, sz, enabled ? C_CREAM : C_DIM);
    return h && IsMouseButtonPressed(MOUSE_BUTTON_LEFT);
}
bool checkbox(float x, float y, const char *label, bool *v) {
    Rectangle r = {x, y, twidth(F_BODY, label, 14) + 26, 20};
    diamond(x, y + 1, 18, *v);
    text(F_BODY, label, x + 22, y + 2, 14, *v ? C_TEXT : C_DIM);
    if (clicked(r)) { *v = !*v; return true; }
    return false;
}
int choice(float x, float y, const char *const *labels, int n, int cur) {
    for (int i = 0; i < n; i++) {
        Font f = head_or_body(labels[i]);
        if (toggle_text(f, labels[i], x, y, 14, cur == i)) cur = i;
        x += twidth(f, labels[i], 14) + 18;
    }
    return cur;
}
bool text_field(Rectangle r, char *buf, int cap, bool *editing, const char *placeholder) {
    bool changed = false;
    if (IsMouseButtonPressed(MOUSE_BUTTON_LEFT) && layer_now >= layer_top) *editing = hit(r);
    if (*editing) {
        int ch;
        while ((ch = GetCharPressed())) {  // IME: committed syllables arrive here; composition isn't shown (GLFW has no preedit)
            int l = (int)strlen(buf), sz; const char *u = CodepointToUTF8(ch, &sz);
            if (l + sz < cap) { memcpy(buf + l, u, sz); buf[l + sz] = 0; changed = true; ui_need(u); }
        }
        if (IsKeyPressed(KEY_BACKSPACE) || IsKeyPressedRepeat(KEY_BACKSPACE)) {
            int l = (int)strlen(buf); while (l > 0 && (buf[--l] & 0xC0) == 0x80) {}
            buf[l] = 0; changed = true;
        }
        if ((IsKeyDown(KEY_LEFT_CONTROL) || IsKeyDown(KEY_RIGHT_CONTROL)) && IsKeyPressed(KEY_V)) {
            const char *c = GetClipboardText();
            if (c) { ui_need(c); strncat(buf, c, cap - strlen(buf) - 1); changed = true; }
        }
        if (IsKeyPressed(KEY_ENTER) || IsKeyPressed(KEY_ESCAPE)) *editing = false;
    }
    DrawRectangleRec(r, (Color){0, 0, 0, 140});
    DrawRectangleLinesEx(r, 1, *editing ? C_ORANGE : C_LINE);
    float ty = r.y + (r.height - 15) / 2;
    if (*buf || *editing) {
        ui_scissor(r.x, r.y, r.width, r.height);
        float w = twidth(F_BODY, buf, 15), off = fmaxf(0, w - (r.width - 18));
        text(F_BODY, buf, r.x + 8 - off, ty, 15, C_TEXT);
        if (*editing && fmod(now_s(), 1) < .5) DrawRectangle(r.x + 9 + w - off, ty + 1, 1, 15, C_CREAM);
        EndScissorMode();
    } else text(F_BODY, placeholder, r.x + 8, ty, 15, C_DIM);
    return changed;
}
