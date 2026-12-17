/* "goco invoice.exe": start the interactive German collection from the
   unpacked folder. It runs the bundled Python with the bundled manager configuration:

       runtime\python.exe -I -X utf8 -m goco.view.tui --config Konfiguration\config.json

   Build (any OS):  python -m ziglang cc -target x86_64-windows-gnu -O2 -municode
                    launcher.c -o "goco invoice.exe" -luser32
*/
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <wchar.h>

#define PATH_CHARS 32768

static int fail(const wchar_t *message)
{
    MessageBoxW(NULL, message, L"Rechnungsabruf", MB_OK | MB_ICONERROR);
    return 3;
}

int wmain(void)
{
    static wchar_t folder[PATH_CHARS], python[PATH_CHARS], config[PATH_CHARS], command[2 * PATH_CHARS];
    DWORD length = GetModuleFileNameW(NULL, folder, PATH_CHARS);
    if (length == 0 || length >= PATH_CHARS)
        return fail(L"Der Programmordner konnte nicht ermittelt werden.");
    wchar_t *slash = wcsrchr(folder, L'\\');
    if (slash)
        *slash = L'\0';

    swprintf(python, PATH_CHARS, L"%ls\\runtime\\python.exe", folder);
    swprintf(config, PATH_CHARS, L"%ls\\Konfiguration\\config.json", folder);
    if (GetFileAttributesW(python) == INVALID_FILE_ATTRIBUTES)
        return fail(L"Der Ordner \x201Eruntime\x201C fehlt. Bitte das ZIP vollst\x00E4ndig entpacken "
                    L"(Rechtsklick \x2192 Alle extrahieren) und das Programm im entpackten Ordner starten.");
    if (GetFileAttributesW(config) == INVALID_FILE_ATTRIBUTES)
        return fail(L"Die Datei \x201EKonfiguration\\config.json\x201C fehlt. Bitte das Paket erneut entpacken.");

    swprintf(command, 2 * PATH_CHARS, L"\"%ls\" -I -X utf8 -m goco.view.tui --config \"%ls\"", python, config);

    /* Ctrl+C belongs to the Python process; the launcher only waits for it. */
    SetConsoleCtrlHandler(NULL, TRUE);
    STARTUPINFOW startup = {0};
    PROCESS_INFORMATION process = {0};
    startup.cb = sizeof(startup);
    if (!CreateProcessW(python, command, NULL, NULL, TRUE, 0, NULL, folder, &startup, &process))
        return fail(L"Das Programm konnte nicht gestartet werden. Bitte das ZIP erneut entpacken.");
    WaitForSingleObject(process.hProcess, INFINITE);
    DWORD code = 1;
    GetExitCodeProcess(process.hProcess, &code);
    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
    return (int)code;
}
