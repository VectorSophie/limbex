// Drawing kit: the game's own UI sprites + fonts (copied from the user's install into <app dir>/skin), with a plain
// fallback (bundled OFL Pretendard, flat lines) until they exist.
#pragma once
#include <stdbool.h>
#include "raylib.h"

#define C_INK     (Color){8, 7, 7, 255}
#define C_CREAM   (Color){236, 202, 162, 255}
#define C_BRONZE  (Color){173, 117, 74, 255}
#define C_DIM     (Color){128, 112, 92, 255}
#define C_TEXT    (Color){222, 214, 200, 255}
#define C_ORANGE  (Color){255, 133, 0, 255}   // selection + 000 rarity only
#define C_LINE    (Color){71, 61, 44, 255}
#define C_CRIMSON (Color){152, 0, 0, 255}
#define C_ROSE    (Color){214, 92, 82, 255}

enum { UI_PANEL, UI_CARD, UI_BTN, UI_HOVER, UI_FOCUS, UI_STRIP, UI_INSET, UI_CHECK, UI_TICK, UI_BRUSH, UI_REDBTN, UI_N };

extern int lang;          // 0 en, 1 kr, 2 jp
#define T(en, kr, jp) (lang == 1 ? (kr) : lang == 2 ? (jp) : (en))
extern Font F_HEAD, F_BODY;  // F_BODY is the JP font when lang == 2
extern bool skin_game;       // game skin loaded (else fallback)

void ui_load_skin(const char *skin_dir, const char *fallback_dir);  // (re)load sprites + fonts
void ui_need(const char *utf8);    // make sure these characters are in the fonts (re-bakes, debounced)
void ui_frame(void);               // once per frame: re-bake if needed, reset load budget, input layers
const char *lang_key(void);        // "en" / "kr" / "jp"

void text(Font f, const char *s, float x, float y, float size, Color c);
float twidth(Font f, const char *s, float size);
void text_clip(Font f, const char *s, float x, float y, float size, float maxw, Color c);
int text_wrap(Font f, const char *s, float x, float y, float size, float maxw, float lh, Color c);  // -> lines
void upper(char *dst, const char *s, int n);
Font head_or_body(const char *s);  // Mikodacs only for Latin text in EN

void nine(int which, Rectangle r, float k, Color tint);
void brush(Rectangle r, unsigned char a);
void diamond(float x, float y, float s, bool on);
void draw_fit(Texture2D *t, Rectangle r, Color tint);
void draw_cover(Texture2D *t, Rectangle r);
Texture2D *tex_file(const char *utf8path);  // cached; NULL while not loaded yet (a few loads per frame)

// input with modal layers: a popup raises the layer, everything below stops receiving the mouse
void ui_layer(int l);      // the layer being drawn
void ui_modal(int l);      // the topmost open layer (set each frame by whoever is open)
bool hit(Rectangle r);
bool clicked(Rectangle r);
bool toggle_text(Font f, const char *s, float x, float y, float size, bool on);
bool button(Rectangle r, const char *label, bool enabled, bool primary);
bool checkbox(float x, float y, const char *label, bool *v);
extern float UI_S;               // display scale applied to the whole UI
int ui_w(void); int ui_h(void);  // window size in layout units
void ui_scissor(float x, float y, float w, float h);  // BeginScissorMode in layout units
int choice(float x, float y, const char *const *labels, int n, int cur);  // row of toggles -> new value
bool text_field(Rectangle r, char *buf, int cap, bool *editing, const char *placeholder);
