// Windows: the system folder/file picker (IFileOpenDialog) and Explorer via ShellExecuteW. UTF-8 <-> UTF-16 at the
// edges so Korean/Japanese paths survive. No raylib here: windows.h and raylib.h can't share a file.
#define COBJMACROS
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shobjidl.h>
#include <shellapi.h>
#include <stdbool.h>

static bool pick(const char *title, bool folder, char *out, int cap) {
    bool ok = false;
    HRESULT init = CoInitializeEx(NULL, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE);
    IFileOpenDialog *d = NULL;
    if (SUCCEEDED(CoCreateInstance(&CLSID_FileOpenDialog, NULL, CLSCTX_INPROC_SERVER, &IID_IFileOpenDialog, (void **)&d))) {
        DWORD opt = 0;
        IFileOpenDialog_GetOptions(d, &opt);
        IFileOpenDialog_SetOptions(d, opt | FOS_FORCEFILESYSTEM | (folder ? FOS_PICKFOLDERS : FOS_FILEMUSTEXIST));
        wchar_t wt[256]; MultiByteToWideChar(CP_UTF8, 0, title, -1, wt, 256);
        IFileOpenDialog_SetTitle(d, wt);
        if (!folder) {
            COMDLG_FILTERSPEC f[] = {{L"Programs", L"*.exe"}, {L"All files", L"*.*"}};
            IFileOpenDialog_SetFileTypes(d, 2, f);
        }
        if (SUCCEEDED(IFileOpenDialog_Show(d, GetActiveWindow()))) {
            IShellItem *it = NULL;
            if (SUCCEEDED(IFileOpenDialog_GetResult(d, &it))) {
                PWSTR w = NULL;
                if (SUCCEEDED(IShellItem_GetDisplayName(it, SIGDN_FILESYSPATH, &w))) {
                    ok = WideCharToMultiByte(CP_UTF8, 0, w, -1, out, cap, NULL, NULL) > 0;
                    CoTaskMemFree(w);
                }
                IShellItem_Release(it);
            }
        }
        IFileOpenDialog_Release(d);
    }
    if (SUCCEEDED(init)) CoUninitialize();
    return ok;
}

bool dialog_folder(const char *title, char *out, int cap) { return pick(title, true, out, cap); }
bool dialog_file(const char *title, char *out, int cap) { return pick(title, false, out, cap); }

void open_folder(const char *p) {
    wchar_t w[1024];
    if (MultiByteToWideChar(CP_UTF8, 0, p, -1, w, 1024)) ShellExecuteW(NULL, L"open", w, NULL, NULL, SW_SHOWNORMAL);
}
