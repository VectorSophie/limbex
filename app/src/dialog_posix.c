// Linux: zenity or kdialog if installed (both are what desktop file pickers are on GNOME/KDE). No picker -> false,
// and the caller keeps the old value; paths can still be typed in Settings.
#define _GNU_SOURCE
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

static bool run(const char *const argv[], char *out, int cap) {
    int fd[2];
    if (pipe(fd)) return false;
    pid_t pid = fork();
    if (pid == 0) { dup2(fd[1], 1); close(fd[0]); close(fd[1]); execvp(argv[0], (char *const *)argv); _exit(127); }
    close(fd[1]);
    int n = 0, k;
    while (n < cap - 1 && (k = (int)read(fd[0], out + n, cap - 1 - n)) > 0) n += k;
    close(fd[0]);
    int st; waitpid(pid, &st, 0);
    out[n] = 0;
    while (n && (out[n - 1] == '\n' || out[n - 1] == '\r')) out[--n] = 0;
    return WIFEXITED(st) && WEXITSTATUS(st) == 0 && n > 0;
}

static bool have(const char *exe) {
    char p[1200]; const char *path = getenv("PATH");
    for (const char *s = path; s && *s;) {
        const char *e = strchr(s, ':'); int l = e ? (int)(e - s) : (int)strlen(s);
        snprintf(p, sizeof p, "%.*s/%s", l, s, exe);
        if (access(p, X_OK) == 0) return true;
        s = e ? e + 1 : NULL;
    }
    return false;
}

static bool pick(const char *title, bool folder, char *out, int cap) {
    if (have("zenity")) {
        const char *a[] = {"zenity", "--file-selection", "--title", title, folder ? "--directory" : NULL, NULL};
        return run(a, out, cap);
    }
    if (have("kdialog")) {
        const char *a[] = {"kdialog", "--title", title, folder ? "--getexistingdirectory" : "--getopenfilename", ".", NULL};
        return run(a, out, cap);
    }
    return false;
}

bool dialog_folder(const char *title, char *out, int cap) { return pick(title, true, out, cap); }
bool dialog_file(const char *title, char *out, int cap) { return pick(title, false, out, cap); }

void open_folder(const char *p) {
    if (fork() == 0) {
        setsid();
        execlp("xdg-open", "xdg-open", p, (char *)NULL);
        _exit(127);
    }
}
