/* POE2Coach.exe - starts the bundled Python with the app.
   1. If the app downloaded an update (app.new\.ready), swap it in: app -> app.old, app.new -> app.
   2. Sets Tcl/Tk paths, then runs: runtime\pythonw.exe -I -X utf8 app\run_coach.pyw
   Build: x86_64-w64-mingw32-windres launcher.rc -O coff -o res.o
          x86_64-w64-mingw32-gcc -O2 -municode -mwindows launcher.c res.o -lshell32 -o POE2Coach.exe */
#include <windows.h>
#include <shellapi.h>

#define N 4096
static void msg(const wchar_t *t) { MessageBoxW(NULL, t, L"POE2 코치", MB_ICONWARNING); }
static wchar_t *join(wchar_t *out, const wchar_t *a, const wchar_t *b) {
    if (lstrlenW(a) + lstrlenW(b) >= N) { out[0] = 0; return out; }
    lstrcpyW(out, a); lstrcatW(out, b); return out;
}

static int exists(const wchar_t *p) { return GetFileAttributesW(p) != INVALID_FILE_ATTRIBUTES; }

static void remove_tree(const wchar_t *p) {
    static wchar_t from[N + 2];
    if (!exists(p) || lstrlenW(p) >= N) return;
    lstrcpyW(from, p);
    from[lstrlenW(p) + 1] = 0;                       /* SHFileOperation wants a double-NUL list */
    SHFILEOPSTRUCTW op = {0};
    op.wFunc = FO_DELETE;
    op.pFrom = from;
    op.fFlags = FOF_NO_UI;
    SHFileOperationW(&op);
}

/* The running app unpacked a verified update into app.new and wrote app.new\.ready.
   The old app may still be closing, so retry the rename for a while. */
static void apply_update(const wchar_t *dir) {
    static wchar_t ready[N], app[N], fresh[N], old[N];
    join(ready, dir, L"\\app.new\\.ready");
    if (!ready[0] || !exists(ready)) return;
    join(app, dir, L"\\app");
    join(fresh, dir, L"\\app.new");
    join(old, dir, L"\\app.old");
    remove_tree(old);
    if (exists(old)) {                               /* a leftover we can't delete: move it out of the way */
        static wchar_t aside[N];
        wsprintfW(aside, L"%s.%lu", old, (unsigned long)GetTickCount());
        MoveFileExW(old, aside, 0);
    }
    int moved = 0;
    for (int i = 0; i < 60 && !moved; i++) {
        moved = MoveFileExW(app, old, 0);
        if (!moved) Sleep(250);
    }
    if (!moved) return;                              /* try again next start */
    if (!MoveFileExW(fresh, app, 0)) {
        MoveFileExW(old, app, 0);                    /* put the old app back */
        return;
    }
    join(ready, dir, L"\\app\\.ready");
    DeleteFileW(ready);
    remove_tree(old);
}

int WINAPI wWinMain(HINSTANCE h, HINSTANCE p, PWSTR cmd, int show) {
    static wchar_t dir[N], exe[N], script[N], line[3 * N], buf[N], path[32768], newpath[40000];
    DWORD n = GetModuleFileNameW(NULL, dir, N);
    if (!n || n >= N) { msg(L"프로그램 위치를 확인하지 못했어요."); return 1; }
    wchar_t *slash = NULL;
    for (wchar_t *c = dir; *c; c++) if (*c == L'\\') slash = c;
    if (!slash) return 1;
    *slash = 0;
    apply_update(dir);
    join(exe, dir, L"\\runtime\\pythonw.exe");
    join(script, dir, L"\\app\\run_coach.pyw");
    if (!exe[0] || !script[0] || GetFileAttributesW(exe) == INVALID_FILE_ATTRIBUTES ||
        GetFileAttributesW(script) == INVALID_FILE_ATTRIBUTES) {
        msg(L"runtime 또는 app 폴더가 없어요. 설치 파일로 다시 설치해 주세요.");
        return 1;
    }
    SetEnvironmentVariableW(L"TCL_LIBRARY", join(buf, dir, L"\\runtime\\Library\\lib\\tcl8.6"));
    SetEnvironmentVariableW(L"TK_LIBRARY", join(buf, dir, L"\\runtime\\Library\\lib\\tk8.6"));
    DWORD m = GetEnvironmentVariableW(L"PATH", path, 32768);
    if (m >= 32768) path[0] = 0;
    lstrcpyW(newpath, dir); lstrcatW(newpath, L"\\runtime\\Library\\bin;");
    lstrcatW(newpath, dir); lstrcatW(newpath, L"\\runtime;");
    lstrcatW(newpath, path);
    SetEnvironmentVariableW(L"PATH", newpath);
    lstrcpyW(line, L"\""); lstrcatW(line, exe); lstrcatW(line, L"\" -I -X utf8 \"");
    lstrcatW(line, script); lstrcatW(line, L"\"");
    STARTUPINFOW si = { sizeof si };
    PROCESS_INFORMATION pi;
    if (!CreateProcessW(exe, line, NULL, NULL, FALSE, 0, NULL, dir, &si, &pi)) {
        msg(L"파이썬을 시작하지 못했어요. 백신 프로그램이 막았는지 확인하세요.");
        return 1;
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return 0;
}
