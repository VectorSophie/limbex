// xin: drive an X display with XTest for end-to-end checks under Xvfb (dev only; needs libXtst).
// xin move X Y | click | ctrlclick | key NAME | ckey NAME (with ctrl) | type TEXT | sleep MS | resize W H
#include <X11/Xlib.h>
#include <X11/keysym.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
int XTestFakeKeyEvent(Display *, unsigned, Bool, unsigned long);
int XTestFakeButtonEvent(Display *, unsigned, Bool, unsigned long);
int XTestFakeMotionEvent(Display *, int, int, int, unsigned long);

static Display *d;
static void key(KeySym ks, int down) { XTestFakeKeyEvent(d, XKeysymToKeycode(d, ks), down, 0); XFlush(d); usleep(30000); }
static void tap(KeySym ks) { key(ks, 1); key(ks, 0); }

int main(int argc, char **argv) {
    if (!(d = XOpenDisplay(NULL))) { fprintf(stderr, "no display\n"); return 1; }
    for (int i = 1; i < argc; i++) {
        const char *c = argv[i];
        if (!strcmp(c, "move")) { XTestFakeMotionEvent(d, 0, atoi(argv[i + 1]), atoi(argv[i + 2]), 0); XFlush(d); i += 2; usleep(60000); }
        else if (!strcmp(c, "click")) { XTestFakeButtonEvent(d, 1, 1, 0); XFlush(d); usleep(50000); XTestFakeButtonEvent(d, 1, 0, 0); XFlush(d); usleep(120000); }
        else if (!strcmp(c, "ctrlclick")) { key(XK_Control_L, 1); XTestFakeButtonEvent(d, 1, 1, 0); XFlush(d); usleep(50000); XTestFakeButtonEvent(d, 1, 0, 0); XFlush(d); usleep(50000); key(XK_Control_L, 0); usleep(120000); }
        else if (!strcmp(c, "key")) tap(XStringToKeysym(argv[++i])), usleep(80000);
        else if (!strcmp(c, "ckey")) { key(XK_Control_L, 1); tap(XStringToKeysym(argv[++i])); key(XK_Control_L, 0); usleep(80000); }
        else if (!strcmp(c, "type")) for (const char *t = argv[++i]; *t; t++) tap(*t == ' ' ? XK_space : (KeySym)(unsigned char)*t);
        else if (!strcmp(c, "sleep")) usleep(atoi(argv[++i]) * 1000);
        else if (!strcmp(c, "resize")) {
            Window w; int rev; XGetInputFocus(d, &w, &rev);
            if (w == PointerRoot || w == None) { Window r, ch, *kids; unsigned n; XQueryTree(d, DefaultRootWindow(d), &r, &ch, &kids, &n); w = n ? kids[n - 1] : w; }
            XResizeWindow(d, w, atoi(argv[i + 1]), atoi(argv[i + 2])); XFlush(d); i += 2; usleep(300000);
        }
    }
    XCloseDisplay(d);
    return 0;
}
