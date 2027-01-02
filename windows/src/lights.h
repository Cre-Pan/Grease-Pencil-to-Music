// SPDX-License-Identifier: GPL-3.0-or-later
// The lights of the keyboard, key by key: which keys do something now, in the colours the page chose.
// For the Lenovo Legion keyboards of 2022 to 2024 with a light under every key (ITE controller, USB
// 048D:C9xx). Lenovo does not document them: the messages below come from Lenovo Legion Toolkit
// (Bartosz Cichecki, GPL-3.0) and OpenRGB (GPL-2.0-or-later).
//
// A keyboard shows what a program sends only while its profile holds the "follow the program" effect.
// So the profile in use is read and put aside in the registry first, and written back when the window
// is no longer in front, when the app closes or, had it been killed, at the next launch.
// The Doodle Music add-on for Blender lights the same keyboard (legion_keyboard.py, the same messages and
// the same place in the registry). One at a time: who drives the lights holds the mutex, who is in front
// and finds it taken sets the event, and the other, no longer in front, lets go.
// Everything here is done by one thread: a keyboard that does not answer never holds the window.
#pragma once
#include "common.h"
#include <hidsdi.h>
#include <setupapi.h>
#include <algorithm>
#include <array>
#include <chrono>
#include <condition_variable>
#include <map>
#include <memory>
#include <mutex>
#include <thread>
#include <utility>
#include <vector>

using LightPacket = std::array<BYTE, 960>;

// What the packets go through.
struct Keyboard {
    virtual ~Keyboard() = default;
    virtual bool set(LightPacket& p) = 0;
    virtual bool get(LightPacket& p) = 0;
};

struct HidKeyboard : Keyboard {
    FileHandle file;
    explicit HidKeyboard(FileHandle f) : file(std::move(f)) {}
    bool set(LightPacket& p) override { return HidD_SetFeature(file.h, p.data(), (ULONG)p.size()); }
    bool get(LightPacket& p) override { return HidD_GetFeature(file.h, p.data(), (ULONG)p.size()); }

    static std::unique_ptr<Keyboard> find() {
        GUID hid;
        HidD_GetHidGuid(&hid);
        std::unique_ptr<Keyboard> found;
        HDEVINFO all = SetupDiGetClassDevsW(&hid, nullptr, nullptr, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE);
        if (all == INVALID_HANDLE_VALUE) return found;
        SP_DEVICE_INTERFACE_DATA one{};
        one.cbSize = sizeof one;
        for (DWORD i = 0; !found && SetupDiEnumDeviceInterfaces(all, nullptr, &hid, i, &one); i++) {
            DWORD size = 0;
            SetupDiGetDeviceInterfaceDetailW(all, &one, nullptr, 0, &size, nullptr);
            if (size < sizeof(SP_DEVICE_INTERFACE_DETAIL_DATA_W)) continue;
            std::vector<BYTE> room(size);
            auto* detail = (SP_DEVICE_INTERFACE_DETAIL_DATA_W*)room.data();
            detail->cbSize = sizeof *detail;
            if (!SetupDiGetDeviceInterfaceDetailW(all, &one, detail, size, nullptr, nullptr)) continue;
            if (!StrStrIW(detail->DevicePath, L"vid_048d&pid_c9")) continue;  // nobody else's device is opened
            FileHandle file(CreateFileW(detail->DevicePath, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, OPEN_EXISTING, 0, nullptr));
            PHIDP_PREPARSED_DATA about = nullptr;
            if (!file || !HidD_GetPreparsedData(file.h, &about)) continue;
            HIDP_CAPS caps{};
            const bool fits = HidP_GetCaps(about, &caps) == HIDP_STATUS_SUCCESS && caps.FeatureReportByteLength == std::tuple_size_v<LightPacket>;
            HidD_FreePreparsedData(about);
            if (fits) found = std::make_unique<HidKeyboard>(std::move(file));
        }
        SetupDiDestroyDeviceInfoList(all);
        return found;
    }
};

// For the automatic tests: a keyboard in two files of their folder, the profile it keeps and what it was told.
struct PaperKeyboard : Keyboard {
    LightPacket answer{};
    static std::wstring path(const wchar_t* name) { return testFolder() + L"\\" + name; }
    static bool store(const wchar_t* name, const void* data, size_t size, bool after) {
        FileHandle f(CreateFileW(path(name).c_str(), after ? FILE_APPEND_DATA : GENERIC_WRITE, FILE_SHARE_READ, nullptr, after ? OPEN_ALWAYS : CREATE_ALWAYS, 0, nullptr));
        DWORD n = 0;
        return f && WriteFile(f.h, data, (DWORD)size, &n, nullptr) && n == size;
    }
    bool set(LightPacket& p) override {
        std::string line;
        char b[24];
        snprintf(b, sizeof b, "%02x", p[1]); line = b;
        if (p[1] == 0xA1) for (size_t i = 4; i + 5 <= p.size() && (p[i] || p[i + 1]); i += 5) { snprintf(b, sizeof b, " %02x:%02x%02x%02x", p[i] | p[i + 1] << 8, p[i + 2], p[i + 3], p[i + 4]); line += b; }
        else { snprintf(b, sizeof b, " %d %d", p[4], p[5]); line += b; }
        line += "\n";
        answer = p;
        if (p[1] == 0xCB) return store(L"profile.bin", p.data(), p.size(), false) && store(L"lights.txt", line.data(), line.size(), true);
        if (p[1] == 0xCA) answer[4] = 3;
        if (p[1] == 0xCC) {
            FileHandle f(CreateFileW(path(L"profile.bin").c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr));
            DWORD n = 0;
            if (!f || !ReadFile(f.h, answer.data(), (DWORD)answer.size(), &n, nullptr)) return false;
        }
        if (p[1] == 0xC4) { answer[5] = 9; answer[6] = 20; }
        if (p[1] == 0xC5) for (int x = 0; x < 20; x++) { answer[6 + x * 3] = (BYTE)x; answer[7 + x * 3] = p[4] == 7 ? (BYTE)(1 + p[5] * 20 + x) : (BYTE)0; answer[8 + x * 3] = 0; }
        return p[1] == 0xCA || p[1] == 0xCC ? true : store(L"lights.txt", line.data(), line.size(), true);
    }
    bool get(LightPacket& p) override { p = answer; return true; }
};

class Lights {
    using Clock = std::chrono::steady_clock;
public:
    void start() { thread_ = std::thread([this] { run(); }); }

    // Is there a keyboard whose lights can be told? Answered from the thread.
    void ask(std::function<void(bool)> answer) { change([&] { asks_.push_back(std::move(answer)); }); }

    // "*:101010 KeyA:ff8800 ...": the colour of each key, by the name the page gives it (KeyboardEvent.code),
    // and of the others. Empty: the keyboard goes back to its own lights.
    void show(const std::wstring& frame) { change([&] { frame_ = frame; }); }

    // The window in front, or not: then the keys do something else.
    void front(bool on) { change([&] { if (front_ != on) { front_ = on; since_ = Clock::now(); } }); }

    // The computer was asleep: the controller has forgotten.
    void again() { change([&] { again_ = true; }); }

    void finish() {
        change([&] { over_ = true; });
        if (thread_.joinable()) thread_.join();
    }

private:
    static constexpr auto TICK = std::chrono::seconds(2), AWAY = std::chrono::seconds(3), RETRY = std::chrono::seconds(20);
    static constexpr auto SOON = std::chrono::milliseconds(100);
    static constexpr BYTE REPORT = 7, FOLLOW = 13 /* the effect */, ALL_KEYS = 0x65;

    template <class F> void change(F f) {
        { std::lock_guard<std::mutex> hold(lock_); f(); }
        wake_.notify_one();
    }

    void run() {
        std::unique_lock<std::mutex> hold(lock_);
        for (;;) {
            const auto now = Clock::now();
            if (front_) yielded_ = false;
            const bool front = front_, over = over_, again = std::exchange(again_, false);
            bool want = !over_ && !frame_.empty() && !yielded_ && (front_ || now < since_ + AWAY);
            const std::wstring frame = frame_;
            std::vector<std::function<void(bool)>> asks;
            asks.swap(asks_);
            hold.unlock();
            if (!asks.empty()) for (int i = 0; i < 50 && !own(true); i++) Sleep(100);  // (Blender lets go in a moment)
            for (auto& a : asks) a(find());
            if (again) { on_ = 0; keyboard_.reset(); looked_ = false; }
            if (want && !front && WaitForSingleObject(wanted_.h, 0) == WAIT_OBJECT_0) {  // Blender is in front: it goes on from here
                on_ = 0; shown_.clear(); yielded_ = true; want = false;
            }
            else if (want) { if (own(true)) light(frame, now); }
            else if ((over || !yielded_) && (on_ || kept()) && own(false)) giveBack();
            const bool waiting = want && !mine_;
            if (!want) letGo();
            hold.lock();
            if (over) return;
            const auto news = [&] { return over_ || again_ || !asks_.empty() || frame_ != frame || (front_ && !want && !frame_.empty()); };
            if (waiting || (want && !front_)) wake_.wait_for(hold, SOON, news);
            else if (want) wake_.wait_until(hold, now + TICK, [&] { return news() || !front_; });
            else wake_.wait(hold, news);
        }
    }

    // ---------- one program at a time ----------

    bool own(bool ask) {
        if (mine_) return true;
        const DWORD got = WaitForSingleObject(turn_.h, 0);
        mine_ = got == WAIT_OBJECT_0 || got == WAIT_ABANDONED;
        if (mine_) shown_.clear();
        if (ask) { if (mine_) ResetEvent(wanted_.h); else SetEvent(wanted_.h); }
        return mine_;
    }
    void letGo() { if (mine_) { ReleaseMutex(turn_.h); mine_ = false; } }

    // ---------- the packets ----------

    static LightPacket packet(BYTE op, BYTE a = 0, BYTE b = 0) { LightPacket p{}; p[0] = REPORT; p[1] = op; p[2] = 0xC0; p[3] = 3; p[4] = a; p[5] = b; return p; }
    bool tell(LightPacket p) { return keyboard_ && keyboard_->set(p); }
    bool read(LightPacket& p) {
        if (!tell(p)) return false;
        p = {};
        p[0] = REPORT;
        return keyboard_->get(p);
    }

    bool find() {
        if (keyboard_) return true;
        if (looked_ && !there_) return false;  // it is part of the computer: it does not turn up later
        looked_ = true;
        if (testFolder().empty()) keyboard_ = HidKeyboard::find();
        else if (PathFileExistsW(PaperKeyboard::path(L"profile.bin").c_str())) keyboard_ = std::make_unique<PaperKeyboard>();
        LightPacket p = packet(0xD1);
        if (keyboard_ && (!read(p) || p[4])) keyboard_.reset();
        if (keyboard_ && keys_.empty()) readKeys();
        there_ = there_ || keyboard_;
        return !!keyboard_;
    }
    void readKeys() {  // which lights it has
        LightPacket p = packet(0xC4, 7);
        if (!read(p)) return;
        const int rows = std::min<int>(p[5], 16), wide = std::min<int>(p[6], 32);
        for (int row = 0; row <= rows; row++) {
            p = row < rows ? packet(0xC5, 7, (BYTE)row) : packet(0xC5, 8);  // the last: the lights that are not keys
            if (!read(p)) continue;
            for (int x = 0; x < wide; x++) {
                const WORD code = (WORD)(p[7 + x * 3] | p[8 + x * 3] << 8);
                if (code && std::find(keys_.begin(), keys_.end(), code) == keys_.end()) keys_.push_back(code);
            }
        }
    }

    // How long the description of a profile is; 0 if it is not one.
    static size_t length(const LightPacket& p) {
        size_t i = 7;
        auto next = [&]() -> size_t { return i < p.size() ? p[i++] : p.size(); };
        if (p[0] != REPORT || !p[4] || p[4] > 6) return 0;
        while (i < p.size() && p[i]) {
            i++;
            i += 2 * next();  // the settings of an effect, its colours, its keys
            i += 3 * next();
            i += 2 * next();
            if (i > p.size()) return 0;
        }
        return i;
    }
    static LightPacket following(BYTE profile) {
        LightPacket p = packet(0xCB, profile, 1);
        const BYTE effect[] = {1, 1, 6, 1, FOLLOW, 2, 0, 3, 0, 4, 0, 5, 0, 6, 0, 0, 1, ALL_KEYS, 0};
        std::copy(std::begin(effect), std::end(effect), p.begin() + 6);
        p[2] = (BYTE)(6 + sizeof effect);
        return p;
    }
    static bool ours(const LightPacket& p) { return length(p) && p[7] && p[8] == 6 && p[9] == 1 && p[10] == FOLLOW; }

    // ---------- the profile put aside ----------

    static constexpr const wchar_t* KEPT = L"KeyboardProfile";
    static bool kept(LightPacket* out = nullptr) {
        LightPacket p{};
        DWORD size = (DWORD)p.size();
        if (RegGetValueW(HKEY_CURRENT_USER, APP_KEY, KEPT, RRF_RT_REG_BINARY, nullptr, p.data(), &size) || size != p.size() || !length(p)) return false;
        if (out) *out = p;
        return true;
    }

    bool take() {
        if (!find()) return false;
        LightPacket p = packet(0xCA), old;
        if (!read(p)) return false;
        const BYTE profile = p[4];
        if (!profile || profile > 6) return false;  // its lights are off: they stay off
        if (kept(&old) && old[4] != profile && !giveBack()) return false;
        p = packet(0xCC, profile);
        if (!read(p)) return false;
        p[4] = profile;
        if (!length(p)) return false;  // not as expected: better not to touch it
        if (!ours(p)) {
            if (RegSetKeyValueW(HKEY_CURRENT_USER, APP_KEY, KEPT, REG_BINARY, p.data(), (DWORD)p.size())) return false;
            if (!tell(following(profile))) return false;
            Sleep(30);
        }
        if (!tell(packet(0xD0, 1, profile))) return false;
        on_ = profile;
        return true;
    }
    bool giveBack() {
        if (!find()) return false;
        LightPacket old{}, p;
        const bool have = kept(&old);
        const BYTE profile = have ? old[4] : on_;
        bool done = tell(packet(0xD0, 2, profile));
        on_ = 0;
        if (!have) return done;
        for (int tries = 0; tries < 3; tries++) {
            p = packet(0xCC, profile);
            done = read(p);
            p[4] = profile;
            if (done && !ours(p)) break;  // it is back (or somebody chose new lights meanwhile)
            done = false;
            p = old;
            const size_t size = length(old);
            std::fill(p.begin() + size, p.end(), (BYTE)0);
            p[1] = 0xCB; p[2] = (BYTE)size; p[3] = 3;
            tell(p);
            Sleep(30);
        }
        if (done) RegDeleteKeyValueW(HKEY_CURRENT_USER, APP_KEY, KEPT);
        return done;
    }

    void light(const std::wstring& frame, Clock::time_point now) {
        bool fresh = false;
        if (on_ && now >= check_) {  // Fn+Spazio changes the profile: the lights follow to the new one
            LightPacket p = packet(0xCA);
            if (!read(p)) lost(now);
            else if (p[4] != on_) { giveBack(); check_ = {}; }
            else { check_ = now + TICK; fresh = true; }
        }
        if (!on_) {
            if (now < check_) return;
            check_ = now + RETRY;
            if (!take()) return;
            check_ = now + TICK;
            fresh = true;
        }
        if (fresh || frame != shown_) { if (tell(painted(frame))) shown_ = frame; else lost(now); }
    }
    void lost(Clock::time_point now) { keyboard_.reset(); on_ = 0; check_ = now + RETRY; }

    LightPacket painted(const std::wstring& frame) const {
        std::map<WORD, unsigned long> colors;
        unsigned long others = 0;
        for (size_t at = 0; at < frame.size();) {
            const size_t end = std::min(frame.find(L' ', at), frame.size()), mid = frame.find(L':', at);
            if (mid < end) {
                const std::wstring name = frame.substr(at, mid - at);
                const unsigned long color = wcstoul(frame.c_str() + mid + 1, nullptr, 16);
                if (name == L"*") others = color; else if (const WORD code = keyNamed(name)) colors[code] = color;
            }
            at = end + 1;
        }
        LightPacket p = packet(0xA1);
        size_t i = 4;
        for (WORD code : keys_) {
            if (i + 5 > p.size()) break;
            const auto c = colors.find(code);
            const unsigned long color = c == colors.end() ? others : c->second;
            p[i++] = (BYTE)code; p[i++] = (BYTE)(code >> 8);
            p[i++] = (BYTE)(color >> 16); p[i++] = (BYTE)(color >> 8); p[i++] = (BYTE)color;
        }
        return p;
    }

    // The number each key has in the controller, by the place it has on the keyboard.
    static WORD keyNamed(const std::wstring& name) {
        static const std::map<std::wstring, WORD> keys = [] {
            std::map<std::wstring, WORD> m = {
                {L"Escape", 0x01}, {L"Insert", 0x0E}, {L"PrintScreen", 0x0F}, {L"Delete", 0x10}, {L"Home", 0x11}, {L"End", 0x12}, {L"PageUp", 0x13}, {L"PageDown", 0x14},
                {L"Backquote", 0x16}, {L"Minus", 0x21}, {L"Equal", 0x22}, {L"Backspace", 0x38}, {L"Tab", 0x40}, {L"BracketLeft", 0x4C}, {L"BracketRight", 0x4D},
                {L"CapsLock", 0x55}, {L"Semicolon", 0x5D}, {L"Quote", 0x5F}, {L"Backslash", 0xA8}, {L"Enter", 0x77}, {L"ShiftLeft", 0x6A}, {L"IntlBackslash", 0x4E},
                {L"Comma", 0x74}, {L"Period", 0x75}, {L"Slash", 0x76}, {L"ShiftRight", 0x8D}, {L"ControlLeft", 0x7F}, {L"Fn", 0x80}, {L"MetaLeft", 0x96}, {L"AltLeft", 0x97}, {L"Space", 0x98},
                {L"AltRight", 0x9A}, {L"ControlRight", 0x9B}, {L"ArrowLeft", 0x9C}, {L"ArrowUp", 0x9D}, {L"ArrowDown", 0x9F}, {L"ArrowRight", 0xA1},
                {L"NumLock", 0x26}, {L"NumpadDivide", 0x27}, {L"NumpadMultiply", 0x28}, {L"NumpadSubtract", 0x29}, {L"NumpadAdd", 0x68}, {L"NumpadEnter", 0xA7}, {L"NumpadDecimal", 0xA5}};
            const std::pair<const wchar_t*, std::vector<WORD>> rows[] = {
                {L"QWERTYUIOP", {0x42, 0x43, 0x44, 0x45, 0x46, 0x47, 0x48, 0x49, 0x4A, 0x4B}},
                {L"ASDFGHJKL", {0x6D, 0x6E, 0x58, 0x59, 0x5A, 0x71, 0x72, 0x5B, 0x5C}},
                {L"ZXCVBNM", {0x82, 0x83, 0x6F, 0x70, 0x87, 0x88, 0x73}}};
            for (auto& [letters, codes] : rows) for (size_t i = 0; i < codes.size(); i++) m[std::wstring(L"Key") + letters[i]] = codes[i];
            const WORD pad[] = {0xA3, 0x8E, 0x90, 0x92, 0x79, 0x7B, 0x7C, 0x4F, 0x50, 0x51};
            for (int i = 0; i < 10; i++) { m[L"Digit" + std::to_wstring(i)] = (WORD)(i ? 0x16 + i : 0x20); m[L"Numpad" + std::to_wstring(i)] = pad[i]; }
            for (int i = 1; i <= 12; i++) m[L"F" + std::to_wstring(i)] = (WORD)(1 + i);
            return m;
        }();
        const auto k = keys.find(name);
        return k == keys.end() ? (WORD)0 : k->second;
    }

    std::thread thread_;
    std::mutex lock_;
    std::condition_variable wake_;
    // under the lock
    std::wstring frame_;
    std::vector<std::function<void(bool)>> asks_;
    bool front_ = false, again_ = false, over_ = false;
    Clock::time_point since_{};
    // of the thread
    std::unique_ptr<Keyboard> keyboard_;
    std::vector<WORD> keys_;
    std::wstring shown_;
    Clock::time_point check_{};
    BYTE on_ = 0;  // the profile that follows the app
    bool looked_ = false, there_ = false;
    FileHandle turn_{CreateMutexW(nullptr, FALSE, L"Local\\DoodleMusicKeyboardLights")}, wanted_{CreateEventW(nullptr, FALSE, FALSE, L"Local\\DoodleMusicKeyboardLightsWanted")};
    bool mine_ = false, yielded_ = false;
};
