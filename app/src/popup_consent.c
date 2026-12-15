// Spine converter licence: shown before anything is downloaded. Not shipped with limbex (PolyForm Noncommercial).
#include <stdio.h>
#include <string.h>
#include "app.h"

static void on_fetch(cJSON *res, cJSON *err, void *ud) {
    (void)ud;
    if (err) {
        if (!strcmp(jstr(err, "code"), "consent_required")) { cJSON_Delete(A.consent); A.consent = cJSON_Duplicate(err, 1); A.popup = POP_CONSENT; }
        else { err_push("converter", err); snprintf(A.note, sizeof A.note, "%s", jstr(err, "message")); }
        return;
    }
    snprintf(A.job, sizeof A.job, "%s", jstr(res, "job"));
    snprintf(A.job_kind, sizeof A.job_kind, "fetch");
    A.stage[0] = 0; A.done = A.total = 0;
}
void start_fetch_consent(cJSON *q) { call("deps.fetch", q, on_fetch, NULL); }

void popup_consent(void) {
    int W = GetScreenWidth(), H = GetScreenHeight();
    DrawRectangle(0, 0, W, H, (Color){0, 0, 0, 150});
    Rectangle P = {W / 2.f - 340, H / 2.f - 190, 680, 380};
    DrawRectangleRec(P, C_INK);  // the game's panel sprite is partly transparent
    nine(UI_PANEL, P, .6f, WHITE);
    float x = P.x + 34, y = P.y + 30, w = P.width - 68;
    const char *title = T("SPINE CONVERTER", "스파인 변환기", "Spine 変換ツール"); Font hf = head_or_body(title);
    brush((Rectangle){x - 12, y - 6, twidth(hf, title, 15) + 70, 28}, 255);
    text(hf, title, x, y, 15, C_CREAM);
    y += 46;
    y += 22 * text_wrap(F_BODY, T("Converting to .skel needs SpineSkeletonDataConverter, which limbex doesn't include.",
                                 ".skel 변환에는 SpineSkeletonDataConverter가 필요하며, limbex에는 포함되어 있지 않습니다.",
                                 ".skel 変換には SpineSkeletonDataConverter が必要です（limbex には含まれません）。"), x, y, 15, w, 22, C_TEXT) + 8;
    const char *msg = jstr(A.consent, "message"); ui_need(msg);
    y += 20 * text_wrap(F_BODY, msg, x, y, 13, w, 20, C_DIM) + 8;
    cJSON *d = cJSON_GetObjectItem(A.consent, "detail");
    char src[512]; snprintf(src, sizeof src, "%s  (%s, sha256 %.16s…)", jstr(d, "url"), jstr(d, "pin"), jstr(d, "sha256"));
    text_clip(F_BODY, src, x, y, 12, w, C_DIM);
    float by = P.y + P.height - 64;
    if (button((Rectangle){x, by, 200, 40}, T("Agree and download", "동의하고 받기", "同意してダウンロード"), !*A.job, true)) {
        cJSON *q = cJSON_CreateObject(); cJSON_AddBoolToObject(q, "consent", 1);
        start_fetch_consent(q);
        A.popup = POP_NONE;
    }
    extern void pick_converter(void);
    if (button((Rectangle){x + 214, by, 170, 40}, T("I have it: pick…", "이미 있음: 선택…", "手元にある: 選択…"), true, false)) { pick_converter(); A.popup = POP_NONE; }
    if (button((Rectangle){P.x + P.width - 34 - 130, by, 130, 40}, T("Not now", "나중에", "今はしない"), true, false) || IsKeyPressed(KEY_ESCAPE)) A.popup = POP_NONE;
}
