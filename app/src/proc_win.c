// Windows: CreateProcessW (UTF-16 command line), anonymous pipes, no console window, Job Object kill-on-close.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdlib.h>
#include <string.h>
#include "proc.h"

static wchar_t *widen(const char *s) {
    int n = MultiByteToWideChar(CP_UTF8, 0, s, -1, NULL, 0);
    wchar_t *w = malloc(n * sizeof *w);
    MultiByteToWideChar(CP_UTF8, 0, s, -1, w, n);
    return w;
}

// Quote one argument the way CommandLineToArgvW / the MS C runtime parse it back.
static void append_arg(wchar_t **cl, size_t *len, size_t *cap, const wchar_t *a) {
    size_t need = *len + wcslen(a) * 2 + 4;
    if (need > *cap) { *cap = need * 2; *cl = realloc(*cl, *cap * sizeof **cl); }
    wchar_t *o = *cl + *len;
    if (*len) *o++ = L' ';
    *o++ = L'"';
    for (const wchar_t *c = a;; c++) {
        int bs = 0;
        while (*c == L'\\') { bs++; c++; }
        if (!*c) { for (int i = 0; i < bs * 2; i++) *o++ = L'\\'; break; }
        if (*c == L'"') { for (int i = 0; i < bs * 2 + 1; i++) *o++ = L'\\'; *o++ = L'"'; }
        else { for (int i = 0; i < bs; i++) *o++ = L'\\'; *o++ = *c; }
    }
    *o++ = L'"'; *o = 0;
    *len = o - *cl;
}

int proc_start(const char *const argv[], Proc *p) {
    SECURITY_ATTRIBUTES sa = {sizeof sa, NULL, TRUE};
    HANDLE in_r, in_w, out_r, out_w;
    if (!CreatePipe(&in_r, &in_w, &sa, 0)) return -1;
    if (!CreatePipe(&out_r, &out_w, &sa, 0)) return -1;
    SetHandleInformation(in_w, HANDLE_FLAG_INHERIT, 0);
    SetHandleInformation(out_r, HANDLE_FLAG_INHERIT, 0);
    HANDLE nul = CreateFileW(L"NUL", GENERIC_WRITE, FILE_SHARE_WRITE, &sa, OPEN_EXISTING, 0, NULL);

    size_t len = 0, cap = 0; wchar_t *cl = NULL;
    for (int i = 0; argv[i]; i++) { wchar_t *w = widen(argv[i]); append_arg(&cl, &len, &cap, w); free(w); }
    wchar_t *exe = widen(argv[0]);

    HANDLE job = CreateJobObjectW(NULL, NULL);
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION li = {0};
    li.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    SetInformationJobObject(job, JobObjectExtendedLimitInformation, &li, sizeof li);

    STARTUPINFOW si = {sizeof si};
    si.dwFlags = STARTF_USESTDHANDLES;
    si.hStdInput = in_r; si.hStdOutput = out_w; si.hStdError = nul;
    PROCESS_INFORMATION pi;
    BOOL ok = CreateProcessW(exe, cl, NULL, NULL, TRUE, CREATE_NO_WINDOW | CREATE_SUSPENDED | CREATE_UNICODE_ENVIRONMENT,
                             NULL, NULL, &si, &pi);
    free(cl); free(exe);
    CloseHandle(in_r); CloseHandle(out_w); CloseHandle(nul);
    if (!ok) { CloseHandle(in_w); CloseHandle(out_r); CloseHandle(job); return -1; }
    AssignProcessToJobObject(job, pi.hProcess);  // before it runs, so every worker it spawns is in the job too
    ResumeThread(pi.hThread);
    CloseHandle(pi.hThread);
    p->process = pi.hProcess; p->job = job; p->in_w = in_w; p->out_r = out_r;
    return 0;
}

int proc_write(Proc *p, const char *s, int n) {
    while (n > 0) {
        DWORD k;
        if (!p->in_w || !WriteFile(p->in_w, s, n, &k, NULL)) return -1;
        s += k; n -= (int)k;
    }
    return 0;
}

int proc_read(Proc *p, char *buf, int cap) {
    DWORD k;
    if (!ReadFile(p->out_r, buf, cap, &k, NULL)) return -1;
    return (int)k;
}

int proc_alive(Proc *p) { return p->process && WaitForSingleObject(p->process, 0) == WAIT_TIMEOUT; }

void proc_close_stdin(Proc *p) { if (p->in_w) CloseHandle(p->in_w); p->in_w = NULL; }

int proc_wait(Proc *p, double secs) {
    return !p->process || WaitForSingleObject(p->process, (DWORD)(secs * 1000)) == WAIT_OBJECT_0;
}

void proc_kill(Proc *p) {
    if (p->job) { TerminateJobObject(p->job, 1); CloseHandle(p->job); }
    if (p->process) { WaitForSingleObject(p->process, 2000); CloseHandle(p->process); }
    if (p->in_w) CloseHandle(p->in_w);
    p->job = p->process = p->in_w = NULL;
}

void *mutex_new(void) { CRITICAL_SECTION *m = malloc(sizeof *m); InitializeCriticalSection(m); return m; }
void mutex_lock(void *m) { EnterCriticalSection(m); }
void mutex_unlock(void *m) { LeaveCriticalSection(m); }

typedef struct { void (*fn)(void *); void *arg; } Tramp;
static DWORD WINAPI tramp(LPVOID t) { Tramp x = *(Tramp *)t; free(t); x.fn(x.arg); return 0; }
int thread_start(void (*fn)(void *), void *arg) {
    Tramp *t = malloc(sizeof *t); t->fn = fn; t->arg = arg;
    HANDLE h = CreateThread(NULL, 0, tramp, t, 0, NULL);
    if (!h) { free(t); return -1; }
    CloseHandle(h);
    return 0;
}
void sleep_ms(int ms) { Sleep(ms); }

void proc_close_out(Proc *p) { if (p->out_r) CloseHandle(p->out_r); p->out_r = NULL; }
double now_s(void) { LARGE_INTEGER f, c; QueryPerformanceFrequency(&f); QueryPerformanceCounter(&c); return (double)c.QuadPart / f.QuadPart; }
