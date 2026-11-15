/*
 * GenSec wrapper: EDK2's GenSec does not create the directory for its -o output, and on
 * this host the BaseTools build does not create Build/<pkg>/<mode>_CLANGPDB/FV/Ffs/<GUID><NAME>/
 * either, so every section step dies with "GenSec: ERROR 0001: Error opening file for writing".
 * This wrapper creates the parent directories and then runs the real GenSec, whose path comes
 * from GEN_SEC_REAL (never hard-coded, so the toolchain can move).
 *
 * Build: zig cc --target=x86_64-windows-gnu -o GenSec.exe GenSec.c
 */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <process.h>

static void make_parent_dirs(const char *path)
{
    char buf[MAX_PATH * 4];
    size_t i;

    strncpy(buf, path, sizeof(buf) - 1);
    buf[sizeof(buf) - 1] = '\0';

    for (i = 3; buf[i]; i++) {
        if (buf[i] == '\\' || buf[i] == '/') {
            char saved = buf[i];
            buf[i] = '\0';
            CreateDirectoryA(buf, NULL);
            buf[i] = saved;
        }
    }
}

int main(int argc, char **argv)
{
    const char *env = getenv("GEN_SEC_REAL");
    static char fallback[MAX_PATH * 4];
    const char *real;
    char cmdline[32768];
    STARTUPINFOA si;
    PROCESS_INFORMATION pi;
    DWORD status = 0;
    DWORD self_len;
    char self[MAX_PATH * 4];
    int i;

    /* Default: a GenSec_real.exe sitting next to this wrapper, so the wrapper can simply
       replace the real GenSec in a BaseTools bin directory. */
    self_len = GetModuleFileNameA(NULL, self, sizeof(self));
    snprintf(fallback, sizeof(fallback), "%.*s", (int)(self_len > 0 ? self_len : 0), self);
    {
        char *slash = strrchr(fallback, '\\');
        if (slash != NULL)
            strcpy(slash + 1, "GenSec_real.exe");
    }

    real = (env != NULL && env[0] != '\0') ? env : fallback;
    if (GetFileAttributesA(real) == INVALID_FILE_ATTRIBUTES) {
        fprintf(stderr, "GenSec wrapper: real GenSec not found at %s\n", real);
        return 1;
    }

    for (i = 1; i < argc - 1; i++) {
        if ((strcmp(argv[i], "-o") == 0) || (strcmp(argv[i], "--output") == 0))
            make_parent_dirs(argv[i + 1]);
    }

    /* Rebuild the command line: "<real GenSec>" <original args...> */
    snprintf(cmdline, sizeof(cmdline), "\"%s\"", real);
    for (i = 1; i < argc; i++) {
        size_t used = strlen(cmdline);
        if (used + strlen(argv[i]) + 4 >= sizeof(cmdline))
            break;
        strcat(cmdline, " \"");
        strcat(cmdline, argv[i]);
        strcat(cmdline, "\"");
    }

    ZeroMemory(&si, sizeof(si));
    si.cb = sizeof(si);
    ZeroMemory(&pi, sizeof(pi));

    /* Do not inherit our handles: the real GenSec prints localised (cp949 here) text that EDK2's
       UTF-8 decoder cannot read, which turns every section step into a build crash. */
    if (!CreateProcessA(NULL, cmdline, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi)) {
        fprintf(stderr, "GenSec wrapper: cannot start %s (error %lu)\n", real, GetLastError());
        return 1;
    }

    WaitForSingleObject(pi.hProcess, INFINITE);
    GetExitCodeProcess(pi.hProcess, &status);
    CloseHandle(pi.hProcess);
    CloseHandle(pi.hThread);

    /* Optional trace: set GEN_SEC_TRACE to a file path when the wrapper's behaviour has to be
       explained from a build log that only records nmake's exit code. */
    {
        static char tracepath[MAX_PATH * 4];
        const char *envt = getenv("GEN_SEC_TRACE");
        const char *trace = envt;
        if (trace == NULL || trace[0] == '\0') {
            /* Default to a log beside this executable, so a trace survives environments that drop
               our variables (stuart rebuilds the child environment). */
            snprintf(tracepath, sizeof(tracepath), "%s", self);
            {
                char *slash = strrchr(tracepath, '\\');
                if (slash != NULL)
                    strcpy(slash + 1, "gensec-trace.log");
            }
            trace = tracepath;
        }
        if (trace != NULL) {
            FILE *f = fopen(trace, "a");
            if (f != NULL) {
                fprintf(f, "exit=%lu real=%s\n  cmd=%s\n", (unsigned long)status, real, cmdline);
                fclose(f);
            }
        }
    }

    return (int)status;
}
