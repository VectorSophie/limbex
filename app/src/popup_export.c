// "···" beside Export: every export option, presets. Choices persist (config.export) and travel with each export.
#include <stdio.h>
#include <string.h>
#include "app.h"

static char preset_name[64]; static bool name_edit, ver_edit;
static char ver[24];

static const char *opt_s(const char *k, const char *d) { const char *v = jstr(A.opts, k); return *v ? v : d; }
static void set_s(const char *k, const char *v) { cJSON_DeleteItemFromObject(A.opts, k); cJSON_AddStringToObject(A.opts, k, v); }
static bool opt_b(const char *k, bool d) { cJSON *v = cJSON_GetObjectItem(A.opts, k); return cJSON_IsBool(v) ? cJSON_IsTrue(v) : d; }
static void set_b(const char *k, bool v) { cJSON_DeleteItemFromObject(A.opts, k); cJSON_AddBoolToObject(A.opts, k, v); }

static void row_choice(float x, float *y, const char *label, const char *key, const char *const *vals, const char *const *labels, int n, const char *def) {
    text(F_BODY, label, x, *y, 14, C_DIM);
    const char *cur = opt_s(key, def); int ci = 0;
    for (int i = 0; i < n; i++) if (!strcmp(cur, vals[i])) ci = i;
    int ni = choice(x + 170, *y, labels, n, ci);
    if (ni != ci) set_s(key, vals[ni]);
    *y += 32;
}

static void on_presets(cJSON *res, cJSON *err, void *ud) { (void)ud; if (!err) { cJSON_Delete(A.presets); A.presets = cJSON_Duplicate(res, 1); } }
static void on_saved(cJSON *res, cJSON *err, void *ud) { (void)res; (void)ud; if (err) err_push("preset", err); call("preset.list", NULL, on_presets, NULL); }

void popup_export(void) {
    int W = ui_w(), H = ui_h();
    DrawRectangle(0, 0, W, H, (Color){0, 0, 0, 150});
    Rectangle P = {W / 2.f - 390, H / 2.f - 345, 780, 690};
    DrawRectangleRec(P, C_INK);  // the game's panel sprite is partly transparent
    nine(UI_PANEL, P, .6f, WHITE);
    static bool asked; if (!asked) { asked = true; call("preset.list", NULL, on_presets, NULL); }
    float x = P.x + 34, y = P.y + 30;
    const char *title = T("EXPORT OPTIONS", "내보내기 옵션", "書き出しオプション"); Font hf = head_or_body(title);
    brush((Rectangle){x - 12, y - 6, twidth(hf, title, 15) + 70, 28}, 255);
    text(hf, title, x, y, 15, C_CREAM);
    y += 48;

    // presets: click applies; the built-in StS2 one is just another preset
    text(F_BODY, T("Presets", "프리셋", "プリセット"), x, y, 14, C_DIM);
    float px = x + 170;
    cJSON *p; cJSON_ArrayForEach(p, A.presets) {
        const char *n = jstr(p, "name"); ui_need(n);
        if (toggle_text(F_BODY, n, px, y, 14, false)) {
            cJSON *o; cJSON_ArrayForEach(o, cJSON_GetObjectItem(p, "options")) {
                cJSON_DeleteItemFromObject(A.opts, o->string);
                cJSON_AddItemToObject(A.opts, o->string, cJSON_Duplicate(o, 1));
            }
            snprintf(A.note, sizeof A.note, T("Preset applied: %s", "프리셋 적용: %s", "プリセット適用: %s"), n);
        }
        px += twidth(F_BODY, n, 14) + 18;
    }
    y += 40;
    const char *cv[] = {"folder", "zip", "targz"}, *cl[] = {T("Folder", "폴더", "フォルダ"), "ZIP", "tar.gz"};
    row_choice(x, &y, T("Save as", "저장 형식", "保存形式"), "container", cv, cl, 3, "folder");
    if (strcmp(opt_s("container", "folder"), "folder")) {
        const char *mv[] = {"true", "false"}, *ml[] = {T("One archive", "하나로", "一つに"), T("One per folder", "폴더마다", "フォルダごと")};
        text(F_BODY, T("Archives", "압축 파일", "アーカイブ"), x, y, 14, C_DIM);
        int ci = opt_b("merged", true) ? 0 : 1, ni = choice(x + 170, y, ml, 2, ci);
        if (ni != ci) set_b("merged", ni == 0);
        (void)mv; y += 32;
    }
    const char *lv[] = {"sinner", "kind", "flat"}, *ll[] = {T("By sinner", "수감자별", "囚人別"), T("By kind, then sinner", "종류 > 수감자", "種類 > 囚人"), T("Flat", "한 폴더", "フラット")};
    row_choice(x, &y, T("Folders", "폴더 구성", "フォルダ構成"), "layout", lv, ll, 3, "sinner");
    const char *gv[] = {"fast", "balanced", "small"}, *gl[] = {T("Fast", "빠르게", "高速"), T("Balanced", "균형", "標準"), T("Smallest", "작게", "最小")};
    row_choice(x, &y, T("PNG (lossless)", "PNG (무손실)", "PNG (可逆)"), "png", gv, gl, 3, "fast");
    {  // assembled animation frames: frame rate and scale (stored as options.animation {fps, scale})
        cJSON *an = cJSON_GetObjectItem(A.opts, "animation");
        if (!cJSON_IsObject(an)) { cJSON_DeleteItemFromObject(A.opts, "animation"); an = cJSON_AddObjectToObject(A.opts, "animation"); }
        static const int fpsv[] = {12, 24, 30, 60}; static const float scv[] = {.5f, 1, 2};
        const char *fpl[] = {"12 fps", "24 fps", "30 fps", "60 fps"}, *scl[] = {"50%", "100%", "200%"};
        int fc = 2, sc = 1;
        for (int i = 0; i < 4; i++) if ((int)jnum(an, "fps", 30) == fpsv[i]) fc = i;
        for (int i = 0; i < 3; i++) if (jnum(an, "scale", 1) == scv[i]) sc = i;
        text(F_BODY, T("Animations", "애니메이션", "アニメーション"), x, y, 14, C_DIM);
        int nf = choice(x + 170, y, fpl, 4, fc);
        int ns = choice(x + 470, y, scl, 3, sc);
        if (nf != fc) { cJSON_DeleteItemFromObject(an, "fps"); cJSON_AddNumberToObject(an, "fps", fpsv[nf]); }
        if (ns != sc) { cJSON_DeleteItemFromObject(an, "scale"); cJSON_AddNumberToObject(an, "scale", scv[ns]); }
        y += 32;
        static const char *fmv[] = {"png", "sheet", "webp", "gif"};
        const char *fml[] = {T("PNG frames", "PNG 프레임", "PNG フレーム"), T("Sprite sheet", "스프라이트 시트", "スプライトシート"), "WebP", "GIF"};
        int fo = 1; for (int i = 0; i < 4; i++) if (!strcmp(jstr(an, "format"), fmv[i])) fo = i;  // default: sprite sheet
        int nfo = choice(x + 170, y, fml, 4, fo);
        if (nfo != fo) { cJSON_DeleteItemFromObject(an, "format"); cJSON_AddStringToObject(an, "format", fmv[nfo]); }
        y += 32;
    }
    const char *fv[] = {"original", "converted", "both"}, *fl[] = {T("Original .json", "원본 .json", "元の .json"), T("Converted .skel", "변환 .skel", "変換 .skel"), T("Both", "둘 다", "両方")};
    row_choice(x, &y, T("Spine", "스파인", "Spine"), "formats", fv, fl, 3, "original");
    if (strcmp(opt_s("formats", "original"), "original")) {
        text(F_BODY, T("Spine version", "스파인 버전", "Spine バージョン"), x, y, 14, C_DIM);
        if (!ver_edit) snprintf(ver, sizeof ver, "%s", opt_s("spine_version", "4.2.11"));
        if (text_field((Rectangle){x + 170, y - 4, 120, 24}, ver, sizeof ver, &ver_edit, "4.2.11")) set_s("spine_version", ver);
        bool kj = opt_b("keep_json", true);
        if (checkbox(x + 310, y - 1, T("Keep the .json too", ".json도 유지", ".json も残す"), &kj)) set_b("keep_json", kj);
        y += 32;
    }
    const char *xv[] = {"rename", "overwrite", "skip"}, *xl[] = {T("Keep both", "둘 다 유지", "両方残す"), T("Replace", "덮어쓰기", "上書き"), T("Skip", "건너뛰기", "スキップ")};
    row_choice(x, &y, T("If a file exists", "같은 파일이 있으면", "同名ファイル"), "collisions", xv, xl, 3, "rename");
    bool sd = opt_b("shared_deps", true), mf = opt_b("manifest", true);
    if (checkbox(x + 170, y, T("Spine pages stored in other bundles", "다른 번들에 있는 스파인 텍스처 포함", "他バンドルの Spine テクスチャ"), &sd)) set_b("shared_deps", sd);
    y += 28;
    if (checkbox(x + 170, y, T("Manifest (where every file came from)", "매니페스트 (각 파일의 출처)", "マニフェスト (各ファイルの出所)"), &mf)) set_b("manifest", mf);
    y += 44;

    text(F_BODY, T("Save these as", "이 설정 저장", "この設定を保存"), x, y + 4, 14, C_DIM);
    text_field((Rectangle){x + 170, y, 260, 28}, preset_name, sizeof preset_name, &name_edit, T("preset name", "프리셋 이름", "プリセット名"));
    if (button((Rectangle){x + 442, y, 100, 28}, T("Save", "저장", "保存"), *preset_name, false)) {
        cJSON *q = cJSON_CreateObject(); cJSON_AddStringToObject(q, "name", preset_name);
        cJSON_AddItemToObject(q, "options", cJSON_Duplicate(A.opts, 1));
        call("preset.save", q, on_saved, NULL);
        preset_name[0] = 0;
    }
    Rectangle done = {P.x + P.width - 34 - 150, P.y + P.height - 64, 150, 40};
    if (button(done, T("DONE", "확인", "完了"), true, true) || (IsKeyPressed(KEY_ESCAPE) && !name_edit && !ver_edit)) {
        config_set("export", cJSON_Duplicate(A.opts, 1));  // remembered even without exporting
        A.popup = POP_NONE; asked = false;
    }
}
