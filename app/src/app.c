// Screens arrive in Task 9; for now a window that shows the backend connection.
#include "ipc.h"
#include "raylib.h"

int app_run(void) {
    SetConfigFlags(FLAG_WINDOW_RESIZABLE | FLAG_WINDOW_HIGHDPI | FLAG_VSYNC_HINT);
    InitWindow(1280, 800, "limbex");
    ipc_init();
    while (!WindowShouldClose()) {
        ipc_poll();
        BeginDrawing();
        ClearBackground((Color){8, 7, 7, 255});
        static const char *names[] = {"starting", "up", "restarting", "down"};
        DrawText(TextFormat("backend: %s %s", names[ipc_state()], ipc_error()), 20, 20, 20, (Color){222, 214, 200, 255});
        EndDrawing();
    }
    ipc_shutdown(3.0);
    CloseWindow();
    return 0;
}
