#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "fsutf8.h"
#ifdef _WIN32
#include <wchar.h>
__declspec(dllimport) int __stdcall MultiByteToWideChar(unsigned, unsigned long, const char *, int, wchar_t *, int);
#endif

static FILE *open_utf8(const char *p) {
#ifdef _WIN32
    wchar_t w[1024];
    if (!MultiByteToWideChar(65001 /* CP_UTF8 */, 0, p, -1, w, 1024)) return NULL;
    return _wfopen(w, L"rb");
#else
    return fopen(p, "rb");
#endif
}

unsigned char *fs_read_all(const char *p, int *len) {
    FILE *f = open_utf8(p);
    if (!f) return NULL;
    fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
    unsigned char *b = malloc(n > 0 ? n : 1);
    if (n < 0 || fread(b, 1, n, f) != (size_t)n) { free(b); fclose(f); return NULL; }
    fclose(f);
    *len = (int)n;
    return b;
}

static const char *ext(const char *p) { const char *d = strrchr(p, '.'); return d ? d : ".png"; }

Texture2D LoadTextureUtf8(const char *p) {
    int n; unsigned char *b = fs_read_all(p, &n);
    Texture2D t = {0};
    if (!b) return t;
    Image im = LoadImageFromMemory(ext(p), b, n);
    free(b);
    if (im.data) { t = LoadTextureFromImage(im); UnloadImage(im); }
    return t;
}

Font LoadFontUtf8(const char *p, int size, int *cps, int count) {
    int n; unsigned char *b = fs_read_all(p, &n);
    if (!b) return GetFontDefault();
    Font f = LoadFontFromMemory(ext(p), b, n, size, cps, count);  // raylib copies what it needs
    free(b);
    return f.texture.id ? f : GetFontDefault();
}
