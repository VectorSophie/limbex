// Before the main screen: connecting, "can't find the game" (with the fix), and the first index with real progress.
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "app.h"

static void on_env_set(cJSON *res, cJSON *err, void *ud) {
    (void)res; (void)ud;
    if (err) { err_push("env.set", err); snprintf(A.note, sizeof A.note, "%s", jstr(err, "message")); return; }
    env_detect();
}

static const char *stage_name(const char *s) {
    if (!strcmp(s, "index")) return T("Indexing game files", "게임 파일 색인 중", "ゲームファイルを索引中");
    if (!strcmp(s, "entities")) return T("Reading identities", "인격 정보 읽는 중", "人格情報を読込中");
    if (!strcmp(s, "skin")) return T("Copying the game's interface art", "게임 UI 이미지 복사 중", "ゲームのUI画像をコピー中");
    if (!strcmp(s, "memory")) return T("Waiting for memory", "메모리 대기 중", "メモリ待ち");
    return T("Starting", "시작하는 중", "開始中");
}

void screen_first(void) {
    int W = ui_w(), H = ui_h();
    Rectangle P = {W / 2.f - 340, H / 2.f - 170, 680, 340};
    text(F_HEAD, "LIMBEX", 16, 14, 30, C_CREAM);
    nine(UI_PANEL, P, .6f, WHITE);
    float x = P.x + 36, y = P.y + 34, w = P.width - 72;
    const char *title = A.screen == SCR_FIX ? T("LIMBUS COMPANY NOT FOUND", "림버스 컴퍼니를 찾을 수 없습니다", "LIMBUS COMPANY が見つかりません")
                      : A.screen == SCR_FIRST ? T("FIRST LAUNCH", "처음 실행", "初回起動") : T("STARTING", "시작하는 중", "起動中");
    Font hf = head_or_body(title);
    brush((Rectangle){x - 12, y - 6, twidth(hf, title, 15) + 70, 28}, 255);
    text(hf, title, x, y, 15, C_CREAM);
    y += 46;

    if (A.screen == SCR_CONNECT || (A.screen == SCR_FIRST && ipc_state() != IPC_UP && *ipc_error())) {
        const char *e = ipc_error();
        text_wrap(F_BODY, *e ? e : T("Finding Limbus Company…", "림버스 컴퍼니를 찾는 중…", "Limbus Company を探しています…"), x, y, 16, w, 22, *e ? C_ROSE : C_TEXT);
        return;
    }
    if (A.screen == SCR_FIX) {
        const char *fix = jstr(A.env, "fix");
        ui_need(fix);
        int n = text_wrap(F_BODY, *fix ? fix : T("Pick the folder Limbus Company is installed in.", "림버스 컴퍼니가 설치된 폴더를 선택하세요.", "Limbus Company のインストール先を選んでください。"), x, y, 16, w, 22, C_TEXT);
        y += n * 22 + 14;
        const char *g = jstr(A.env, "game"), *c = jstr(A.env, "cache");
        ui_need(g); ui_need(c);
        text_clip(F_BODY, TextFormat("%s  %s", T("game", "게임", "ゲーム"), *g ? g : T("not found", "없음", "なし")), x, y, 13, w, *g ? C_DIM : C_ROSE);
        text_clip(F_BODY, TextFormat("%s  %s", T("game data", "게임 데이터", "ゲームデータ"), *c ? c : T("not found", "없음", "なし")), x, y + 18, 13, w, *c ? C_DIM : C_ROSE);
        if (*A.note) text_clip(F_BODY, A.note, x, y + 40, 13, w, C_ROSE);
        Rectangle b1 = {x, P.y + P.height - 70, 230, 40}, b2 = {x + 246, P.y + P.height - 70, 150, 40};
        if (button(b1, T("Choose game folder…", "게임 폴더 선택…", "ゲームフォルダを選択…"), true, true)) {
            char p[1024];
            if (dialog_folder(T("Limbus Company folder", "림버스 컴퍼니 폴더", "Limbus Company フォルダ"), p, sizeof p)) {
                cJSON *q = cJSON_CreateObject(); cJSON_AddStringToObject(q, "game_dir", p);
                call("env.set", q, on_env_set, NULL);
            }
        }
        if (button(b2, T("Look again", "다시 찾기", "再検索"), true, false)) env_detect();
        return;
    }
    // first index: real counts from the backend
    text(F_BODY, stage_name(A.stage), x, y, 17, !strcmp(A.stage, "memory") ? C_ROSE : C_TEXT);
    float below = 0;  // the memory note pushes the lines under the bar down
    if (!strcmp(A.stage, "memory") && *A.stage_note) {  // nothing is stuck: say what limbex is waiting for
        ui_need(A.stage_note); below = text_wrap(F_BODY, A.stage_note, x, y + 50, 13, w, 18, C_ROSE) * 18 + 10;
    }
    Rectangle bar = {x, y + 34, w, 6};
    DrawRectangleRec(bar, C_LINE);
    if (A.total > 0) {
        DrawRectangle(bar.x, bar.y, bar.width * fminf(1, A.done / A.total), bar.height, C_CRIMSON);
        char n[64]; snprintf(n, sizeof n, "%.0f / %.0f", A.done, A.total);
        text(F_BODY, n, x + w - twidth(F_BODY, n, 13), y + 48, 13, C_DIM);
    } else {
        float t = fmodf((float)GetTime(), 1.6f) / 1.6f;  // indeterminate until the first count arrives
        DrawRectangle(bar.x + bar.width * t * .8f, bar.y, bar.width * .2f, bar.height, C_CRIMSON);
    }
    text_wrap(F_BODY, T("Only the first time: limbex reads your game's files once. Later launches take a few seconds.",
                        "처음 한 번만 게임 파일을 읽습니다. 다음부터는 몇 초면 됩니다.",
                        "初回のみゲームファイルを読み込みます。次回からは数秒です。"), x, y + 80 + below, 14, w, 20, C_DIM);
    if (!*A.job && *A.note) {  // the index failed
        text_wrap(F_BODY, A.note, x, y + 130 + below, 14, w, 20, C_ROSE);
        if (button((Rectangle){x, P.y + P.height - 70, 160, 40}, T("Try again", "다시 시도", "再試行"), true, true)) { A.note[0] = 0; start_rescan(); }
    }
}
