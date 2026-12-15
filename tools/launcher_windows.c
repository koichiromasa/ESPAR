/* Launch the bundled CPython in the GUI process. Resolve all paths from the EXE. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <wchar.h>

static WCHAR root[32768], home[32768], dll[32768], path[32768];
static int fail(LPCWSTR text) {
    MessageBoxW(NULL, text, L"ESPAR", MB_ICONERROR | MB_OK);
    return 1;
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE prev, PWSTR args, int show) {
    DWORD n = GetModuleFileNameW(NULL, root, 32768);
    if (!n || n >= 32600 || !wcsrchr(root, L'\\'))
        return fail(L"Cannot locate ESPAR.exe. Extract the ZIP to a shorter local path.");
    *wcsrchr(root, L'\\') = 0;
    swprintf(home, 32768, L"%ls\\python", root);
    swprintf(dll, 32768, L"%ls\\python312.dll", home);
    swprintf(path, 32768, L"%ls\\runtime", root);
    SetEnvironmentVariableW(L"ESPAR_RUNTIME", path);
    swprintf(path, 32768, L"%ls\\java\\bin\\java.exe", root);
    SetEnvironmentVariableW(L"ESPAR_JAVA", path);
    SetEnvironmentVariableW(L"MPLBACKEND", L"Agg");
    SetEnvironmentVariableW(L"QT_PLUGIN_PATH", NULL);
    SetEnvironmentVariableW(L"QT_QPA_PLATFORM_PLUGIN_PATH", NULL);
    if (!SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS) || !AddDllDirectory(home))
        return fail(L"Cannot set up the bundled Windows runtime.");
    HMODULE lib = LoadLibraryExW(dll, NULL, LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR |
                                          LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
    if (!lib) return fail(L"Cannot load Python. Extract the entire ZIP before starting ESPAR.");
    void (__cdecl *set_home)(const wchar_t*) = (void*)GetProcAddress(lib, "Py_SetPythonHome");
    int (__cdecl *run)(int, wchar_t**) = (void*)GetProcAddress(lib, "Py_Main");
    if (!set_home || !run) return fail(L"The Python runtime does not match this build.");
    set_home(home);
    swprintf(path, 32768, L"%ls\\pythonw.exe", home);
    wchar_t *argv[] = {path, L"-I", L"-B", L"-X", L"utf8", L"-m", L"espar", L"--gui", NULL};
    if (run(8, argv)) return fail(L"ESPAR could not start. Run Check_Windows.cmd for diagnostics.");
    return 0;
}
