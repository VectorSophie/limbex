// F1: what a bug report needs. Ctrl+C copies it.
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "app.h"

void overlay_diag(void) {
    Vector2 m = GetMousePosition();  // where the app thinks the pointer is: compare with the real one
    DrawLine((int)m.x - 12, (int)m.y, (int)m.x + 12, (int)m.y, C_ORANGE); DrawLine((int)m.x, (int)m.y - 12, (int)m.x, (int)m.y + 12, C_ORANGE);
    static char rep[8192];
    int o = 0;
    cJSON *h = ipc_hello(), *st = A.status, *env = A.env, *conv = cJSON_GetObjectItem(A.deps, "converter"), *vgm = cJSON_GetObjectItem(A.deps, "vgmstream");
    static const char *states[] = {"starting", "up", "restarting", "down"};
    o += snprintf(rep + o, sizeof rep - o, "limbex engine %s · protocol %d · backend pid %d · %s · restarts %d\n", jstr(h, "engine"), (int)jnum(h, "protocol", 0),
                  (int)jnum(h, "pid", 0), states[ipc_state()], ipc_restarts());
    o += snprintf(rep + o, sizeof rep - o, "backend  %s\n", ipc_command());
    o += snprintf(rep + o, sizeof rep - o, "platform %s · window %dx%d · render %dx%d · dpi %.2f · %d fps\n", jstr(env, "platform"), GetScreenWidth(), GetScreenHeight(),
                  GetRenderWidth(), GetRenderHeight(), GetWindowScaleDPI().x, GetFPS());
    Vector2 mp = GetMousePosition();
    o += snprintf(rep + o, sizeof rep - o, "mouse    %.0f,%.0f · monitor %d %dx%d\n", mp.x, mp.y, GetCurrentMonitor(), GetMonitorWidth(GetCurrentMonitor()), GetMonitorHeight(GetCurrentMonitor()));
    o += snprintf(rep + o, sizeof rep - o, "game     %s\ndata     %s\nsteam    %s\n", jstr(env, "game"), jstr(env, "cache"), cJSON_IsString(cJSON_GetObjectItem(env, "steam")) ? jstr(env, "steam") : "-");
    o += snprintf(rep + o, sizeof rep - o, "app dir  %s\n", jstr(A.cache, "dir"));
    o += snprintf(rep + o, sizeof rep - o, "catalog  %.0f bundles · %.0f assets · %s · skin %s\n", jnum(st, "bundles", 0), jnum(st, "assets", 0),
                  cJSON_IsTrue(cJSON_GetObjectItem(st, "indexed")) ? "indexed" : "not indexed", skin_game ? "game" : "fallback");
    if (cJSON_IsFalse(cJSON_GetObjectItem(st, "complete"))) {  // an interrupted or partly failed index: rescan retries
        cJSON *errs = cJSON_GetObjectItem(st, "scan_errors"), *e;
        o += snprintf(rep + o, sizeof rep - o, "catalog  incomplete: %.0f to rescan · %d unreadable (Rescan retries them)\n",
                      jnum(st, "pending", 0), cJSON_GetArraySize(errs));
        cJSON_ArrayForEach(e, errs) o += snprintf(rep + o, sizeof rep - o, "  %s: %s\n",
                                                  cJSON_GetStringValue(cJSON_GetArrayItem(e, 0)), cJSON_GetStringValue(cJSON_GetArrayItem(e, 1)));
    }
    cJSON *mem = cJSON_GetObjectItem(st, "memory");
    if (mem) o += snprintf(rep + o, sizeof rep - o, "memory   budget %.1f GB · %.1f GB not reserved\n",
                           jnum(mem, "budget_mb", 0) / 1000, jnum(mem, "free_mb", 0) / 1000);
    o += snprintf(rep + o, sizeof rep - o, "vgmstream %s · converter %s\n", cJSON_IsObject(vgm) ? jstr(vgm, "path") : "missing",
                  cJSON_IsObject(conv) ? jstr(conv, "path") : "missing");
    o += snprintf(rep + o, sizeof rep - o, "recent errors:\n");
    int n = A.nerrs < 20 ? A.nerrs : 20;
    for (int i = 0; i < n; i++) o += snprintf(rep + o, sizeof rep - o, "  %s\n", A.errs[(A.nerrs - 1 - i) % 20]);
    if (!n) o += snprintf(rep + o, sizeof rep - o, "  none\n");
    ui_need(rep);
    int lines = 0; for (char *c = rep; *c; c++) lines += *c == '\n';
    int W = GetScreenWidth(), H = GetScreenHeight();
    Rectangle d = {14, H - 64 - 34 - 18 * (lines + 1), fminf(W - 28, 980), 18 * (lines + 1) + 22};
    DrawRectangleRec(d, (Color){0, 0, 0, 230});
    DrawRectangleLinesEx(d, 1, C_CRIMSON);
    char *line = rep; int i = 0; bool errs = false;
    for (char *nl; (nl = strchr(line, '\n')); line = nl + 1, i++) {
        char b[512]; snprintf(b, sizeof b, "%.*s", (int)(nl - line), line);
        text_clip(F_BODY, b, d.x + 10, d.y + 8 + 18 * i, 13, d.width - 20, errs && n ? C_ROSE : C_TEXT);
        errs |= !strncmp(b, "recent errors", 13);
    }
    text(F_BODY, T("ctrl+c copies this · F1 closes", "ctrl+c 복사 · F1 닫기", "ctrl+c コピー · F1 閉じる"), d.x + 10, d.y + 8 + 18 * i, 12, C_DIM);
    if ((IsKeyDown(KEY_LEFT_CONTROL) || IsKeyDown(KEY_RIGHT_CONTROL)) && IsKeyPressed(KEY_C)) { SetClipboardText(rep); snprintf(A.note, sizeof A.note, "%s", T("Diagnostics copied.", "진단 정보를 복사했습니다.", "診断情報をコピーしました。")); }
}
