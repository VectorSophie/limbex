// Child process with piped stdin/stdout + the two threading primitives the IPC reader needs.
// Windows: the child runs in a Job Object with KILL_ON_JOB_CLOSE, so the backend and every worker it spawns die
// with limbex even if limbex crashes. POSIX: the backend asks the kernel for that itself (PR_SET_PDEATHSIG).
#pragma once
typedef struct Proc {
#ifdef _WIN32
    void *process, *job, *in_w, *out_r;
#else
    int pid, in_w, out_r;
#endif
} Proc;

int proc_start(const char *const argv[], Proc *p);  // argv in UTF-8; 0 = started
int proc_write(Proc *p, const char *s, int n);      // all bytes or -1
int proc_read(Proc *p, char *buf, int cap);         // blocking; <= 0 on EOF
int proc_alive(Proc *p);
void proc_close_stdin(Proc *p);                     // backend exits on EOF
void proc_close_out(Proc *p);                       // the reader thread closes its end when done
int proc_wait(Proc *p, double secs);                // 1 = exited within secs
void proc_kill(Proc *p);                            // kill + release handles (Windows: the whole job)

void *mutex_new(void);
void mutex_lock(void *m);
void mutex_unlock(void *m);
int thread_start(void (*fn)(void *), void *arg);    // detached
void sleep_ms(int ms);
double now_s(void);                                 // monotonic seconds (raylib's GetTime needs a window)
