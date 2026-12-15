// limbex: raylib front end. The backend (python -m limbex.backend) does all game-file work over JSON lines.
#include <stdio.h>
#include <string.h>
#include "ipc.h"
#include "proc.h"
#include "raylib.h"

// ── --selftest: start the backend, talk to it, restart it after a crash, shut it down. One line per check.
static int st_done, st_ok;
static void st_reply(cJSON *res, cJSON *err, void *ud) {
    (void)ud;
    st_done = 1;
    st_ok = res && !err;
}

static int wait_for(int *flag, double secs) {
    double t = now_s();
    while (!*flag && now_s() - t < secs) { ipc_poll(); sleep_ms(10); }
    return *flag;
}

static int want_restarts;
static int up_flag(void) { return ipc_state() == IPC_UP && ipc_restarts() >= want_restarts; }

static int wait_up(double secs) {
    double t = now_s();
    while (!up_flag() && now_s() - t < secs) { ipc_poll(); sleep_ms(10); }
    return up_flag();
}

static int selftest(void) {
    int fails = 0;
#define CHECK(name, cond) do { int ok_ = (cond); printf("%s %s\n", ok_ ? "ok  " : "FAIL", name); fflush(stdout); fails += !ok_; } while (0)
    if (ipc_init() != 0) { printf("FAIL start backend: %s\n", ipc_error()); return 1; }
    CHECK("hello within 10 s", wait_up(10));
    cJSON *h = ipc_hello();
    CHECK("protocol 1", h && cJSON_GetObjectItem(h, "protocol") && cJSON_GetObjectItem(h, "protocol")->valueint == 1);
    st_done = 0; ipc_call("catalog.status", NULL, st_reply, NULL);
    CHECK("catalog.status reply", wait_for(&st_done, 10) && st_ok);
    ipc_debug_kill();  // simulate a backend crash: the client must restart it and keep working
    want_restarts = 1;
    CHECK("restart after crash", wait_up(15));
    st_done = 0; ipc_call("config.get", NULL, st_reply, NULL);
    CHECK("call after restart", wait_for(&st_done, 10) && st_ok);
    CHECK("shutdown", ipc_shutdown(5.0));
    printf(fails ? "selftest FAILED (%d)\n" : "selftest ok\n", fails);
    return fails ? 1 : 0;
}

int main(int argc, char **argv) {
    for (int i = 1; i < argc; i++)
        if (!strcmp(argv[i], "--selftest")) return selftest();
    return app_run();
}
