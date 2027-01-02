// SPDX-License-Identifier: GPL-3.0-or-later
// Doodle.exe: Doodle Music as a Windows 11 app. One window with the web app inside, shown by WebView2,
// the browser engine that is part of Windows 11: nothing else to install, and the .exe carries only
// the site. What a web page cannot do is here: opening from the computer with no network (site.h), the
// folder of the projects (folder.h), its own updates (update.h) and place on the computer (install.h), the lights of the keyboard (lights.h), .doodle files opened with a double click, Save as, full screen.
// The page's side is window.__gp2mWin (web/app.html, winApp).
#include "common.h"
#include "folder.h"
#include "install.h"
#include "lights.h"
#include "site.h"
#include "update.h"
#include <WebView2.h>
#include <dwmapi.h>
#include <shellapi.h>
#include <condition_variable>
#include <deque>
#include <memory>

namespace {

constexpr const wchar_t* WINDOW_CLASS = L"DoodleMusicWindow";
constexpr UINT WM_TASK = WM_APP + 1;
constexpr UINT_PTR TIMER_CLOSE = 1;
constexpr ULONG_PTR COPY_FILE = 0x646f6f64;  // WM_COPYDATA: a file (or nothing) from a second launch

HWND window;
Site site;
ProjectFolder folder;
Lights lights;
Com<ICoreWebView2Controller> controller;
Com<ICoreWebView2> web;
bool pageReady, updateWaiting, closing, fullScreen, restart;
ULONGLONG startedAt;
WINDOWPLACEMENT beforeFull{sizeof(WINDOWPLACEMENT)};
std::vector<std::wstring> pendingFiles;

void onWindow(std::function<void()> task) {
    auto* p = new std::function<void()>(std::move(task));
    if (!PostMessageW(window, WM_TASK, 0, (LPARAM)p)) delete p;
}

// The thread of the files.
class Worker {
public:
    void start() { thread_ = std::thread([this] { run(); }); }
    void add(std::function<void()> task) {
        { std::lock_guard<std::mutex> hold(lock_); tasks_.push_back(std::move(task)); }
        wake_.notify_one();
    }
    void finish() {  // what was asked is done first
        { std::lock_guard<std::mutex> hold(lock_); over_ = true; }
        wake_.notify_one();
        if (thread_.joinable()) thread_.join();
    }
private:
    void run() {
        (void)CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
        SetThreadPriority(GetCurrentThread(), THREAD_PRIORITY_BELOW_NORMAL);
        for (;;) {
            std::function<void()> task;
            {
                std::unique_lock<std::mutex> hold(lock_);
                wake_.wait(hold, [this] { return over_ || !tasks_.empty(); });
                if (tasks_.empty()) break;
                task = std::move(tasks_.front()); tasks_.pop_front();
            }
            task();
        }
        CoUninitialize();
    }
    std::thread thread_;
    std::mutex lock_;
    std::condition_variable wake_;
    std::deque<std::function<void()>> tasks_;
    bool over_ = false;
} worker;

// Runs in the page before its own scripts. Every message is one line of text, its fields apart by
// U+001F (no name of a file has it): [id, do, path, to/at, size/last, was, data].
const wchar_t* SHIM = LR"js((() => {
  if (window !== top || !window.chrome || !chrome.webview) return;
  const host = chrome.webview, run = Math.random().toString(36).slice(2), waits = new Map();
  let n = 0;
  const send = (...f) => host.postMessage(f.join("\x1f"));
  const ask = m => new Promise((ok, no) => {
    const id = run + "-" + ++n;
    waits.set(id, [ok, no]);
    send(id, m.do, m.path ?? m.file ?? m.token ?? "", m.to ?? m.at ?? "", m.size ?? (m.last ? 1 : 0), (m.was || []).join(), m.data || "");
  });
  host.addEventListener("message", e => {
    const w = waits.get(e.data.id);
    if (!w) return;
    waits.delete(e.data.id);
    if ("no" in e.data) w[1](new Error(e.data.no)); else w[0](e.data.ok);
  });
  const saves = new Map();
  window.__gp2mWin = {
    memory: MEMORY_GB,
    file: { postMessage: ask }, folder: { postMessage: ask },
    look: (color, dark) => send("", "look", color, dark ? 1 : 0),
    lights: { ask: () => ask({ do: "lights?" }), show: frame => send("", "lights", frame) },
    saved: url => new Promise(ok => saves.set(url, ok)),
    saveDone: (url, name) => { const ok = saves.get(url); saves.delete(url); if (ok) ok(name); },
    flush: async (bye) => {
      try { if (window.__gp2mFolder) await window.__gp2mFolder.flush(); } catch (e) { console.warn("flush", e); }
      if (bye) send("", "bye");
    },
  };
})();)js";

void run(const std::wstring& script) { if (web) web->ExecuteScript(script.c_str(), nullptr); }

void reply(const std::wstring& id, const std::wstring& value, bool failed = false) {
    std::wstring json = L"{\"id\":" + quoted(id) + (failed ? L",\"no\":" + quoted(value) : L",\"ok\":" + value) + L"}";
    onWindow([json = std::move(json)] { if (web) web->PostWebMessageAsJson(json.c_str()); });
}
void answer(const std::wstring& id, std::function<std::wstring()> ask) {
    worker.add([id, ask = std::move(ask)] {
        try { reply(id, ask()); }
        catch (const Refused& r) { reply(id, r.why, true); }
        catch (const std::exception&) { reply(id, L"error", true); }
    });
}

// ---------- window ----------

COLORREF groundColor = RGB(0, 0, 0);
HBRUSH ground;

// The title bar in the colour of the page, as one thing with it.
void paintFrame(COLORREF color, bool dark) {
    groundColor = color;
    if (ground) DeleteObject(ground);
    ground = CreateSolidBrush(color);
    BOOL on = dark;
    DwmSetWindowAttribute(window, 20 /* DWMWA_USE_IMMERSIVE_DARK_MODE */, &on, sizeof on);
    DwmSetWindowAttribute(window, 35 /* DWMWA_CAPTION_COLOR */, &color, sizeof color);
    if (auto c = controller.as<ICoreWebView2Controller2>()) c->put_DefaultBackgroundColor({255, GetRValue(color), GetGValue(color), GetBValue(color)});
}
void lookFromPage(const std::wstring& css, bool dark) {
    if (css.size() != 7 || css[0] != L'#' || css.find_first_not_of(L"0123456789abcdefABCDEF", 1) != std::wstring::npos) return;
    const unsigned long v = wcstoul(css.c_str() + 1, nullptr, 16);
    const COLORREF color = RGB(v >> 16, v >> 8 & 255, v & 255);
    if (color == groundColor && regText(L"Dark") == (dark ? L"1" : L"0")) return;
    paintFrame(color, dark);
    InvalidateRect(window, nullptr, TRUE);
    regText(L"Ground", std::to_wstring(color));  // the next launch opens in it
    regText(L"Dark", dark ? L"1" : L"0");
}

void setFullScreen(bool on) {
    if (on == fullScreen) return;
    fullScreen = on;
    const LONG_PTR style = GetWindowLongPtrW(window, GWL_STYLE);
    if (on) {
        GetWindowPlacement(window, &beforeFull);
        MONITORINFO m{sizeof m};
        GetMonitorInfoW(MonitorFromWindow(window, MONITOR_DEFAULTTONEAREST), &m);
        SetWindowLongPtrW(window, GWL_STYLE, style & ~WS_OVERLAPPEDWINDOW);
        SetWindowPos(window, HWND_TOP, m.rcMonitor.left, m.rcMonitor.top, m.rcMonitor.right - m.rcMonitor.left, m.rcMonitor.bottom - m.rcMonitor.top, SWP_NOOWNERZORDER | SWP_FRAMECHANGED);
    } else {
        SetWindowLongPtrW(window, GWL_STYLE, style | WS_OVERLAPPEDWINDOW);
        SetWindowPlacement(window, &beforeFull);
        SetWindowPos(window, nullptr, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOOWNERZORDER | SWP_FRAMECHANGED);
    }
}

void keepPlace() {
    WINDOWPLACEMENT p = beforeFull;
    if (!fullScreen) GetWindowPlacement(window, &p);
    RegSetKeyValueW(HKEY_CURRENT_USER, APP_KEY, L"Window", REG_BINARY, &p, sizeof p);
}
void openWindow(int show) {
    WINDOWPLACEMENT p{};
    DWORD size = sizeof p;
    if (!RegGetValueW(HKEY_CURRENT_USER, APP_KEY, L"Window", RRF_RT_REG_BINARY, nullptr, &p, &size) && size == sizeof p && p.length == sizeof p) {
        if (p.showCmd != SW_SHOWMAXIMIZED) p.showCmd = SW_SHOWNORMAL;
        if (show == SW_SHOWMINNOACTIVE || show == SW_SHOWMINIMIZED || show == SW_SHOWMAXIMIZED) p.showCmd = show;
        SetWindowPlacement(window, &p);  // (Windows brings back a window left on a screen that is gone)
    } else ShowWindow(window, testFolder().empty() ? SW_SHOWMAXIMIZED : SW_SHOWNORMAL);
}

void fitPage() {
    if (!controller) return;
    RECT r;
    GetClientRect(window, &r);
    controller->put_Bounds(r);
}

// Minimized, the page is not drawn (the music goes on) and gives back the memory it can.
void setShown(bool shown) {
    if (!controller) return;
    BOOL was = TRUE;
    controller->get_IsVisible(&was);
    if (!!was == shown) return;
    if (!shown) run(L"window.__gp2mWin && window.__gp2mWin.flush()");
    controller->put_IsVisible(shown);
    BOOL playing = FALSE;
    if (auto w = web.as<ICoreWebView2_8>()) w->get_IsDocumentPlayingAudio(&playing);
    if (auto w = web.as<ICoreWebView2_19>())
        w->put_MemoryUsageTargetLevel(shown || playing ? COREWEBVIEW2_MEMORY_USAGE_TARGET_LEVEL_NORMAL : COREWEBVIEW2_MEMORY_USAGE_TARGET_LEVEL_LOW);
}

// ---------- files ----------

// A file opened with the app (double click, "Apri con"): the page reads it in pieces.
void sendFile(const std::wstring& path) {
    if (!pageReady) { pendingFiles.push_back(path); return; }
    worker.add([path] {
        try {
            auto [token, size] = folder.lend(path);
            const std::wstring js = L"window.__gp2mOpenPieces && window.__gp2mOpenPieces(" + quoted(PathFindFileNameW(path.c_str())) + L"," + std::to_wstring(token) + L"," + std::to_wstring(size) + L"," + quoted(path) + L")";
            onWindow([js] { run(js); });
        } catch (const Refused&) {}
    });
}

void tellUpdate() {
    if (!updateWaiting || !pageReady) return;
    updateWaiting = false;
    run(L"window.__gp2mUpdate && window.__gp2mUpdate()");
}
void lookForUpdate() {
    if (testFolder().empty() || !testFeed().empty())
        site.refresh([] { onWindow([] { updateWaiting = true; tellUpdate(); }); }, [] { updateExe(site.date()); });
}

// .doodle files open with this .exe (this user's registry only, and again if the .exe is moved).
constexpr const wchar_t* PROJECT_TYPE = L"DoodleMusic.doodle";
void registerProjects() {
    if (!testFolder().empty()) return;
    wchar_t exe[MAX_PATH];
    GetModuleFileNameW(nullptr, exe, MAX_PATH);
    const std::wstring type = std::wstring(L"Software\\Classes\\") + PROJECT_TYPE, command = L"\"" + std::wstring(exe) + L"\" \"%1\"";
    if (regText(nullptr, (type + L"\\shell\\open\\command").c_str()) == command) return;
    regText(nullptr, L"Progetto Doodle Music", type.c_str());
    regText(nullptr, L"\"" + std::wstring(exe) + L"\",0", (type + L"\\DefaultIcon").c_str());
    regText(nullptr, command, (type + L"\\shell\\open\\command").c_str());
    regText(nullptr, PROJECT_TYPE, L"Software\\Classes\\.doodle");
    regText(PROJECT_TYPE, L"", L"Software\\Classes\\.doodle\\OpenWithProgids");
    SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, nullptr, nullptr);
}
void unregisterProjects() {
    RegDeleteTreeW(HKEY_CURRENT_USER, (std::wstring(L"Software\\Classes\\") + PROJECT_TYPE).c_str());
    if (regText(nullptr, L"Software\\Classes\\.doodle") == PROJECT_TYPE) RegDeleteTreeW(HKEY_CURRENT_USER, L"Software\\Classes\\.doodle");
    SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, nullptr, nullptr);
}

std::wstring dialogPath(IFileDialog* dialog) {
    Com<IShellItem> item;
    CoText path;
    if (FAILED(dialog->Show(window)) || FAILED(dialog->GetResult(item.out()))) return L"";
    item->GetDisplayName(SIGDN_FILESYSPATH, &path);
    return path.str();
}
void pickFolder(const std::wstring& id) {
    Com<IFileOpenDialog> dialog;
    if (FAILED(CoCreateInstance(CLSID_FileOpenDialog, nullptr, CLSCTX_ALL, __uuidof(IFileOpenDialog), dialog.outv()))) return reply(id, L"null");
    dialog->SetOptions(FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM | FOS_PATHMUSTEXIST);
    const std::wstring path = dialogPath(dialog.get());
    if (path.empty()) return reply(id, L"null");
    answer(id, [path] { return folder.choose(path); });
}
// Where to save an exported file. Windows remembers the last folder.
std::wstring askWhere(const std::wstring& suggested) {
    const std::wstring name = PathFindFileNameW(suggested.c_str());
    if (!testFolder().empty()) return testFolder() + L"\\" + name;
    Com<IFileSaveDialog> dialog;
    if (FAILED(CoCreateInstance(CLSID_FileSaveDialog, nullptr, CLSCTX_ALL, __uuidof(IFileSaveDialog), dialog.outv()))) return suggested;
    const std::wstring ext = PathFindExtensionW(name.c_str());
    if (ext.size() > 1) {
        const std::wstring all = L"*" + ext;
        COMDLG_FILTERSPEC type{all.c_str(), all.c_str()};
        dialog->SetFileTypes(1, &type);
        dialog->SetDefaultExtension(ext.c_str() + 1);
    }
    dialog->SetFileName(name.c_str());
    dialog->SetOptions(FOS_OVERWRITEPROMPT | FOS_FORCEFILESYSTEM | FOS_PATHMUSTEXIST | FOS_NOREADONLYRETURN);
    return dialogPath(dialog.get());
}

// ---------- page ----------

bool ours(const std::wstring& url) { return !url.compare(0, wcslen(SITE_URL), SITE_URL); }
void openOutside(const std::wstring& url) {
    if (!url.compare(0, 8, L"https://") || !url.compare(0, 7, L"http://")) ShellExecuteW(nullptr, L"open", url.c_str(), nullptr, nullptr, SW_SHOWNORMAL);
}

const wchar_t* mime(const std::string& path) {
    static const std::pair<const char*, const wchar_t*> types[] = {
        {".html", L"text/html; charset=utf-8"}, {".js", L"text/javascript; charset=utf-8"}, {".mp3", L"audio/mpeg"}, {".wasm", L"application/wasm"},
        {".png", L"image/png"}, {".webmanifest", L"application/manifest+json"}, {".txt", L"text/plain; charset=utf-8"}};
    for (auto& [end, type] : types) if (path.size() > strlen(end) && !path.compare(path.size() - strlen(end), std::string::npos, end)) return type;
    return L"application/octet-stream";
}

// Every request to the site is answered from the .exe; what is not in it goes to the network.
HRESULT serve(ICoreWebView2Environment* environment, ICoreWebView2WebResourceRequestedEventArgs* args) {
    Com<ICoreWebView2WebResourceRequest> request;
    CoText uri;
    if (FAILED(args->get_Request(request.out())) || FAILED(request->get_Uri(&uri))) return S_OK;
    std::wstring url = uri.str();
    if (!ours(url)) return S_OK;
    url = url.substr(wcslen(SITE_URL));
    url.resize(std::min(url.find_first_of(L"?#"), url.size()));
    std::string path;
    for (wchar_t c : url) { if (c > 126) return S_OK; path += (char)c; }
    if (path == "version.json") return S_OK;  // the published one: it is asked when there is an update
    Com<ICoreWebView2WebResourceResponse> response;
    if (path == "sw.js") {  // the service worker is for browsers: here the .exe does its job
        environment->CreateWebResourceResponse(nullptr, 404, L"Not Found", L"", response.out());
        return args->put_Response(response.get());
    }
    std::string page;
    std::string_view data;
    if (path.empty() || path == "index.html") { path = "index.html"; page = site.newestPage(); data = page; }
    else if (auto* file = site.file(path)) data = *file;
    else return S_OK;
    Com<IStream> stream;
    if (IStream* s = SHCreateMemStream((const BYTE*)data.data(), (UINT)data.size())) { stream = Com<IStream>(s); s->Release(); }
    if (!stream) return E_OUTOFMEMORY;
    environment->CreateWebResourceResponse(stream.get(), 200, L"OK", (std::wstring(L"Content-Type: ") + mime(path) + L"\r\nCache-Control: no-cache").c_str(), response.out());
    return args->put_Response(response.get());
}

void message(const std::wstring& text) {
    std::vector<std::wstring> f;
    for (size_t at = 0; f.size() < 7;) {
        size_t end = f.size() == 6 ? std::wstring::npos : text.find(L'\x1f', at);
        f.push_back(text.substr(at, end == std::wstring::npos ? end : end - at));
        if (end == std::wstring::npos) break;
        at = end + 1;
    }
    f.resize(7);
    const std::wstring id = f[0];
    if (f[1] == L"look") return lookFromPage(f[2], f[3] == L"1");
    if (f[1] == L"lights") { if (!closing) lights.show(f[2]); return; }
    if (f[1] == L"lights?") return lights.ask([id](bool there) { reply(id, there ? L"true" : L"false"); });
    if (f[1] == L"bye") { if (closing) DestroyWindow(window); return; }
    if (f[1] == L"pick") return onWindow([id] { pickFolder(id); });  // a dialog, never inside an event of the page
    f.erase(f.begin());
    answer(id, [f = std::move(f)] { return folder.answer(f); });
}

HRESULT download(ICoreWebView2DownloadStartingEventArgs* args) {
    Com<ICoreWebView2DownloadStartingEventArgs> hold(args);
    Com<ICoreWebView2Deferral> later;
    if (FAILED(args->GetDeferral(later.out()))) return S_OK;
    args->put_Handled(TRUE);  // no download bar of the browser
    onWindow([hold, later] {
        CoText suggested, uri;
        Com<ICoreWebView2DownloadOperation> op;
        hold->get_ResultFilePath(&suggested);
        hold->get_DownloadOperation(op.out());
        if (op) op->get_Uri(&uri);
        const std::wstring url = uri.str(), path = askWhere(suggested.str());
        auto done = [url](const std::wstring& name) { run(L"window.__gp2mWin && window.__gp2mWin.saveDone(" + quoted(url) + L"," + (name.empty() ? L"null" : quoted(name)) + L")"); };
        if (path.empty() || !op) { hold->put_Cancel(TRUE); later->Complete(); done(L""); return; }
        hold->put_ResultFilePath(path.c_str());
        EventRegistrationToken t;
        op->add_StateChanged(handler<ICoreWebView2StateChangedEventHandler>([done, path](ICoreWebView2DownloadOperation* o, IUnknown*) {
            COREWEBVIEW2_DOWNLOAD_STATE state;
            if (SUCCEEDED(o->get_State(&state)) && state != COREWEBVIEW2_DOWNLOAD_STATE_IN_PROGRESS)
                done(state == COREWEBVIEW2_DOWNLOAD_STATE_COMPLETED ? PathFindFileNameW(path.c_str()) : L"?");
            return S_OK;
        }).get(), &t);
        later->Complete();
    });
    return S_OK;
}

HRESULT permission(ICoreWebView2PermissionRequestedEventArgs* args) {
    CoText uri;
    COREWEBVIEW2_PERMISSION_KIND kind;
    args->get_Uri(&uri);
    args->get_PermissionKind(&kind);
    if (uri.str().compare(0, 26, L"https://cre-pan.github.io/")) return S_OK;
    switch (kind) {
    case COREWEBVIEW2_PERMISSION_KIND_MICROPHONE: case COREWEBVIEW2_PERMISSION_KIND_MIDI_SYSTEM_EXCLUSIVE_MESSAGES:
    case COREWEBVIEW2_PERMISSION_KIND_CLIPBOARD_READ: case COREWEBVIEW2_PERMISSION_KIND_AUTOPLAY:
    case COREWEBVIEW2_PERMISSION_KIND_MULTIPLE_AUTOMATIC_DOWNLOADS:
    case COREWEBVIEW2_PERMISSION_KIND_LOOPBACK_NETWORK:  // Blender dal vivo: the add-on on this computer
        return args->put_State(COREWEBVIEW2_PERMISSION_STATE_ALLOW);
    default: return S_OK;
    }
}

void noEngine(HRESULT hr) {
    const std::wstring text = L"Non riesco ad avviare WebView2, il motore che mostra Doodle Music (" + systemError((DWORD)hr) + L").\n\nDi solito è già in Windows 11. Vuoi scaricarlo da Microsoft?";
    if (MessageBoxW(window, text.c_str(), APP_NAME, MB_ICONERROR | MB_YESNO) == IDYES) openOutside(L"https://go.microsoft.com/fwlink/p/?LinkId=2124703");
    DestroyWindow(window);
}

HRESULT setUp(ICoreWebView2Environment* environment, ICoreWebView2Controller* made) {
    controller = Com<ICoreWebView2Controller>(made);
    HRESULT hr = made->get_CoreWebView2(web.out());
    if (FAILED(hr)) return hr;
    Com<ICoreWebView2Settings> s;
    web->get_Settings(s.out());
    const bool dev = !env(L"DOODLE_DEVTOOLS").empty();
    s->put_AreDevToolsEnabled(dev);
    s->put_AreHostObjectsAllowed(FALSE);
    s->put_IsStatusBarEnabled(FALSE);
    s->put_IsZoomControlEnabled(FALSE);
    if (auto x = s.as<ICoreWebView2Settings3>()) x->put_AreBrowserAcceleratorKeysEnabled(dev);  // F5, Ctrl+P, Ctrl+F are the page's
    if (auto x = s.as<ICoreWebView2Settings4>()) { x->put_IsPasswordAutosaveEnabled(FALSE); x->put_IsGeneralAutofillEnabled(FALSE); }
    if (auto x = s.as<ICoreWebView2Settings5>()) x->put_IsPinchZoomEnabled(FALSE);
    if (auto x = s.as<ICoreWebView2Settings6>()) x->put_IsSwipeNavigationEnabled(FALSE);
    paintFrame(groundColor, regText(L"Dark") != L"0");

    EventRegistrationToken t;
    const std::wstring all = std::wstring(SITE_URL) + L"*";
    if (auto w = web.as<ICoreWebView2_22>()) w->AddWebResourceRequestedFilterWithRequestSourceKinds(all.c_str(), COREWEBVIEW2_WEB_RESOURCE_CONTEXT_ALL, COREWEBVIEW2_WEB_RESOURCE_REQUEST_SOURCE_KINDS_ALL);
    else web->AddWebResourceRequestedFilter(all.c_str(), COREWEBVIEW2_WEB_RESOURCE_CONTEXT_ALL);
    Com<ICoreWebView2Environment> e(environment);
    web->add_WebResourceRequested(handler<ICoreWebView2WebResourceRequestedEventHandler>([e](ICoreWebView2*, ICoreWebView2WebResourceRequestedEventArgs* a) { return serve(e.get(), a); }).get(), &t);
    web->add_WebMessageReceived(handler<ICoreWebView2WebMessageReceivedEventHandler>([](ICoreWebView2*, ICoreWebView2WebMessageReceivedEventArgs* a) {
        CoText from, text;
        if (SUCCEEDED(a->get_Source(&from)) && ours(from.str()) && SUCCEEDED(a->TryGetWebMessageAsString(&text))) message(text.str());
        return S_OK;
    }).get(), &t);
    web->add_PermissionRequested(handler<ICoreWebView2PermissionRequestedEventHandler>([](ICoreWebView2*, ICoreWebView2PermissionRequestedEventArgs* a) { return permission(a); }).get(), &t);
    // the window shows the app and nothing else: links open in the browser
    web->add_NavigationStarting(handler<ICoreWebView2NavigationStartingEventHandler>([](ICoreWebView2*, ICoreWebView2NavigationStartingEventArgs* a) {
        CoText uri;
        a->get_Uri(&uri);
        if (ours(uri.str())) { pageReady = false; lights.show(L""); return S_OK; }
        a->put_Cancel(TRUE);
        BOOL byUser = FALSE;
        a->get_IsUserInitiated(&byUser);
        if (byUser) openOutside(uri.str());
        return S_OK;
    }).get(), &t);
    web->add_NewWindowRequested(handler<ICoreWebView2NewWindowRequestedEventHandler>([](ICoreWebView2*, ICoreWebView2NewWindowRequestedEventArgs* a) {
        CoText uri;
        a->get_Uri(&uri);
        a->put_Handled(TRUE);
        openOutside(uri.str());
        return S_OK;
    }).get(), &t);
    web->add_NavigationCompleted(handler<ICoreWebView2NavigationCompletedEventHandler>([](ICoreWebView2*, ICoreWebView2NavigationCompletedEventArgs* a) {
        BOOL ok = FALSE;
        a->get_IsSuccess(&ok);
        if (!ok) return S_OK;
        pageReady = true;
        std::vector<std::wstring> files;
        files.swap(pendingFiles);
        for (auto& f : files) sendFile(f);
        tellUpdate();
        lookForUpdate();
        return S_OK;
    }).get(), &t);
    web->add_ContainsFullScreenElementChanged(handler<ICoreWebView2ContainsFullScreenElementChangedEventHandler>([](ICoreWebView2* w, IUnknown*) {
        BOOL on = FALSE;
        w->get_ContainsFullScreenElement(&on);
        setFullScreen(on);
        return S_OK;
    }).get(), &t);
    web->add_ProcessFailed(handler<ICoreWebView2ProcessFailedEventHandler>([](ICoreWebView2* w, ICoreWebView2ProcessFailedEventArgs* a) {
        COREWEBVIEW2_PROCESS_FAILED_KIND kind;
        a->get_ProcessFailedKind(&kind);
        if (kind == COREWEBVIEW2_PROCESS_FAILED_KIND_RENDER_PROCESS_EXITED) w->Reload();
        else if (kind == COREWEBVIEW2_PROCESS_FAILED_KIND_BROWSER_PROCESS_EXITED) {
            restart = GetTickCount64() - startedAt > 30000;  // not again and again
            DestroyWindow(window);
        }
        return S_OK;
    }).get(), &t);
    if (auto w = web.as<ICoreWebView2_4>())
        w->add_DownloadStarting(handler<ICoreWebView2DownloadStartingEventHandler>([](ICoreWebView2*, ICoreWebView2DownloadStartingEventArgs* a) { return download(a); }).get(), &t);
    if (auto w = web.as<ICoreWebView2_11>())  // the browser's menu only where one writes (copy, paste, spelling)
        w->add_ContextMenuRequested(handler<ICoreWebView2ContextMenuRequestedEventHandler>([dev](ICoreWebView2*, ICoreWebView2ContextMenuRequestedEventArgs* a) {
            Com<ICoreWebView2ContextMenuTarget> target;
            BOOL text = FALSE;
            if (SUCCEEDED(a->get_ContextMenuTarget(target.out()))) target->get_IsEditable(&text);
            if (!text && !dev) a->put_Handled(TRUE);
            return S_OK;
        }).get(), &t);
    controller->add_AcceleratorKeyPressed(handler<ICoreWebView2AcceleratorKeyPressedEventHandler>([](ICoreWebView2Controller*, ICoreWebView2AcceleratorKeyPressedEventArgs* a) {
        COREWEBVIEW2_KEY_EVENT_KIND kind; UINT key;
        COREWEBVIEW2_PHYSICAL_KEY_STATUS status;
        a->get_KeyEventKind(&kind); a->get_VirtualKey(&key); a->get_PhysicalKeyStatus(&status);
        if (key == VK_F11 && kind == COREWEBVIEW2_KEY_EVENT_KIND_KEY_DOWN) {
            a->put_Handled(TRUE);
            if (!status.WasKeyDown) onWindow([] { setFullScreen(!fullScreen); });
        }
        return S_OK;
    }).get(), &t);

    ULONGLONG kb = 0;
    GetPhysicallyInstalledSystemMemory(&kb);
    std::wstring shim = SHIM;
    shim.replace(shim.find(L"MEMORY_GB"), 9, std::to_wstring(kb >> 20));
    fitPage();
    return web->AddScriptToExecuteOnDocumentCreated(shim.c_str(), handler<ICoreWebView2AddScriptToExecuteOnDocumentCreatedCompletedHandler>([](HRESULT, LPCWSTR) {
        web->Navigate(SITE_URL);
        controller->MoveFocus(COREWEBVIEW2_MOVE_FOCUS_REASON_PROGRAMMATIC);
        return S_OK;
    }).get());
}

// How the engine starts. (WebView2EnvironmentOptions.h does the same, with a library only MSVC has.)
struct Options : ICoreWebView2EnvironmentOptions, ICoreWebView2EnvironmentOptions5 {
    std::atomic<ULONG> refs{0};
    virtual ~Options() = default;
    static HRESULT give(const wchar_t* s, LPWSTR* out) { return SHStrDupW(s, out); }
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID id, void** out) override {
        if (id == __uuidof(IUnknown) || id == __uuidof(ICoreWebView2EnvironmentOptions)) *out = static_cast<ICoreWebView2EnvironmentOptions*>(this);
        else if (id == __uuidof(ICoreWebView2EnvironmentOptions5)) *out = static_cast<ICoreWebView2EnvironmentOptions5*>(this);
        else { *out = nullptr; return E_NOINTERFACE; }
        AddRef(); return S_OK;
    }
    ULONG STDMETHODCALLTYPE AddRef() override { return ++refs; }
    ULONG STDMETHODCALLTYPE Release() override { ULONG n = --refs; if (!n) delete this; return n; }
    HRESULT STDMETHODCALLTYPE get_AdditionalBrowserArguments(LPWSTR* v) override {
        std::wstring args = L"--autoplay-policy=no-user-gesture-required";
        if (!testFolder().empty()) args += L" --remote-debugging-port=" + env(L"DOODLE_TEST_PORT");
        return give(args.c_str(), v);
    }
    HRESULT STDMETHODCALLTYPE put_AdditionalBrowserArguments(LPCWSTR) override { return E_NOTIMPL; }
    HRESULT STDMETHODCALLTYPE get_Language(LPWSTR* v) override { *v = nullptr; return S_OK; }
    HRESULT STDMETHODCALLTYPE put_Language(LPCWSTR) override { return E_NOTIMPL; }
    HRESULT STDMETHODCALLTYPE get_TargetCompatibleBrowserVersion(LPWSTR* v) override { return give(L"120.0.2210.55", v); }  // newer interfaces are asked for one by one
    HRESULT STDMETHODCALLTYPE put_TargetCompatibleBrowserVersion(LPCWSTR) override { return E_NOTIMPL; }
    HRESULT STDMETHODCALLTYPE get_AllowSingleSignOnUsingOSPrimaryAccount(BOOL* v) override { *v = FALSE; return S_OK; }
    HRESULT STDMETHODCALLTYPE put_AllowSingleSignOnUsingOSPrimaryAccount(BOOL) override { return E_NOTIMPL; }
    HRESULT STDMETHODCALLTYPE get_EnableTrackingPrevention(BOOL* v) override { *v = FALSE; return S_OK; }  // our own page only: nothing to look for
    HRESULT STDMETHODCALLTYPE put_EnableTrackingPrevention(BOOL) override { return E_NOTIMPL; }
};

void startEngine() {
    HRESULT hr = CreateCoreWebView2EnvironmentWithOptions(nullptr, dataFolder().c_str(), Com<ICoreWebView2EnvironmentOptions>(new Options).get(),
        handler<ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler>([](HRESULT hr, ICoreWebView2Environment* made) {
            if (FAILED(hr) || !made) { noEngine(hr); return S_OK; }
            Com<ICoreWebView2Environment> environment(made);
            hr = made->CreateCoreWebView2Controller(window, handler<ICoreWebView2CreateCoreWebView2ControllerCompletedHandler>([environment](HRESULT hr, ICoreWebView2Controller* c) {
                if (hr == E_ABORT) return S_OK;  // closed meanwhile
                if (SUCCEEDED(hr) && c) hr = setUp(environment.get(), c);
                if (FAILED(hr) || !c) noEngine(hr);
                return S_OK;
            }).get());
            if (FAILED(hr)) noEngine(hr);
            return S_OK;
        }).get());
    if (FAILED(hr)) noEngine(hr);
}

// ---------- messages of the window ----------

LRESULT CALLBACK procedure(HWND h, UINT m, WPARAM w, LPARAM l) {
    switch (m) {
    case WM_TASK: {
        std::unique_ptr<std::function<void()>> task((std::function<void()>*)l);
        (*task)();
        return 0;
    }
    case WM_SIZE:
        if (w != SIZE_MINIMIZED) fitPage();
        setShown(w != SIZE_MINIMIZED);
        return 0;
    case WM_MOVE:
        if (controller) controller->NotifyParentWindowPositionChanged();
        return 0;
    case WM_DPICHANGED: {
        const RECT* r = (const RECT*)l;
        SetWindowPos(h, nullptr, r->left, r->top, r->right - r->left, r->bottom - r->top, SWP_NOZORDER | SWP_NOACTIVATE);
        return 0;
    }
    case WM_GETMINMAXINFO: {
        const UINT dpi = GetDpiForWindow(h);
        ((MINMAXINFO*)l)->ptMinTrackSize = {MulDiv(500, dpi, 96), MulDiv(400, dpi, 96)};
        return 0;
    }
    case WM_SETFOCUS:
        if (controller) controller->MoveFocus(COREWEBVIEW2_MOVE_FOCUS_REASON_PROGRAMMATIC);
        return 0;
    case WM_POWERBROADCAST:
        if (w == PBT_APMRESUMEAUTOMATIC) lights.again();
        return TRUE;
    case WM_ACTIVATE:
        lights.front(LOWORD(w) != WA_INACTIVE);
        if (LOWORD(w) != WA_INACTIVE && pageReady) lookForUpdate();
        break;
    case WM_ERASEBKGND: {
        RECT r;
        GetClientRect(h, &r);
        FillRect((HDC)w, &r, ground);
        return 1;
    }
    case WM_COPYDATA: {  // launched again: this window comes back, with the file if there is one
        const auto* c = (const COPYDATASTRUCT*)l;
        if (c->dwData != COPY_FILE) return FALSE;
        if (closing) { closing = false; KillTimer(h, TIMER_CLOSE); ShowWindow(h, SW_SHOW); }
        if (IsIconic(h)) ShowWindow(h, SW_RESTORE);
        SetForegroundWindow(h);
        const std::wstring path((const wchar_t*)c->lpData, c->cbData / sizeof(wchar_t));
        if (!path.empty()) sendFile(path);
        return TRUE;
    }
    case WM_CLOSE:
        if (closing) return 0;
        keepPlace();
        if (!pageReady) { DestroyWindow(h); return 0; }
        // the window goes at once; the page writes the open composition in its file, then it is over
        closing = true;
        lights.show(L"");
        run(L"window.__gp2mWin ? window.__gp2mWin.flush(true) : 0");
        ShowWindow(h, SW_HIDE);
        SetTimer(h, TIMER_CLOSE, 15000, nullptr);
        return 0;
    case WM_TIMER:
        if (w == TIMER_CLOSE && closing) DestroyWindow(h);
        return 0;
    case WM_QUERYENDSESSION:  // Windows is closing: what can be written is
        run(L"window.__gp2mWin && window.__gp2mWin.flush()");
        return TRUE;
    case WM_ENDSESSION:
        if (w) { keepPlace(); lights.finish(); }
        return 0;
    case WM_DESTROY:
        if (controller) controller->Close();
        web.reset(); controller.reset();
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(h, m, w, l);
}

// A second launch hands its files to the window that is open. False if there is none.
bool handOver(const std::vector<std::wstring>& files) {
    HWND open = nullptr;
    for (int i = 0; i < 50 && !(open = FindWindowW(WINDOW_CLASS, nullptr)); i++) Sleep(100);  // it is still starting
    if (!open) return false;
    DWORD process = 0;
    GetWindowThreadProcessId(open, &process);
    AllowSetForegroundWindow(process);
    for (size_t i = 0; i < std::max<size_t>(files.size(), 1); i++) {
        const std::wstring f = i < files.size() ? files[i] : L"";
        COPYDATASTRUCT c{COPY_FILE, (DWORD)(f.size() * sizeof(wchar_t)), (void*)f.data()};
        DWORD_PTR ok = 0;
        if (!SendMessageTimeoutW(open, WM_COPYDATA, 0, (LPARAM)&c, SMTO_ABORTIFHUNG, 10000, &ok) || !ok) return false;
    }
    return true;
}

int uninstall() {
    const bool quiet = !testFolder().empty();
    if (HWND open = FindWindowW(WINDOW_CLASS, nullptr)) {  // it closes as with its X, saving
        PostMessageW(open, WM_CLOSE, 0, 0);
        for (int i = 0; i < 200 && FindWindowW(WINDOW_CLASS, nullptr); i++) Sleep(100);
    }
    unregisterProjects();
    leaveHome();
    if (!quiet) MessageBoxW(nullptr, L"Doodle Music non è più su questo computer.\n\nI tuoi progetti restano in Documenti, nella cartella Doodle Music.", APP_NAME, MB_ICONINFORMATION);
    return 0;
}

}  // namespace

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE, PWSTR, int show) {
    startedAt = GetTickCount64();
    HeapSetInformation(nullptr, HeapEnableTerminationOnCorruption, nullptr, 0);
    SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
    if (FAILED(OleInitialize(nullptr))) return 1;

    int count = 0;
    LPWSTR* words = CommandLineToArgvW(GetCommandLineW(), &count);
    std::vector<std::wstring> files;
    for (int i = 1; i < count; i++) {
        if (!wcscmp(words[i], L"--unregister")) { unregisterProjects(); return 0; }
        if (!wcscmp(words[i], L"--uninstall")) return uninstall();
        wchar_t path[32768];
        const DWORD n = GetFullPathNameW(words[i], 32768, path, nullptr);
        if (n && n < 32768 && PathFileExistsW(path)) files.push_back(path);
    }
    LocalFree(words);

    // one at a time: two would write the same library
    HANDLE only = nullptr;
    for (int tries = 0;; tries++) {
        only = CreateMutexW(nullptr, FALSE, L"Local\\DoodleMusic");
        if (GetLastError() != ERROR_ALREADY_EXISTS) break;
        CloseHandle(only);
        if (handOver(files)) return 0;
        if (tries == 2) return 1;  // the other one was closing: now there is room
    }

    if (!site.open()) { MessageBoxW(nullptr, L"Doodle.exe non è completo: scaricalo di nuovo.", APP_NAME, MB_ICONERROR); return 1; }
    SetCurrentProcessExplicitAppUserModelID(APP_ID);
    if (mayInstall() && !atHome() && goHome(site.date(), files, only)) return 0;
    dropOldExe();
    if (mayInstall() && atHome()) settleHome(site.date());
    registerProjects();
    worker.start();
    lights.start();

    const std::wstring color = regText(L"Ground");
    groundColor = color.empty() ? RGB(0, 0, 0) : (COLORREF)(_wtoi(color.c_str()) & 0xffffff);
    WNDCLASSEXW c{sizeof c};
    c.lpfnWndProc = procedure;
    c.hInstance = instance;
    c.hIcon = LoadIconW(instance, L"APP");
    c.hCursor = LoadCursorW(nullptr, IDC_ARROW);
    c.lpszClassName = WINDOW_CLASS;
    RegisterClassExW(&c);
    window = CreateWindowExW(0, WINDOW_CLASS, APP_NAME, WS_OVERLAPPEDWINDOW | WS_CLIPCHILDREN, CW_USEDEFAULT, CW_USEDEFAULT, 1360, 860, nullptr, nullptr, instance, nullptr);
    if (!window) return 1;
    pendingFiles = files;
    paintFrame(groundColor, regText(L"Dark") != L"0");
    openWindow(show);
    startEngine();

    MSG m;
    while (GetMessageW(&m, nullptr, 0, 0) > 0) { TranslateMessage(&m); DispatchMessageW(&m); }
    lights.finish();
    worker.finish();
    CloseHandle(only);
    if (restart) {
        wchar_t exe[MAX_PATH];
        GetModuleFileNameW(nullptr, exe, MAX_PATH);
        ShellExecuteW(nullptr, L"open", exe, nullptr, nullptr, SW_SHOWNORMAL);
    }
    OleUninitialize();
    return 0;
}
