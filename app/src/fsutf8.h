// File access by UTF-8 path. raylib's loaders use fopen, which on Windows reads paths in the ANSI code page and
// fails on e.g. a Korean user name; these go through _wfopen there.
#pragma once
#include "raylib.h"
unsigned char *fs_read_all(const char *utf8path, int *len);  // malloc'd, NULL on failure
Texture2D LoadTextureUtf8(const char *utf8path);
Font LoadFontUtf8(const char *utf8path, int size, int *codepoints, int count);
