#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include "proc.h"

int proc_start(const char *const argv[], Proc *p) {
    int in[2], out[2];
    signal(SIGPIPE, SIG_IGN);  // a dead backend must not kill us on write
    if (pipe(in) || pipe(out)) return -1;
    pid_t pid = fork();
    if (pid < 0) return -1;
    if (pid == 0) {
        dup2(in[0], 0); dup2(out[1], 1);
        close(in[0]); close(in[1]); close(out[0]); close(out[1]);
        execvp(argv[0], (char *const *)argv);
        _exit(127);
    }
    close(in[0]); close(out[1]);
    fcntl(in[1], F_SETFD, FD_CLOEXEC); fcntl(out[0], F_SETFD, FD_CLOEXEC);  // a restarted backend mustn't inherit them
    p->pid = pid; p->in_w = in[1]; p->out_r = out[0];
    return 0;
}

int proc_write(Proc *p, const char *s, int n) {
    while (n > 0) {
        ssize_t k = write(p->in_w, s, n);
        if (k < 0 && errno == EINTR) continue;
        if (k <= 0) return -1;
        s += k; n -= (int)k;
    }
    return 0;
}

int proc_read(Proc *p, char *buf, int cap) {
    ssize_t k;
    do k = read(p->out_r, buf, cap); while (k < 0 && errno == EINTR);
    return (int)k;
}

int proc_alive(Proc *p) { return p->pid > 0 && waitpid(p->pid, NULL, WNOHANG) == 0; }

void proc_close_stdin(Proc *p) { if (p->in_w >= 0) close(p->in_w); p->in_w = -1; }

int proc_wait(Proc *p, double secs) {
    for (double t = 0; t < secs; t += 0.02) {
        if (!proc_alive(p)) return 1;
        sleep_ms(20);
    }
    return !proc_alive(p);
}

void proc_kill(Proc *p) {
    if (p->pid > 0) { kill(p->pid, SIGKILL); waitpid(p->pid, NULL, 0); }
    if (p->in_w >= 0) close(p->in_w);
    // out_r stays open: the reader thread owns it and closes it on EOF
    p->pid = -1; p->in_w = -1;
}

void *mutex_new(void) { pthread_mutex_t *m = malloc(sizeof *m); pthread_mutex_init(m, NULL); return m; }
void mutex_lock(void *m) { pthread_mutex_lock(m); }
void mutex_unlock(void *m) { pthread_mutex_unlock(m); }

typedef struct { void (*fn)(void *); void *arg; } Tramp;
static void *tramp(void *t) { Tramp x = *(Tramp *)t; free(t); x.fn(x.arg); return NULL; }
int thread_start(void (*fn)(void *), void *arg) {
    pthread_t th; Tramp *t = malloc(sizeof *t); t->fn = fn; t->arg = arg;
    if (pthread_create(&th, NULL, tramp, t)) { free(t); return -1; }
    pthread_detach(th);
    return 0;
}
void sleep_ms(int ms) { struct timespec ts = {ms / 1000, (ms % 1000) * 1000000L}; nanosleep(&ts, NULL); }

void proc_close_out(Proc *p) { if (p->out_r >= 0) close(p->out_r); p->out_r = -1; }
double now_s(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }
