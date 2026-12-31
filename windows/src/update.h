// SPDX-License-Identifier: GPL-3.0-or-later
// Doodle.exe updates itself from the "windows-app" release on GitHub, in the background.
//
// Beside Doodle.exe the release has Doodle.version, one line: when it was committed, the SHA-256
// and the size of the .exe. A newer one is downloaded, checked, and put where this one is: Windows
// lets a running .exe be renamed, so the window stays as it is and the next launch opens the new one.
// The page has its own, quicker way (site.h): here is the Windows part, and the sounds of the site.
#pragma once
#include "net.h"
#include <bcrypt.h>
#include <sstream>

constexpr const wchar_t* RELEASE_URL = L"https://github.com/Cre-Pan/Grease-Pencil-to-Music/releases/download/windows-app";

inline const std::wstring& exePath() {
    static const std::wstring path = [] {
        std::wstring p(32768, 0);
        p.resize(GetModuleFileNameW(nullptr, p.data(), (DWORD)p.size()));
        return p;
    }();
    return path;
}
inline std::wstring oldExe() { return exePath() + L".old"; }

// At launch: the one before the update is no longer running.
inline void dropOldExe() { DeleteFileW(oldExe().c_str()); }

inline std::string sha256(const std::string& data) {
    UCHAR hash[32];
    if (BCryptHash(BCRYPT_SHA256_ALG_HANDLE, nullptr, 0, (PUCHAR)data.data(), (ULONG)data.size(), hash, sizeof hash)) return "";
    std::string hex;
    for (UCHAR b : hash) { hex += "0123456789abcdef"[b >> 4]; hex += "0123456789abcdef"[b & 15]; }
    return hex;
}

// Asked now and then (Site::refresh), never by two threads at once.
inline void updateExe(int64_t mine) {
    static int64_t have = mine;  // what is on the disk, once updated
    const std::wstring from = testFeed().empty() ? RELEASE_URL : testFeed();
    const Answer line = fetch(from + L"/Doodle.version", 4096);
    if (line.status != 200) return;
    std::istringstream in(line.body);
    int64_t date = 0; std::string sum; size_t size = 0;
    if (!(in >> date >> sum >> size) || date <= have || sum.size() != 64 || size > 256u << 20) return;
    const Answer exe = fetch(from + L"/Doodle.exe", size);
    if (exe.status != 200 || exe.body.size() != size || exe.body.compare(0, 2, "MZ") || sha256(exe.body) != sum) return;

    const std::wstring next = exePath() + L".new";
    {
        FileHandle f(CreateFileW(next.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr));
        if (!f) return;  // a folder where this user cannot write: the .exe stays as it is
        DWORD put = 0;
        if (!WriteFile(f.h, exe.body.data(), (DWORD)size, &put, nullptr) || put != size || !FlushFileBuffers(f.h)) { f.close(); DeleteFileW(next.c_str()); return; }
    }
    // updated once already in this run, the file in its place is not the one running: it can be replaced
    bool done = MoveFileExW(next.c_str(), exePath().c_str(), MOVEFILE_REPLACE_EXISTING);
    if (!done && MoveFileExW(exePath().c_str(), oldExe().c_str(), MOVEFILE_REPLACE_EXISTING)) {
        done = MoveFileExW(next.c_str(), exePath().c_str(), 0);
        if (!done) MoveFileExW(oldExe().c_str(), exePath().c_str(), 0);
    }
    if (done) have = date; else DeleteFileW(next.c_str());
}
