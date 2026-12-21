// Lines: an entry's playable sound clips with their subtitles (backend lines.list / lines.decode), played through
// raylib's audio module. One clip plays at a time; the list scrolls; the playing line's subtitle is shown in full.
#include "app.h"
#include "ui.h"
#include <math.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

static cJSON *lines;           // lines.list result for lines_key
static char lines_key[KEYLEN], lines_kind[24];
static bool lines_loading;
static Music music; static bool music_on;
static int playing = -1, pending = -1, shown = -1;  // shown: a clicked line read in full (dialogue without a voice)
static float scroll;

void lines_init(void) { InitAudioDevice(); }
void lines_close(void) { if (music_on) UnloadMusicStream(music); if (IsAudioDeviceReady()) CloseAudioDevice(); }

static void stop(void) {
    if (music_on) { StopMusicStream(music); UnloadMusicStream(music); music_on = false; }
    playing = -1;
}

static void on_lines(cJSON *res, cJSON *err, void *ud) {
    char *key = ud;
    if (!strcmp(key, A.inspect)) {
        if (lines) cJSON_Delete(lines);
        lines = err ? cJSON_CreateArray() : cJSON_Duplicate(cJSON_GetObjectItem(res, "lines"), 1);  // failed: asked once, not every frame
        if (err) err_push("lines", err);
        lines_loading = false;
    }
    free(key);
}

void lines_fetch(void) {  // on inspecting another entry: drop the old list and any playing clip
    stop(); scroll = 0; shown = -1;
    if (lines) { cJSON_Delete(lines); lines = NULL; }
    snprintf(lines_key, sizeof lines_key, "%s", A.inspect);
    snprintf(lines_kind, sizeof lines_kind, "%s", jstr(kind_obj(), "kind"));  // the entry's tab, even after switching tabs
    lines_loading = false;
}

static void request(void) {
    if (lines_loading || lines || !*A.inspect) return;
    lines_loading = true;
    cJSON *p = cJSON_CreateObject();
    cJSON_AddStringToObject(p, "kind", lines_kind); cJSON_AddStringToObject(p, "key", A.inspect);
    call("lines.list", p, on_lines, strdup(A.inspect));
}

static void on_decoded(cJSON *res, cJSON *err, void *ud) {
    int i = (int)(intptr_t)ud;
    if (err) { err_push("play", err); pending = -1; return; }
    if (i != pending) return;  // another line was clicked meanwhile
    pending = -1; stop();
    music = LoadMusicStream(jstr(res, "file"));
    if (music.stream.buffer) { music.looping = false; PlayMusicStream(music); music_on = true; playing = i; }
}

void lines_update(void) {  // every frame: feed the stream, notice the end
    if (!music_on) return;
    UpdateMusicStream(music);
    if (!IsMusicStreamPlaying(music)) stop();
}

static const char *text_of(cJSON *o) {  // subtitle in the UI language, else English
    cJSON *t = cJSON_GetObjectItem(o, "text");
    return cJSON_IsObject(t) ? jlabel(t) : "";
}

static float wrap(const char *s, float x, float y, float w, float size, Color c, int maxl) {
    char line[512]; int n = 0, used = 0; const char *p = s;
    while (*p && used < maxl) {
        const char *q = p; int last = -1; n = 0;
        while (*q && *q != '\n' && n < (int)sizeof line - 1) {
            line[n++] = *q; line[n] = 0;
            if (*q == ' ') last = n - 1;
            if (twidth(F_BODY, line, size) > w && last > 0) { n = last; line[n] = 0; q = p + last + 1; break; }
            q++;
        }
        ui_need(line); text(F_BODY, line, x, y, size, c); y += size + 4; used++;
        p = (*q == '\n') ? q + 1 : q;
        if (q == p && *p) p++;
    }
    return y;
}

void lines_view(float x, float y, float w, float h) {
    float y0 = y;
    request();
    if (!lines) { text(F_BODY, T("loading lines…", "대사 불러오는 중…", "セリフ読込中…"), x, y + 6, 13, C_DIM); return; }
    int n = cJSON_GetArraySize(lines);
    bool any_voice = false; cJSON *it; cJSON_ArrayForEach(it, lines) if (*jstr(it, "bank")) { any_voice = true; break; }
    if (any_voice && !IsAudioDeviceReady()) {  // text-only dialogue has nothing to play anyway
        const char *t = T("No audio device: lines can't play here.", "오디오 장치가 없어 재생할 수 없습니다.", "オーディオデバイスがないため再生できません。");
        ui_need(t); text(F_BODY, t, x, y, 13, C_DIM); y += 20;
    }
    if (!n) { text(F_BODY, T("no lines", "대사 없음", "セリフなし"), x, y + 6, 13, C_DIM); return; }
    int full = playing >= 0 ? playing : shown;
    if (full >= 0 && full < n) {  // the playing (or clicked) line, in full
        cJSON *o = cJSON_GetArrayItem(lines, full);
        cJSON *sp = cJSON_GetObjectItem(o, "speaker");
        if (cJSON_IsObject(sp)) { const char *who = jlabel(sp); ui_need(who); text(F_BODY, who, x, y, 13, C_ORANGE); y += 18; }
        const char *t = text_of(o);
        y = wrap(*t ? t : jstr(o, "name"), x, y, w, 15, C_CREAM, 5) + 8;
    }
    char cnt[64]; snprintf(cnt, sizeof cnt, T("%d lines", "대사 %d개", "セリフ %d件"), n); ui_need(cnt);
    text(F_BODY, cnt, x, y, 12, C_DIM); y += 20;
    float bottom = y0 + h;  // h: the view's height from where it started
    if (hit((Rectangle){x - 4, y, w + 8, bottom - y})) scroll = fmaxf(0, scroll - GetMouseWheelMove() * 60);
    const float rowh = 38;
    scroll = fminf(scroll, fmaxf(0, n * rowh - (bottom - y)));
    ui_scissor(x - 4, y, w + 8, bottom - y);
    for (int i = (int)(scroll / rowh); i < n; i++) {
        float ry = y + i * rowh - scroll;
        if (ry > bottom) break;
        cJSON *o = cJSON_GetArrayItem(lines, i);
        bool on = i == playing, wait = i == pending, voiced = *jstr(o, "bank");
        Rectangle pb = {x, ry + 4, 18, 18};
        if (!voiced) { if (i == shown) DrawRectangle(pb.x + 4, pb.y + 4, 3, 14, C_ORANGE); }  // text only: no play button
        else if (on) { DrawRectangle(pb.x + 4, pb.y + 3, 4, 12, C_ORANGE); DrawRectangle(pb.x + 11, pb.y + 3, 4, 12, C_ORANGE); }
        else DrawTriangle((Vector2){pb.x + 4, pb.y + 2}, (Vector2){pb.x + 4, pb.y + 16}, (Vector2){pb.x + 16, pb.y + 9}, hit(pb) ? C_ORANGE : (wait ? C_DIM : C_CREAM));
        if (hit((Rectangle){x, ry, w, rowh - 2}) && IsMouseButtonPressed(MOUSE_BUTTON_LEFT)) shown = i;  // read it in full above
        if (voiced && IsAudioDeviceReady() && hit((Rectangle){x, ry, w, rowh - 2}) && IsMouseButtonPressed(MOUSE_BUTTON_LEFT)) {
            if (on) stop();
            else {
                pending = i;
                cJSON *p = cJSON_CreateObject();
                cJSON_AddStringToObject(p, "bank", jstr(o, "bank")); cJSON_AddNumberToObject(p, "index", jnum(o, "index", 0));
                call("lines.decode", p, on_decoded, (void *)(intptr_t)i);
            }
        }
        char head[160]; const char *lab = cJSON_IsObject(cJSON_GetObjectItem(o, "label")) ? jlabel(cJSON_GetObjectItem(o, "label")) : "";
        double d = jnum(o, "duration", -1);
        if (d >= 0) snprintf(head, sizeof head, "%s%s%s  %.1fs", jstr(o, "name"), *lab ? " · " : "", lab, d);
        else snprintf(head, sizeof head, "%s%s%s", jstr(o, "name"), *lab ? " · " : "", lab);
        ui_need(head); text_clip(F_BODY, head, x + 26, ry + 2, 12, w - 26, on ? C_ORANGE : C_DIM);
        const char *t = text_of(o); cJSON *sp = cJSON_GetObjectItem(o, "speaker");
        char sub[512]; snprintf(sub, sizeof sub, "%s%s%s", cJSON_IsObject(sp) ? jlabel(sp) : "", cJSON_IsObject(sp) ? ": " : "", *t ? t : T("(no subtitle in the game)", "(게임에 자막 없음)", "(ゲームに字幕なし)"));
        ui_need(sub); text_clip(F_BODY, sub, x + 26, ry + 18, 13, w - 26, *t ? C_CREAM : C_DIM);
    }
    EndScissorMode();
}
