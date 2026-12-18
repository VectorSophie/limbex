#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "ipc.h"
#include "proc.h"
#include "raylib.h"

typedef struct Line { char *s; int gen; struct Line *next; } Line;  // s == NULL: that backend's stdout closed
typedef struct { int id; ipc_cb cb; void *ud; } Pending;
typedef struct { char name[48]; ipc_evcb cb; void *ud; } Handler;
typedef struct { Proc p; int gen; } Reader;

static Proc P;
static void *MU;
static Line *head, *tail;
static int gen, state = IPC_DOWN, next_id, restarts, shutting_down;
static double last_restart = -1e9;
static Pending *pend; static int npend, cappend;
static Handler hand[32]; static int nhand;
static cJSON *hello;
static char err[1400], cmdline[1024];
static const char *argv_[8];
static char py[1024];

static void push(char *s, int g) {
    Line *l = malloc(sizeof *l); l->s = s; l->gen = g; l->next = NULL;
    mutex_lock(MU);
    if (tail) tail->next = l; else head = l;
    tail = l;
    mutex_unlock(MU);
}

static void reader(void *arg) {
    Reader r = *(Reader *)arg; free(arg);
    size_t len = 0, cap = 1 << 16; char *buf = malloc(cap);
    for (;;) {
        if (cap - len < 4096) buf = realloc(buf, cap *= 2);
        int k = proc_read(&r.p, buf + len, (int)(cap - len));
        if (k <= 0) break;
        len += k;
        char *start = buf, *nl;
        while ((nl = memchr(start, '\n', buf + len - start))) {
            *nl = 0;
            if (nl > start) push(strdup(start), r.gen);
            start = nl + 1;
        }
        len -= start - buf; memmove(buf, start, len);
    }
    free(buf);
    proc_close_out(&r.p);
    push(NULL, r.gen);
}

static int file_exists(const char *p) { FILE *f = fopen(p, "rb"); if (f) fclose(f); return f != NULL; }

static int resolve(void) {
    const char *env = getenv("LIMBEX_PYTHON");  // development: a venv with limbex installed
    if (env && *env) snprintf(py, sizeof py, "%s", env);
    else {
#ifdef _WIN32
        snprintf(py, sizeof py, "%sruntime\\python.exe", GetApplicationDirectory());
#else
        snprintf(py, sizeof py, "%sruntime/bin/python3", GetApplicationDirectory());
#endif
        if (!file_exists(py)) {
            snprintf(err, sizeof err, "limbex's bundled Python is missing (%s). Re-extract the limbex folder.", py);
            return -1;
        }
    }
    int n = 0;
    // -I: no PYTHON* env, no user site, and no cwd on sys.path (a json.py where limbex was started would load)
    argv_[n++] = py; argv_[n++] = "-I"; argv_[n++] = "-m"; argv_[n++] = "limbex.backend";
    const char *ad = getenv("LIMBEX_APPDIR");
    static char portable[1100];
    if (!(ad && *ad)) {  // portable: an empty portable.txt beside the executable keeps everything in ./data
        char marker[1100]; snprintf(marker, sizeof marker, "%sportable.txt", GetApplicationDirectory());
        if (file_exists(marker)) { snprintf(portable, sizeof portable, "%sdata", GetApplicationDirectory()); ad = portable; }
    }
    if (ad && *ad) { argv_[n++] = "--app-dir"; argv_[n++] = ad; }
    argv_[n] = NULL;
    cmdline[0] = 0;
    for (int i = 0; argv_[i]; i++) { strncat(cmdline, argv_[i], sizeof cmdline - strlen(cmdline) - 2); strcat(cmdline, " "); }
    return 0;
}

static int start(void) {
    if (proc_start(argv_, &P) != 0) {
        snprintf(err, sizeof err, "Couldn't start the limbex backend (%s).", py);
        state = IPC_DOWN;
        return -1;
    }
    Reader *r = malloc(sizeof *r); r->p = P; r->gen = ++gen;
    thread_start(reader, r);
    return 0;
}

int ipc_init(void) {
    if (!MU) MU = mutex_new();
    if (resolve() != 0) { state = IPC_DOWN; return -1; }
    state = IPC_STARTING;
    return start();
}

int ipc_call(const char *method, cJSON *params, ipc_cb cb, void *ud) {
    if (state != IPC_UP) { cJSON_Delete(params); return -1; }
    cJSON *m = cJSON_CreateObject();
    int id = ++next_id;
    cJSON_AddNumberToObject(m, "v", 1);
    cJSON_AddNumberToObject(m, "id", id);
    cJSON_AddStringToObject(m, "method", method);
    cJSON_AddItemToObject(m, "params", params ? params : cJSON_CreateObject());
    char *s = cJSON_PrintUnformatted(m);
    cJSON_Delete(m);
    size_t n = strlen(s);
    s = realloc(s, n + 2); s[n] = '\n'; s[n + 1] = 0;
    int bad = proc_write(&P, s, (int)n + 1);
    free(s);
    if (bad) return -1;  // the reader will see EOF and restart it
    if (cb) {
        if (npend == cappend) pend = realloc(pend, (cappend = cappend ? cappend * 2 : 64) * sizeof *pend);
        pend[npend++] = (Pending){id, cb, ud};
    }
    return id;
}

void ipc_on_event(const char *name, ipc_evcb cb, void *ud) {
    if (nhand < 32) { snprintf(hand[nhand].name, sizeof hand[nhand].name, "%s", name); hand[nhand].cb = cb; hand[nhand].ud = ud; nhand++; }
}

static void fail_pending(const char *code, const char *msg) {
    Pending *p = pend; int n = npend;
    pend = NULL; npend = cappend = 0;
    for (int i = 0; i < n; i++) {
        cJSON *e = cJSON_CreateObject();
        cJSON_AddStringToObject(e, "code", code);
        cJSON_AddStringToObject(e, "message", msg);
        p[i].cb(NULL, e, p[i].ud);
        cJSON_Delete(e);
    }
    free(p);
}

static void dispatch(cJSON *m) {
    cJSON *ev = cJSON_GetObjectItem(m, "event"), *id = cJSON_GetObjectItem(m, "id");
    if (cJSON_IsString(ev)) {
        if (!strcmp(ev->valuestring, "hello")) {
            cJSON_Delete(hello); hello = cJSON_Duplicate(m, 1);
            cJSON *pr = cJSON_GetObjectItem(m, "protocol");
            if (!cJSON_IsNumber(pr) || pr->valueint != 1) {
                snprintf(err, sizeof err, "This limbex backend speaks protocol %d; the app needs 1. Re-extract limbex.",
                         cJSON_IsNumber(pr) ? pr->valueint : -1);
                state = IPC_DOWN; shutting_down = 1; proc_kill(&P);
                return;
            }
            state = IPC_UP; err[0] = 0;
        }
        for (int i = 0; i < nhand; i++)
            if (!strcmp(hand[i].name, "*") || !strcmp(hand[i].name, ev->valuestring)) hand[i].cb(m, hand[i].ud);
    } else if (cJSON_IsNumber(id)) {
        for (int i = 0; i < npend; i++)
            if (pend[i].id == id->valueint) {
                Pending p = pend[i];
                pend[i] = pend[--npend];
                p.cb(cJSON_GetObjectItem(m, "result"), cJSON_GetObjectItem(m, "error"), p.ud);
                break;
            }
    }
}

static void backend_exited(void) {
    proc_kill(&P);  // reap; on Windows also ends any workers left in its job
    fail_pending("backend_exited", "The limbex backend stopped.");
    if (shutting_down) { state = IPC_DOWN; return; }
    if (now_s() - last_restart > 30.0) {
        last_restart = now_s(); restarts++;
        state = IPC_RESTARTING;
        TraceLog(LOG_WARNING, "limbex: backend exited, restarting");
        start();
    } else {
        snprintf(err, sizeof err, "The limbex backend keeps stopping. Details are in backend.log in the limbex app folder.");
        state = IPC_DOWN;
    }
}

void ipc_poll(void) {
    if (!MU) return;
    mutex_lock(MU);
    Line *l = head; head = tail = NULL;
    mutex_unlock(MU);
    while (l) {
        Line *next = l->next;
        if (l->gen == gen) {
            if (!l->s) backend_exited();
            else {
                cJSON *m = cJSON_Parse(l->s);
                if (m) { dispatch(m); cJSON_Delete(m); }
                else TraceLog(LOG_WARNING, "limbex: unparseable backend line: %.80s", l->s);
            }
        }
        free(l->s); free(l);
        l = next;
    }
}

int ipc_state(void) { return state; }
int ipc_restarts(void) { return restarts; }
cJSON *ipc_hello(void) { return hello; }
const char *ipc_error(void) { return err; }
const char *ipc_command(void) { return cmdline; }

int ipc_shutdown(double secs) {
    shutting_down = 1;
    if (state == IPC_UP) ipc_call("shutdown", NULL, NULL, NULL);
    proc_close_stdin(&P);
    int clean = proc_wait(&P, secs);
    proc_kill(&P);
    state = IPC_DOWN;
    return clean;
}

void ipc_restart(void) {
    ipc_shutdown(5.0);
    shutting_down = 0; restarts = 0; last_restart = -1e9;
    state = IPC_STARTING;
    start();
}

void ipc_debug_kill(void) { proc_kill(&P); }
