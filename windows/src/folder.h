// SPDX-License-Identifier: GPL-3.0-or-later
// The folder of the projects, one .doodle each: Documenti\Doodle Music, or one you choose (OneDrive
// and any other). The page decides what to write and what to read (web/app.html, "Progetti in File");
// here are the files, with the same messages as ios/Sources/ProjectFolder.swift and FileBridge.swift:
//   where                          { id, kind, path, ok }
//   own / choose(path)             the folder changes; the same answer
//   list                           [{ path, size, modified, away }], paths from the folder, with /
//   inside file                    the path in the folder of a file opened with the app, or null
//   open path                      [token, size], then read token at size (base64) and close token
//   write path at last was data    in pieces; with the last one the file takes its place
//   move path to, trash path       trash is the Recycle Bin
// `was` is "size,modified" of the file as the page knows it, or empty for a new one: when what is
// there is something else, it is not touched and the answer is the error "changed".
// All of it runs on one thread of its own (Worker in main.cpp): a slow disk never stops the page.
#pragma once
#include "common.h"
#include <map>

struct Refused { std::wstring why; };

class ProjectFolder {
public:
    using Args = std::vector<std::wstring>;  // do, path, to/at, size/last, was, data

    // The answer as JSON; throws Refused.
    std::wstring answer(const Args& a) {
        const std::wstring& what = a[0];
        if (what == L"where") return where();
        if (what == L"own") { RegDeleteKeyValueW(HKEY_CURRENT_USER, APP_KEY, L"Folder"); return where(); }
        if (what == L"list") return list();
        if (what == L"inside") { std::wstring p = inside(a[1]); return p.empty() ? L"null" : quoted(p); }
        if (what == L"open") { auto [token, size] = lend(file(a[1])); return L"[" + std::to_wstring(token) + L"," + std::to_wstring(size) + L"]"; }
        if (what == L"read") return readPiece(_wtoi(a[1].c_str()), _wtoi64(a[2].c_str()), _wtoi(a[3].c_str()));
        if (what == L"close") { lent_.erase(_wtoi(a[1].c_str())); return L"true"; }
        if (what == L"write") return write(a);
        if (what == L"move") return move(file(a[1]), file(a[2]));
        if (what == L"trash") { trash(file(a[1])); return L"true"; }
        throw Refused{L"message"};
    }

    std::wstring choose(std::wstring dir) {
        while (dir.size() > 3 && dir.back() == L'\\') dir.pop_back();
        const std::wstring sub = subfolder(dir);
        if (!sub.empty()) dir += (dir.back() == L'\\' ? L"" : L"\\") + sub;
        make(dir);
        if (!isFolder(dir)) throw Refused{systemError(GetLastError())};
        regText(L"Folder", dir);
        return where();
    }

    // A file for the page to read: its number and size.
    std::pair<int, int64_t> lend(const std::wstring& path) {
        FileHandle f(CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING, FILE_FLAG_SEQUENTIAL_SCAN, nullptr));
        LARGE_INTEGER size;
        if (!f || !GetFileSizeEx(f.h, &size)) fail();
        lent_[++token_] = std::move(f);
        return {token_, size.QuadPart};
    }

private:
    std::map<int, FileHandle> lent_;
    int token_ = 0;
    struct { std::wstring path, temp; FileHandle file; int64_t at = 0; } writing_;

    [[noreturn]] static void fail() { throw Refused{systemError(GetLastError())}; }

    static bool isFolder(const std::wstring& p) {
        DWORD a = GetFileAttributesW(p.c_str());
        return a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_DIRECTORY);
    }
    static void make(const std::wstring& dir) { if (!isFolder(dir)) SHCreateDirectoryExW(nullptr, dir.c_str(), nullptr); }
    static bool endsWith(const std::wstring& s, const wchar_t* end) {
        size_t n = wcslen(end);
        return s.size() >= n && !_wcsicmp(s.c_str() + s.size() - n, end);
    }

    static std::wstring documents() { return testFolder().empty() ? knownFolder(FOLDERID_Documents) : testFolder() + L"\\documents"; }

    // The folder in use, or empty when the chosen one is not there (its drive is unplugged, say).
    static std::wstring root() {
        std::wstring chosen = regText(L"Folder");
        if (chosen.empty()) {
            chosen = documents() + L"\\" + APP_NAME;
            make(chosen);
        }
        return isFolder(chosen) ? chosen : L"";
    }

    static std::wstring where() {
        const std::wstring chosen = regText(L"Folder"), at = root();
        std::wstring id = L"app", path;
        if (!chosen.empty()) { id = chosen; CharLowerW(id.data()); }
        if (!at.empty()) {  // its last two names, as Explorer writes them (Documenti)
            Com<IShellItem> item, parent;
            CoText name, above;
            if (SUCCEEDED(SHCreateItemFromParsingName(at.c_str(), nullptr, __uuidof(IShellItem), item.outv()))) {
                item->GetDisplayName(SIGDN_NORMALDISPLAY, &name);
                if (SUCCEEDED(item->GetParent(parent.out()))) parent->GetDisplayName(SIGDN_NORMALDISPLAY, &above);
            }
            if (above.p) path = quoted(above.str()) + L",";
            path += quoted(name.p ? name.str() : at);
        }
        return L"{\"id\":" + quoted(id) + L",\"kind\":" + (chosen.empty() ? L"\"app\"" : L"\"other\"") + L",\"path\":[" + path + L"],\"ok\":" + (at.empty() ? L"false}" : L"true}");
    }

    // A folder with other things in it gets a "Doodle Music" of its own inside.
    static std::wstring subfolder(const std::wstring& dir) {
        if (endsWith(dir, L"\\Doodle Music")) return L"";
        if (isFolder(dir + L"\\" + APP_NAME)) return APP_NAME;
        bool empty = true, doodles = false;
        WIN32_FIND_DATAW f;
        HANDLE h = FindFirstFileW((dir + L"\\*").c_str(), &f);
        if (h != INVALID_HANDLE_VALUE) {
            do {
                if (f.cFileName[0] == L'.' || (f.dwFileAttributes & FILE_ATTRIBUTE_HIDDEN)) continue;
                empty = false;
                if (endsWith(f.cFileName, L".doodle")) doodles = true;
            } while (FindNextFileW(h, &f));
            FindClose(h);
        }
        return empty || doodles ? L"" : APP_NAME;
    }

    // A path of the page as a file inside the folder, and never outside.
    static std::wstring file(const std::wstring& path) {
        const std::wstring top = root();
        if (top.empty()) throw Refused{L"folder"};
        if (path.empty() || path.find_first_of(L"\\:*?\"<>|") != std::wstring::npos || !endsWith(path, L".doodle")) throw Refused{L"path"};
        std::wstring out = top;
        if (out.back() == L'\\') out.pop_back();
        for (size_t at = 0; at <= path.size();) {
            size_t end = std::min(path.find(L'/', at), path.size());
            const std::wstring part = path.substr(at, end - at);
            if (part.empty() || part[0] == L'.' || part.back() == L'.' || part.back() == L' ') throw Refused{L"path"};
            out += L"\\" + part;
            at = end + 1;
        }
        return out;
    }

    static std::wstring full(const std::wstring& p) {
        FileHandle f(CreateFileW(p.c_str(), 0, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, nullptr));
        if (!f) return L"";
        std::wstring s(32768, 0);
        DWORD n = GetFinalPathNameByHandleW(f.h, s.data(), (DWORD)s.size(), 0);
        s.resize(n < s.size() ? n : 0);
        return s;
    }
    static std::wstring inside(const std::wstring& path) {
        const std::wstring top = root();
        if (top.empty()) return L"";
        const std::wstring base = full(top) + L"\\", file = full(path);
        if (base.size() < 2 || file.size() <= base.size() || _wcsnicmp(file.c_str(), base.c_str(), base.size()) || !endsWith(file, L".doodle")) return L"";
        std::wstring rest = file.substr(base.size());
        for (wchar_t& c : rest) if (c == L'\\') c = L'/';
        return rest;
    }

    static int64_t millis(const FILETIME& t) { return (int64_t)(((uint64_t)t.dwHighDateTime << 32 | t.dwLowDateTime) / 10000) - 11644473600000LL; }
    // "size,modified", or empty when there is no such file.
    static std::wstring stamp(const std::wstring& path) {
        WIN32_FILE_ATTRIBUTE_DATA a;
        if (!GetFileAttributesExW(path.c_str(), GetFileExInfoStandard, &a) || (a.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) return L"";
        return std::to_wstring((int64_t)a.nFileSizeHigh << 32 | a.nFileSizeLow) + L"," + std::to_wstring(millis(a.ftLastWriteTime));
    }

    static void look(const std::wstring& dir, const std::wstring& prefix, int depth, std::wstring& out) {
        WIN32_FIND_DATAW f;
        HANDLE h = FindFirstFileExW((dir + L"\\*").c_str(), FindExInfoBasic, &f, FindExSearchNameMatch, nullptr, FIND_FIRST_EX_LARGE_FETCH);
        if (h == INVALID_HANDLE_VALUE) { if (prefix.empty()) fail(); return; }
        do {
            const std::wstring name = f.cFileName;
            if (name[0] == L'.') continue;
            if (f.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) {
                // not into a junction, which may lead back here (OneDrive's folders are another kind of link)
                const bool link = (f.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) && (f.dwReserved0 == IO_REPARSE_TAG_MOUNT_POINT || f.dwReserved0 == IO_REPARSE_TAG_SYMLINK);
                if (depth < 8 && !link) look(dir + L"\\" + name, prefix + name + L"/", depth + 1, out);
            } else if (endsWith(name, L".doodle")) {
                if (!out.empty()) out += L",";
                out += L"{\"path\":" + quoted(prefix + name) + L",\"size\":" + std::to_wstring((int64_t)f.nFileSizeHigh << 32 | f.nFileSizeLow)
                    + L",\"modified\":" + std::to_wstring(millis(f.ftLastWriteTime)) + L",\"away\":false}";
            }
        } while (FindNextFileW(h, &f));
        FindClose(h);
    }
    static std::wstring list() {
        const std::wstring top = root();
        if (top.empty()) throw Refused{L"folder"};
        std::wstring out;
        look(top, L"", 0, out);
        return L"[" + out + L"]";
    }

    std::wstring readPiece(int token, int64_t at, int size) {
        auto f = lent_.find(token);
        if (f == lent_.end() || at < 0 || size < 0 || size > 16 << 20) throw Refused{L"file"};
        std::vector<uint8_t> data(size);
        LARGE_INTEGER to; to.QuadPart = at;
        DWORD got = 0;
        if (!SetFilePointerEx(f->second.h, to, nullptr, FILE_BEGIN) || !ReadFile(f->second.h, data.data(), (DWORD)size, &got, nullptr)) fail();
        static const wchar_t* abc = L"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
        std::wstring out;
        out.reserve(got / 3 * 4 + 8);
        out += L'"';
        for (DWORD i = 0; i < got; i += 3) {
            uint32_t v = data[i] << 16 | (i + 1 < got ? data[i + 1] << 8 : 0) | (i + 2 < got ? data[i + 2] : 0);
            out += abc[v >> 18]; out += abc[v >> 12 & 63];
            out += i + 1 < got ? abc[v >> 6 & 63] : L'='; out += i + 2 < got ? abc[v & 63] : L'=';
        }
        return out += L'"';
    }

    static std::vector<uint8_t> bytes(const std::wstring& text) {
        std::vector<uint8_t> out;
        out.reserve(text.size() / 4 * 3);
        uint32_t v = 0; int bits = 0;
        for (wchar_t c : text) {
            int d = c >= L'A' && c <= L'Z' ? c - L'A' : c >= L'a' && c <= L'z' ? c - L'a' + 26 : c >= L'0' && c <= L'9' ? c - L'0' + 52 : c == L'+' ? 62 : c == L'/' ? 63 : -1;
            if (c == L'=') break;
            if (d < 0) throw Refused{L"message"};
            v = v << 6 | d; bits += 6;
            if (bits >= 8) { bits -= 8; out.push_back((uint8_t)(v >> bits)); }
        }
        return out;
    }

    static std::wstring parentOf(const std::wstring& p) { return p.substr(0, p.rfind(L'\\')); }

    void dropWriting() {
        writing_.file.close();
        if (!writing_.temp.empty()) DeleteFileW(writing_.temp.c_str());
        writing_.path.clear(); writing_.temp.clear(); writing_.at = 0;
    }
    // Beside the file, hidden, until it is whole: then it takes the file's place in one go. Closed
    // halfway, the old file is still there (and OneDrive does not send a .tmp).
    std::wstring write(const Args& a) {
        const std::wstring dest = file(a[1]);
        const int64_t at = _wtoi64(a[2].c_str());
        if (at == 0) {
            dropWriting();
            make(parentOf(dest));
            writing_.path = dest;
            writing_.temp = parentOf(dest) + L"\\~doodle-" + std::to_wstring(GetCurrentProcessId()) + L".tmp";
            writing_.file = FileHandle(CreateFileW(writing_.temp.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_HIDDEN, nullptr));
            if (!writing_.file) { DWORD e = GetLastError(); writing_.temp.clear(); throw Refused{systemError(e)}; }
        }
        if (writing_.path != dest || writing_.at != at) throw Refused{L"message"};
        try {
            const std::vector<uint8_t> data = bytes(a[5]);
            DWORD put = 0;
            if (!WriteFile(writing_.file.h, data.data(), (DWORD)data.size(), &put, nullptr) || put != data.size()) fail();
            writing_.at += put;
            if (a[3] != L"1") return L"true";
            if (!FlushFileBuffers(writing_.file.h)) fail();
            writing_.file.close();
            if (stamp(dest) != a[4]) throw Refused{L"changed"};
            SetFileAttributesW(writing_.temp.c_str(), FILE_ATTRIBUTE_NORMAL);
            // a virus scanner or OneDrive may hold the old file for a moment
            for (int tries = 0; !MoveFileExW(writing_.temp.c_str(), dest.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH); tries++) {
                const DWORD e = GetLastError();
                if (tries == 5 || (e != ERROR_SHARING_VIOLATION && e != ERROR_ACCESS_DENIED)) throw Refused{systemError(e)};
                Sleep(100);
            }
            writing_.temp.clear();
            dropWriting();
            return L"[" + stamp(dest) + L"]";
        } catch (...) { dropWriting(); throw; }
    }

    static std::wstring move(const std::wstring& from, const std::wstring& to) {
        make(parentOf(to));
        if (!MoveFileExW(from.c_str(), to.c_str(), 0)) fail();
        tidy(parentOf(from));
        return L"[" + stamp(to) + L"]";
    }

    static void trash(const std::wstring& path) {
        Com<IFileOperation> op;
        Com<IShellItem> item;
        HRESULT hr = CoCreateInstance(CLSID_FileOperation, nullptr, CLSCTX_ALL, __uuidof(IFileOperation), op.outv());
        if (SUCCEEDED(hr)) hr = op->SetOperationFlags(FOF_ALLOWUNDO | FOF_NO_UI | 0x00080000 /* FOFX_RECYCLEONDELETE */);
        if (SUCCEEDED(hr)) hr = SHCreateItemFromParsingName(path.c_str(), nullptr, __uuidof(IShellItem), item.outv());
        if (SUCCEEDED(hr)) hr = op->DeleteItem(item.get(), nullptr);
        if (SUCCEEDED(hr)) hr = op->PerformOperations();
        BOOL stopped = FALSE;
        if (SUCCEEDED(hr)) op->GetAnyOperationsAborted(&stopped);
        if (FAILED(hr) || stopped) throw Refused{systemError(FAILED(hr) ? (DWORD)hr : ERROR_CANCELLED)};
        tidy(parentOf(path));
    }

    // The folders left empty by a move or a deletion go (only when there is nothing inside).
    static void tidy(std::wstring dir) {
        const std::wstring top = root();
        while (!top.empty() && dir.size() > top.size() && !_wcsnicmp(dir.c_str(), top.c_str(), top.size()) && RemoveDirectoryW(dir.c_str())) dir = parentOf(dir);
    }
};
