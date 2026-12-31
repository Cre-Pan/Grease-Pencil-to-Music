// SPDX-License-Identifier: GPL-3.0-or-later
// Doodle.exe puts itself in its place, with no questions: opened from wherever it was downloaded, it
// copies itself in %LOCALAPPDATA%\Programs\Doodle Music (as programs of one user do), makes its icon on
// the desktop and in the Start menu, and goes on from there. Windows lists it in Impostazioni > App,
// where it is removed (Doodle.exe --uninstall); the projects stay.
#pragma once
#include "common.h"
#include "update.h"
#include <objbase.h>
#include <propkey.h>
#include <propvarutil.h>
#include <shobjidl.h>

constexpr const wchar_t* APP_ID = L"CrePan.DoodleMusic";
constexpr const wchar_t* LISTED = L"Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\DoodleMusic";

// In the tests the folders of the user are folders of theirs, and only the one about this installs.
inline bool mayInstall() { return testFolder().empty() || !env(L"DOODLE_TEST_INSTALL").empty(); }
inline std::wstring userPlace(REFKNOWNFOLDERID id, const wchar_t* test) {
    if (testFolder().empty()) return knownFolder(id);
    const std::wstring dir = testFolder() + L"\\" + test;
    SHCreateDirectoryExW(nullptr, dir.c_str(), nullptr);
    return dir;
}
inline std::wstring homeFolder() { return userPlace(FOLDERID_UserProgramFiles, L"programs") + L"\\" + APP_NAME; }
inline std::wstring homeExe() { return homeFolder() + L"\\Doodle.exe"; }
inline std::wstring desktopIcon() { return userPlace(FOLDERID_Desktop, L"desktop") + L"\\" + APP_NAME + L".lnk"; }
inline std::wstring menuIcon() { return userPlace(FOLDERID_Programs, L"menu") + L"\\" + APP_NAME + L".lnk"; }
inline bool atHome() { return !_wcsicmp(exePath().c_str(), homeExe().c_str()); }

inline bool makeIcon(const std::wstring& at) {
    Com<IShellLinkW> link;
    if (FAILED(CoCreateInstance(CLSID_ShellLink, nullptr, CLSCTX_INPROC_SERVER, __uuidof(IShellLinkW), link.outv()))) return false;
    link->SetPath(homeExe().c_str());
    link->SetWorkingDirectory(homeFolder().c_str());
    link->SetDescription(APP_NAME);
    if (auto more = link.as<IPropertyStore>()) {  // pinned to the taskbar, it is the same app as its window
        PROPVARIANT id;
        if (SUCCEEDED(InitPropVariantFromString(APP_ID, &id))) { more->SetValue(PKEY_AppUserModel_ID, id); more->Commit(); PropVariantClear(&id); }
    }
    auto file = link.as<IPersistFile>();
    return file && SUCCEEDED(file->Save(at.c_str(), TRUE));
}

// The icons once (one thrown away does not come back), the entry of Windows at every new version.
inline void settleHome(int64_t date) {
    if (regText(L"Icons").empty()) {
        const bool desk = makeIcon(desktopIcon()), menu = makeIcon(menuIcon());
        if (desk && menu) regText(L"Icons", L"1");
    }
    const std::wstring now = std::to_wstring(date);
    if (regText(L"Installed") == now && !regText(L"UninstallString", LISTED).empty()) return;
    regText(L"DisplayName", APP_NAME, LISTED);
    regText(L"DisplayIcon", L"\"" + homeExe() + L"\",0", LISTED);
    regText(L"Publisher", L"Cre-Pan", LISTED);
    regText(L"InstallLocation", homeFolder(), LISTED);
    regText(L"UninstallString", L"\"" + homeExe() + L"\" --uninstall", LISTED);
    for (const wchar_t* no : {L"NoModify", L"NoRepair"}) { const DWORD one = 1; RegSetKeyValueW(HKEY_CURRENT_USER, LISTED, no, REG_DWORD, &one, sizeof one); }
    regText(L"Installed", now);
}

// True: the one at home goes on in place of this one, with these files. False: this one goes on, as it is.
// The caller holds the lock of the app: nobody is running the one at home.
inline bool goHome(int64_t date, const std::vector<std::wstring>& files, HANDLE& only) {
    const std::wstring home = homeExe();
    if (!PathFileExistsW(home.c_str()) || _wtoi64(regText(L"Installed").c_str()) < date) {
        SHCreateDirectoryExW(nullptr, homeFolder().c_str(), nullptr);
        const std::wstring next = home + L".new";
        FileHandle from(CreateFileW(exePath().c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING, FILE_FLAG_SEQUENTIAL_SCAN, nullptr));
        FileHandle to(CreateFileW(next.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr));
        std::vector<BYTE> piece(1 << 20);
        bool good = from && to;
        for (DWORD n = 0, put = 0; good; ) {
            good = ReadFile(from.h, piece.data(), (DWORD)piece.size(), &n, nullptr);
            if (!good || !n) break;
            good = WriteFile(to.h, piece.data(), n, &put, nullptr) && put == n;
        }
        good = good && FlushFileBuffers(to.h);
        to.close();
        if (!good || !MoveFileExW(next.c_str(), home.c_str(), MOVEFILE_REPLACE_EXISTING)) { DeleteFileW(next.c_str()); return false; }
        regText(L"Installed", std::to_wstring(date));
    }
    std::wstring line = L"\"" + home + L"\"";
    for (auto& f : files) line += L" \"" + f + L"\"";
    ReleaseMutex(only); CloseHandle(only); only = nullptr;  // it takes the lock
    STARTUPINFOW start{};
    start.cb = sizeof start;
    PROCESS_INFORMATION made{};
    if (!CreateProcessW(home.c_str(), line.data(), nullptr, nullptr, FALSE, 0, nullptr, homeFolder().c_str(), &start, &made)) return false;
    AllowSetForegroundWindow(made.dwProcessId);
    CloseHandle(made.hThread); CloseHandle(made.hProcess);
    return true;
}

// Everything it put on the computer, but the projects and the library.
inline void leaveHome() {
    DeleteFileW(desktopIcon().c_str());
    DeleteFileW(menuIcon().c_str());
    RegDeleteTreeW(HKEY_CURRENT_USER, LISTED);
    for (const wchar_t* v : {L"Icons", L"Installed"}) RegDeleteKeyValueW(HKEY_CURRENT_USER, APP_KEY, v);
    if (!atHome()) return;
    // a running .exe cannot be deleted, but it can be moved: Windows empties that folder by itself
    wchar_t temp[MAX_PATH + 1] = L"", gone[MAX_PATH] = L"";
    GetTempPathW(MAX_PATH + 1, temp);
    if (!GetTempFileNameW(temp, L"ddl", 0, gone) || !MoveFileExW(homeExe().c_str(), gone, MOVEFILE_REPLACE_EXISTING)) {
        DeleteFileW(gone);  // the temporary files are on another disk: beside the library, then
        MoveFileExW(homeExe().c_str(), (dataFolder() + L"\\Doodle.exe.old").c_str(), MOVEFILE_REPLACE_EXISTING);
    }
    dropOldExe();
    RemoveDirectoryW(homeFolder().c_str());
}
