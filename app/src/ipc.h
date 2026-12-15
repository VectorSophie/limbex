// JSON-lines client for the backend (protocol 1, docs/protocol.md). All callbacks run on the UI thread inside
// ipc_poll(); a reader thread only queues lines. A crashed backend is restarted (at most once per 30 s).
#pragma once
#include "cJSON.h"

enum { IPC_STARTING, IPC_UP, IPC_RESTARTING, IPC_DOWN };
typedef void (*ipc_cb)(cJSON *result, cJSON *error, void *ud);  // exactly one of result/error is non-NULL
typedef void (*ipc_evcb)(cJSON *event, void *ud);

int ipc_init(void);                       // resolve + start the backend; 0 ok, else see ipc_error()
int ipc_call(const char *method, cJSON *params, ipc_cb cb, void *ud);  // takes params; -1 if the backend is down
void ipc_on_event(const char *name, ipc_evcb cb, void *ud);           // name "*" = every event
void ipc_poll(void);                      // once per frame
int ipc_state(void);
int ipc_restarts(void);
cJSON *ipc_hello(void);                   // last hello event (protocol, engine, pid) or NULL
const char *ipc_error(void);              // why the backend isn't running, for the user
const char *ipc_command(void);            // the backend command line, for diagnostics (F1)
int ipc_shutdown(double secs);            // polite shutdown, kill after secs; 1 = exited cleanly
void ipc_restart(void);                  // polite shutdown + fresh start (settings that apply at startup)
void ipc_debug_kill(void);                // selftest only: simulate a crash

// app_run lives in app.c (screens); declared here so main.c needs one header
int app_run(void);
