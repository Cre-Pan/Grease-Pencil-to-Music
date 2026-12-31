// SPDX-License-Identifier: GPL-3.0-or-later
// The web app inside Doodle.exe, and its newest page.
//
// The whole site (docs/app: page, instruments, rooms, Voce) is one resource of the .exe, packed by
// windows/pack.py. Windows maps it in memory: nothing is unpacked, a file is read when it is asked for.
// The page always opens under the site's own address, from the computer, at once and with no network.
// The site is asked in the background: a newer page is kept, and the page offers it (__gp2mUpdate).
// As in ios/Sources/SitePage.swift.
#pragma once
#include "common.h"
#include "net.h"
#include <mutex>
#include <string_view>
#include <thread>
#include <unordered_map>

constexpr const wchar_t* SITE_URL = L"https://cre-pan.github.io/Grease-Pencil-to-Music/app/";

class Site {
public:
    // site.bin: "DOODLE1\n", when it was committed (i64), how many files (u32), then for each one
    // the length of its path (u16), the path, where it starts (u32) and its size (u32); then the data.
    bool open() {
        HRSRC found = FindResourceW(nullptr, L"SITE", RT_RCDATA);
        HGLOBAL loaded = found ? LoadResource(nullptr, found) : nullptr;
        const char* base = loaded ? (const char*)LockResource(loaded) : nullptr;
        if (!base || memcmp(base, "DOODLE1\n", 8)) return false;
        const char* p = base + 8;
        auto take = [&p](auto& v) { memcpy(&v, p, sizeof v); p += sizeof v; };
        uint32_t count;
        take(date_); take(count);
        files_.reserve(count);
        while (count--) {
            uint16_t len; uint32_t at, size;
            take(len);
            std::string_view path(p, len); p += len;
            take(at); take(size);
            files_.emplace(path, std::string_view(base + at, size));
        }
        return files_.count("index.html") > 0;
    }

    int64_t date() const { return date_; }

    // A file of the site, or null when this .exe was built before it (it comes from the network then).
    const std::string_view* file(const std::string& path) const {
        auto f = files_.find(path);
        return f == files_.end() ? nullptr : &f->second;
    }

    // The newest page on the computer: an older one would not know the nodes of a composition
    // saved by a newer one.
    std::string newestPage() {
        std::lock_guard<std::mutex> hold(lock_);
        std::string page;
        auto [when, tag] = stamp();
        if (when >= date_ && read(pageFile(), page) && whole(page)) return shown_ = page;
        return shown_ = std::string(files_.at("index.html"));
    }

    // Asks the site for a newer page, at most every ten minutes; found runs on the thread that asks,
    // and so does also, after it.
    void refresh(std::function<void()> found, std::function<void()> also) {
        ULONGLONG now = GetTickCount64();
        if (asking_ || (asked_ && now - asked_ < 600000)) return;
        asking_ = true;
        std::thread([this, now, found = std::move(found), also = std::move(also)] {
            SetThreadPriority(GetCurrentThread(), THREAD_MODE_BACKGROUND_BEGIN);  // never in the way of the sound
            bool answered = false;
            if (download(answered)) found();
            if (answered) also();
            if (answered) asked_ = now;  // no network: asked again when the window comes back
            asking_ = false;
        }).detach();
    }

private:
    std::unordered_map<std::string_view, std::string_view> files_;
    int64_t date_ = 0;
    std::mutex lock_;
    std::string shown_;
    std::atomic<bool> asking_{false};
    std::atomic<ULONGLONG> asked_{0};

    static std::wstring folder() {
        std::wstring d = dataFolder() + L"\\site";
        CreateDirectoryW(d.c_str(), nullptr);
        return d;
    }
    static std::wstring pageFile() { return folder() + L"\\index.html"; }
    static std::wstring stampFile() { return folder() + L"\\stamp.txt"; }

    static bool read(const std::wstring& path, std::string& out) {
        FileHandle f(CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_FLAG_SEQUENTIAL_SCAN, nullptr));
        LARGE_INTEGER size;
        if (!f || !GetFileSizeEx(f.h, &size) || size.QuadPart > 64 << 20) return false;
        out.resize((size_t)size.QuadPart);
        DWORD got = 0;
        return ReadFile(f.h, out.data(), (DWORD)out.size(), &got, nullptr) && got == out.size();
    }
    static bool write(const std::wstring& path, const std::string& data) {
        const std::wstring part = path + L".part";
        {
            FileHandle f(CreateFileW(part.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, 0, nullptr));
            DWORD put = 0;
            if (!f || !WriteFile(f.h, data.data(), (DWORD)data.size(), &put, nullptr) || put != data.size()) return false;
        }
        return MoveFileExW(part.c_str(), path.c_str(), MOVEFILE_REPLACE_EXISTING);
    }

    // When the page kept was published (seconds from 1970) and its ETag.
    static std::pair<int64_t, std::string> stamp() {
        std::string s;
        if (!read(stampFile(), s)) return {-1, ""};
        size_t cut = s.find('\n');
        if (cut == std::string::npos) return {-1, ""};
        return {_strtoi64(s.c_str(), nullptr, 10), s.substr(cut + 1)};
    }

    // A download cut short is not a page.
    static bool whole(const std::string& page) {
        return page.size() > 100000 && page.find("</html>", page.size() - 64) != std::string::npos;
    }

    bool download(bool& answered) {
        auto [had, tag] = stamp();
        if (GetFileAttributesW(pageFile().c_str()) == INVALID_FILE_ATTRIBUTES) tag.clear();
        const Answer got = fetch(testFeed().empty() ? SITE_URL : testFeed() + L"/app/", 64 << 20, tag);
        answered = got.status != 0;
        const std::string& page = got.body;
        const int64_t when = got.modified;
        if (got.status != 200 || !whole(page) || when < date_) return false;
        std::lock_guard<std::mutex> hold(lock_);
        DeleteFileW(stampFile().c_str());  // it goes last: without it the page is not used
        if (!write(pageFile(), page) || !write(stampFile(), std::to_string(when) + "\n" + got.etag)) return false;
        return page != shown_;
    }
};
