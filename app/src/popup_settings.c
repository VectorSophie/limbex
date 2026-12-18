// Settings: output, language, cache (sizes, clear, move), performance, Spine converter, game folder + rescan.
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "app.h"

static bool asked;
static void on_cache(cJSON *res, cJSON *err, void *ud) { (void)ud; if (!err) { cJSON_Delete(A.cache); A.cache = cJSON_Duplicate(res, 1); } }
static void on_cleared(cJSON *res, cJSON *err, void *ud) { (void)res; (void)ud; if (err) err_push("cache", err); call("cache.info", NULL, on_cache, NULL); }
static void on_moved(cJSON *res, cJSON *err, void *ud) {
    (void)res; (void)ud;
    if (err) { err_push("cache.move", err); snprintf(A.note, sizeof A.note, "%s", jstr(err, "message")); return; }
    ipc_restart();  // the new location applies when the backend starts
    asked = false;
}
static void on_picked(cJSON *res, cJSON *err, void *ud) {
    (void)ud;
    if (err) { err_push("converter", err); snprintf(A.note, sizeof A.note, "%s", jstr(err, "message")); return; }
    cJSON_Delete(A.deps); A.deps = cJSON_Duplicate(res, 1);
}
void pick_converter(void) {
    char p[1024];
    if (dialog_file(T("SpineSkeletonDataConverter", "SpineSkeletonDataConverter", "SpineSkeletonDataConverter"), p, sizeof p)) {
        cJSON *q = cJSON_CreateObject(); cJSON_AddStringToObject(q, "path", p);
        call("deps.pick", q, on_picked, NULL);
    }
}
void ask_converter(void) {
    cJSON *q = cJSON_CreateObject(); cJSON_AddBoolToObject(q, "consent", 0);
    extern void start_fetch_consent(cJSON *);
    start_fetch_consent(q);
}

static float section(float x, float y, const char *t) {
    Font f = head_or_body(t);
    text(f, t, x, y, 13, C_BRONZE);
    DrawLine(x, y + 20, x + 640, y + 20, C_LINE);
    return y + 30;
}
static int pick_num(float x, float y, const char *key, const char *const *labels, const char *const *vals, int n) {
    cJSON *v = cJSON_GetObjectItem(A.config, key);
    char cur[24] = "auto";
    if (cJSON_IsNumber(v)) snprintf(cur, sizeof cur, "%d", v->valueint); else if (cJSON_IsString(v)) snprintf(cur, sizeof cur, "%s", v->valuestring);
    int ci = 0; for (int i = 0; i < n; i++) if (!strcmp(cur, vals[i])) ci = i;
    int ni = choice(x, y, labels, n, ci);
    if (ni != ci) config_set(key, ni ? cJSON_CreateNumber(atoi(vals[ni])) : cJSON_CreateString("auto"));
    return ni;
}

static void on_env_changed(cJSON *res, cJSON *err, void *ud) {  // a folder chosen in Settings: re-detect, then re-index
    (void)res; (void)ud;
    if (err) { err_push("env.set", err); return; }
    env_detect();
    start_rescan();
}

void popup_settings(void) {
    int W = ui_w(), H = ui_h();
    DrawRectangle(0, 0, W, H, (Color){0, 0, 0, 150});
    Rectangle P = {W / 2.f - 360, H / 2.f - 320, 720, 640};
    DrawRectangleRec(P, C_INK);  // the game's panel sprite is partly transparent
    nine(UI_PANEL, P, .6f, WHITE);
    if (!asked) { asked = true; call("cache.info", NULL, on_cache, NULL); refresh_deps(); }
    float x = P.x + 34, y = P.y + 30, bx = x + 470;
    const char *title = T("SETTINGS", "설정", "設定"); Font hf = head_or_body(title);
    brush((Rectangle){x - 12, y - 6, twidth(hf, title, 15) + 70, 28}, 255);
    text(hf, title, x, y, 15, C_CREAM);
    y += 46;

    y = section(x, y, T("OUTPUT", "저장", "保存先"));
    const char *out = jstr(A.config, "output_dir"); ui_need(out);
    text_clip(F_BODY, *out ? out : T("Desktop/LimbusExtract", "바탕화면/LimbusExtract", "デスクトップ/LimbusExtract"), x, y + 4, 14, 450, C_TEXT);
    if (button((Rectangle){bx, y, 170, 26}, T("Change…", "변경…", "変更…"), true, false)) {
        char p[1024];
        if (dialog_folder(T("Export to", "내보낼 폴더", "書き出し先"), p, sizeof p)) config_set("output_dir", cJSON_CreateString(p));
    }
    y += 40;
    text(F_BODY, T("Language", "언어", "言語"), x, y + 2, 14, C_DIM);
    const char *ll[] = {"English", "한국어", "日本語"};
    int nl = choice(x + 120, y + 2, ll, 3, lang);
    if (nl != lang) { lang = nl; config_set("lang", cJSON_CreateString(lang_key())); }
    y += 40;

    y = section(x, y, T("DATA AND CACHE", "데이터와 캐시", "データとキャッシュ"));
    const char *dir = jstr(A.cache, "dir"); ui_need(dir);
    text_clip(F_BODY, dir, x, y + 4, 14, 450, C_TEXT);
    if (button((Rectangle){bx, y, 170, 26}, T("Move…", "옮기기…", "移動…"), A.cache != NULL, false)) {
        char p[1024];
        if (dialog_folder(T("New limbex data folder", "새 limbex 데이터 폴더", "新しい limbex データフォルダ"), p, sizeof p)) {
            cJSON *q = cJSON_CreateObject(); cJSON_AddStringToObject(q, "dir", p);
            call("cache.move", q, on_moved, NULL);
        }
    }
    y += 30;
    cJSON *parts = cJSON_GetObjectItem(A.cache, "parts");
    char sz[160]; snprintf(sz, sizeof sz, T("index %.0f MB · previews %.0f MB · interface art %.0f MB", "색인 %.0f MB · 미리보기 %.0f MB · UI 이미지 %.0f MB", "索引 %.0f MB · プレビュー %.0f MB · UI画像 %.0f MB"),
                           jnum(parts, "catalog", 0) / 1e6, jnum(parts, "previews", 0) / 1e6, jnum(parts, "skin", 0) / 1e6);
    text(F_BODY, sz, x, y + 4, 13, C_DIM);
    if (button((Rectangle){bx, y, 170, 26}, T("Clear previews", "미리보기 지우기", "プレビュー削除"), true, false)) {
        cJSON *q = cJSON_CreateObject(); cJSON *a = cJSON_AddArrayToObject(q, "parts"); cJSON_AddItemToArray(a, cJSON_CreateString("previews"));
        call("cache.clear", q, on_cleared, NULL);
    }
    y += 44;

    y = section(x, y, T("PERFORMANCE", "성능", "パフォーマンス"));
    text(F_BODY, T("Workers", "작업 프로세스", "ワーカー"), x, y + 2, 14, C_DIM);
    const char *wl[] = {T("Auto", "자동", "自動"), "2", "4", "8", "16"}, *wv[] = {"auto", "2", "4", "8", "16"};
    pick_num(x + 120, y + 2, "workers", wl, wv, 5);
    y += 30;
    text(F_BODY, T("Memory", "메모리", "メモリ"), x, y + 2, 14, C_DIM);
    const char *ml[] = {T("Auto", "자동", "自動"), "2 GB", "4 GB", "8 GB", "16 GB", "32 GB"}, *mv[] = {"auto", "2000", "4000", "8000", "16000", "32000"};
    pick_num(x + 120, y + 2, "memory_mb", ml, mv, 6);
    y += 44;

    y = section(x, y, T("SPINE CONVERTER (.skel)", "스파인 변환기 (.skel)", "Spine 変換ツール (.skel)"));
    cJSON *conv = cJSON_GetObjectItem(A.deps, "converter");
    char cs[512];
    if (cJSON_IsObject(conv)) snprintf(cs, sizeof cs, "%s · %s", jstr(conv, "source"), jstr(conv, "path"));
    else snprintf(cs, sizeof cs, "%s", T("Not installed. Only needed to convert to .skel.", "설치되지 않음. .skel 변환에만 필요합니다.", "未導入。.skel 変換にのみ必要です。"));
    ui_need(cs);
    text_clip(F_BODY, cs, x, y + 4, 14, 450, cJSON_IsObject(conv) ? C_TEXT : C_DIM);
    if (button((Rectangle){bx, y, 82, 26}, T("Get…", "받기…", "取得…"), !*A.job, false)) ask_converter();
    if (button((Rectangle){bx + 88, y, 82, 26}, T("Pick…", "선택…", "選択…"), true, false)) pick_converter();
    y += 44;

    y = section(x, y, T("GAME", "게임", "ゲーム"));
    {   // the install and the game's download cache: found automatically, either can be chosen by hand
        const char *keys[2] = {"game_dir", "cache_dir"}, *paths[2] = {jstr(A.env, "game"), jstr(A.env, "cache")};
        const char *titles[2] = {T("Limbus Company folder", "림버스 컴퍼니 폴더", "Limbus Company フォルダ"),
                                 T("Game data (download cache) folder", "게임 데이터(다운로드 캐시) 폴더", "ゲームデータ（ダウンロードキャッシュ）フォルダ")};
        for (int i = 0; i < 2; i++) {
            const char *shown = *paths[i] ? paths[i] : T("not found", "없음", "なし"); ui_need(shown);
            text_clip(F_BODY, shown, x, y + 4, 14, 330, *paths[i] ? C_TEXT : C_ROSE);
            if (button((Rectangle){x + 340, y, 90, 26}, T("Change…", "변경…", "変更…"), !*A.job, false)) {
                char p[1024];
                if (dialog_folder(titles[i], p, sizeof p)) {
                    cJSON *q = cJSON_CreateObject(); cJSON_AddStringToObject(q, keys[i], p);
                    call("env.set", q, on_env_changed, NULL);
                }
            }
            y += 30;
        }
    }
    if (button((Rectangle){bx, y - 60, 170, 26}, T("Rescan", "다시 읽기", "再スキャン"), !*A.job, false)) { start_rescan(); A.popup = POP_NONE; asked = false; }
    text(F_BODY, T("F1 shows diagnostics.", "F1: 진단 정보", "F1: 診断情報"), x, y + 6, 12, C_DIM);

    Rectangle done = {P.x + P.width - 34 - 150, P.y + P.height - 64, 150, 40};
    if (button(done, T("CLOSE", "닫기", "閉じる"), true, true) || IsKeyPressed(KEY_ESCAPE)) { A.popup = POP_NONE; asked = false; }
}
