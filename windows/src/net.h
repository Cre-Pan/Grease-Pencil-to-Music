// SPDX-License-Identifier: GPL-3.0-or-later
// One GET with the proxy and the certificates of Windows, the whole answer in memory.
#pragma once
#include "common.h"
#include <winhttp.h>

struct Answer {
    DWORD status = 0;  // 0: no answer, or cut short
    int64_t modified = 0;  // Last-Modified (or now), in seconds from 1970
    std::string etag, body;
};

inline Answer fetch(const std::wstring& url, size_t limit, const std::string& tag = "") {
    struct Net { HINTERNET h; ~Net() { if (h) WinHttpCloseHandle(h); } };
    Answer a;
    wchar_t host[256] = L"";
    URL_COMPONENTS parts{};
    parts.dwStructSize = sizeof parts;
    parts.lpszHostName = host; parts.dwHostNameLength = 256;
    parts.dwUrlPathLength = (DWORD)-1;
    if (!WinHttpCrackUrl(url.c_str(), 0, 0, &parts)) return a;
    const bool secure = parts.nScheme == INTERNET_SCHEME_HTTPS;
    if (!secure && testFeed().empty()) return a;
    Net session{WinHttpOpen(L"DoodleMusic", WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY, nullptr, nullptr, 0)};
    if (!session.h) return a;
    DWORD all = WINHTTP_DECOMPRESSION_FLAG_ALL;
    WinHttpSetOption(session.h, WINHTTP_OPTION_DECOMPRESSION, &all, sizeof all);
    Net site{WinHttpConnect(session.h, host, parts.nPort, 0)};
    // (redirects are followed, never from https to http)
    Net ask{site.h ? WinHttpOpenRequest(site.h, L"GET", parts.lpszUrlPath, nullptr, nullptr, nullptr, secure ? WINHTTP_FLAG_SECURE : 0) : nullptr};
    if (!ask.h) return a;
    std::wstring headers = L"Cache-Control: no-cache";
    if (!tag.empty()) headers += L"\r\nIf-None-Match: " + wide(tag);
    if (!WinHttpSendRequest(ask.h, headers.c_str(), (DWORD)-1, nullptr, 0, 0, 0) || !WinHttpReceiveResponse(ask.h, nullptr)) return a;
    DWORD status = 0, size = sizeof status;
    WinHttpQueryHeaders(ask.h, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, nullptr, &status, &size, nullptr);
    if (status == 200) {
        std::vector<char> part(1 << 16);
        for (DWORD got = 0;;) {
            if (!WinHttpReadData(ask.h, part.data(), (DWORD)part.size(), &got)) return a;
            if (!got) break;
            a.body.append(part.data(), got);
            if (a.body.size() > limit) return a;
        }
        SYSTEMTIME st; FILETIME ft;
        size = sizeof st;
        if (!WinHttpQueryHeaders(ask.h, WINHTTP_QUERY_LAST_MODIFIED | WINHTTP_QUERY_FLAG_SYSTEMTIME, nullptr, &st, &size, nullptr)) GetSystemTime(&st);
        SystemTimeToFileTime(&st, &ft);
        a.modified = (int64_t)(((uint64_t)ft.dwHighDateTime << 32 | ft.dwLowDateTime) / 10000000) - 11644473600LL;
        wchar_t etag[256] = L""; char text[512] = "";
        size = sizeof etag;
        if (WinHttpQueryHeaders(ask.h, WINHTTP_QUERY_ETAG, nullptr, etag, &size, nullptr)) WideCharToMultiByte(CP_UTF8, 0, etag, -1, text, sizeof text, nullptr, nullptr);
        a.etag = text;
    }
    a.status = status;
    return a;
}
