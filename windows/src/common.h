// SPDX-License-Identifier: GPL-3.0-or-later
// What the other files share: a small COM pointer, callbacks from lambdas, text and registry helpers.
#pragma once
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <objbase.h>
#include <shellapi.h>
#include <shlobj.h>
#include <shlwapi.h>
#include <shobjidl.h>
#include <algorithm>
#include <atomic>
#include <cstdint>
#include <functional>
#include <string>
#include <type_traits>
#include <vector>

constexpr const wchar_t* APP_NAME = L"Doodle Music";
constexpr const wchar_t* APP_KEY = L"Software\\Doodle Music";

template <class T> class Com {
public:
    Com() = default;
    Com(T* p) : p_(p) { if (p_) p_->AddRef(); }
    Com(const Com& o) : Com(o.p_) {}
    Com(Com&& o) noexcept : p_(o.p_) { o.p_ = nullptr; }
    ~Com() { reset(); }
    Com& operator=(Com o) noexcept { std::swap(p_, o.p_); return *this; }
    void reset() { if (T* p = p_) { p_ = nullptr; p->Release(); } }
    T** out() { reset(); return &p_; }
    void** outv() { return reinterpret_cast<void**>(out()); }
    T* get() const { return p_; }
    T* operator->() const { return p_; }
    explicit operator bool() const { return p_ != nullptr; }
    template <class U> Com<U> as() const {
        Com<U> u;
        if (p_) p_->QueryInterface(__uuidof(U), u.outv());
        return u;
    }
private:
    T* p_ = nullptr;
};

// An event handler of WebView2 (one Invoke method) from a lambda.
template <class I, class F> struct HandlerOf;
template <class I, class A, class B> struct HandlerOf<I, HRESULT (STDMETHODCALLTYPE I::*)(A, B)> : I {
    std::function<HRESULT(A, B)> fn;
    std::atomic<ULONG> refs{0};
    explicit HandlerOf(std::function<HRESULT(A, B)> f) : fn(std::move(f)) {}
    virtual ~HandlerOf() = default;
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID id, void** out) override {
        if (id != __uuidof(IUnknown) && id != __uuidof(I)) { *out = nullptr; return E_NOINTERFACE; }
        *out = static_cast<I*>(this); AddRef(); return S_OK;
    }
    ULONG STDMETHODCALLTYPE AddRef() override { return ++refs; }
    ULONG STDMETHODCALLTYPE Release() override { ULONG n = --refs; if (!n) delete this; return n; }
    HRESULT STDMETHODCALLTYPE Invoke(A a, B b) override { return fn(a, b); }
};
template <class I, class F> Com<I> handler(F f) { return Com<I>(new HandlerOf<I, decltype(&I::Invoke)>(std::move(f))); }

// A string that COM allocated.
struct CoText {
    LPWSTR p = nullptr;
    ~CoText() { CoTaskMemFree(p); }
    LPWSTR* operator&() { return &p; }
    std::wstring str() const { return p ? p : L""; }
};

inline std::wstring wide(const std::string& s) {
    int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), nullptr, 0);
    std::wstring w(n, 0);
    MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), w.data(), n);
    return w;
}

// Text as a JSON string (which is also a JavaScript one).
inline std::wstring quoted(const std::wstring& s) {
    std::wstring o = L"\"";
    for (wchar_t c : s) {
        if (c == L'"' || c == L'\\') { o += L'\\'; o += c; }
        else if (c < 0x20 || c == 0x2028 || c == 0x2029) { wchar_t b[8]; swprintf(b, 8, L"\\u%04x", (unsigned)c); o += b; }
        else o += c;
    }
    return o + L"\"";
}

inline std::wstring systemError(DWORD code) {
    LPWSTR text = nullptr;
    FormatMessageW(FORMAT_MESSAGE_ALLOCATE_BUFFER | FORMAT_MESSAGE_FROM_SYSTEM | FORMAT_MESSAGE_IGNORE_INSERTS, nullptr, code, 0, (LPWSTR)&text, 0, nullptr);
    std::wstring s = text ? text : L"";
    LocalFree(text);
    while (!s.empty() && (s.back() <= L' ' || s.back() == L'.')) s.pop_back();
    return s.empty() ? L"0x" + std::to_wstring(code) : s;
}

inline std::wstring regText(const wchar_t* name, const wchar_t* key = APP_KEY) {
    DWORD size = 0;
    if (RegGetValueW(HKEY_CURRENT_USER, key, name, RRF_RT_REG_SZ, nullptr, nullptr, &size)) return L"";
    std::wstring s(size / sizeof(wchar_t) + 1, 0);
    size = (DWORD)(s.size() * sizeof(wchar_t));
    if (RegGetValueW(HKEY_CURRENT_USER, key, name, RRF_RT_REG_SZ, nullptr, s.data(), &size)) return L"";
    return s.c_str();
}
inline void regText(const wchar_t* name, const std::wstring& value, const wchar_t* key = APP_KEY) {
    RegSetKeyValueW(HKEY_CURRENT_USER, key, name, REG_SZ, value.c_str(), (DWORD)((value.size() + 1) * sizeof(wchar_t)));
}

inline std::wstring env(const wchar_t* name) {
    wchar_t b[MAX_PATH] = L"";
    DWORD n = GetEnvironmentVariableW(name, b, MAX_PATH);
    return n && n < MAX_PATH ? b : L"";
}

// The automatic tests (windows/tests) work in this folder and never see a dialog; empty otherwise.
inline const std::wstring& testFolder() { static const std::wstring dir = env(L"DOODLE_TEST_DIR"); return dir; }

// Where the tests publish their updates (http://127.0.0.1...), only together with the folder above.
inline const std::wstring& testFeed() { static const std::wstring url = testFolder().empty() ? L"" : env(L"DOODLE_TEST_FEED"); return url; }

inline std::wstring knownFolder(REFKNOWNFOLDERID id) {
    CoText path;
    SHGetKnownFolderPath(id, KF_FLAG_CREATE, nullptr, &path);
    return path.str();
}

// %LOCALAPPDATA%\Doodle Music: the library's working copy (WebView2) and the newest page.
inline const std::wstring& dataFolder() {
    static const std::wstring dir = [] {
        std::wstring d = testFolder().empty() ? knownFolder(FOLDERID_LocalAppData) + L"\\" + APP_NAME : testFolder() + L"\\data";
        SHCreateDirectoryExW(nullptr, d.c_str(), nullptr);
        return d;
    }();
    return dir;
}

struct FileHandle {
    HANDLE h = INVALID_HANDLE_VALUE;
    FileHandle() = default;
    explicit FileHandle(HANDLE x) : h(x) {}
    FileHandle(FileHandle&& o) noexcept : h(o.h) { o.h = INVALID_HANDLE_VALUE; }
    FileHandle& operator=(FileHandle&& o) noexcept { std::swap(h, o.h); return *this; }
    ~FileHandle() { close(); }
    void close() { if (h != INVALID_HANDLE_VALUE) CloseHandle(h); h = INVALID_HANDLE_VALUE; }
    explicit operator bool() const { return h != INVALID_HANDLE_VALUE; }
};
