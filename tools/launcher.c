/* Apple Silicon launcher. Resolve paths relative to the .app, even after relocation. */
#include <mach-o/dyld.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char **argv) {
    char path[PATH_MAX], root[PATH_MAX], java[PATH_MAX], runtime[PATH_MAX], python[PATH_MAX];
    uint32_t n = sizeof(path);
    if (_NSGetExecutablePath(path, &n) || !realpath(path, root)) return 1;
    char *slash = strrchr(root, '/');
    if (!slash) return 1;
    *slash = 0;
    if (strlen(root) + 90 >= PATH_MAX) return 1;
    snprintf(java, sizeof(java), "%s/../Resources/java/Contents/Home/bin/java", root);
    snprintf(runtime, sizeof(runtime), "%s/../Resources/runtime", root);
    snprintf(python, sizeof(python), "%s/../Resources/python/bin/python3.12", root);
    setenv("ESPAR_RUNTIME", runtime, 1);
    setenv("ESPAR_JAVA", java, 1);
    setenv("MPLBACKEND", "Agg", 1);
    char *args[] = {python, "-I", "-B", "-m", "espar", "--gui", NULL};
    execv(python, args);
    perror("ESPAR");
    return 1;
}
