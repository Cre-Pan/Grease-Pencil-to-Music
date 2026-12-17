import CoreMIDI
import Foundation
import WebKit

/// MIDI keyboards in the iPad app. WebKit has no Web MIDI (Safari, Chrome and every other browser
/// on iPad use it), so the page's navigator.requestMIDIAccess is a stand-in (`shim` below) and the
/// notes come from CoreMIDI here: every source (USB, the camera adapter, Bluetooth paired in
/// another app, the network session) is listened to and each message is handed to the page as the
/// bytes Web MIDI would give.
final class MidiBridge {
    weak var web: WKWebView?
    private var client = MIDIClientRef()
    private var port = MIDIPortRef()
    private var started = false
    /// Source ids (CoreMIDI unique ids) already connected to the port.
    private var connected = Set<MIDIUniqueID>()
    /// A SysEx message arriving in pieces, per source.
    private var sysex: [MIDIUniqueID: [UInt8]] = [:]
    private let lock = NSLock()

    /// Called when the page asks for MIDI access (and again on every reload).
    func start() {
        if !started {
            started = true
            MIDIClientCreateWithBlock("Doodle Music" as CFString, &client) { [weak self] note in
                let id = note.pointee.messageID
                if id == .msgSetupChanged || id == .msgObjectAdded || id == .msgObjectRemoved {
                    DispatchQueue.main.async { self?.refresh() }
                }
            }
            MIDIInputPortCreateWithProtocol(client, "Doodle Music in" as CFString, ._1_0, &port) { [weak self] list, src in
                guard let self = self else { return }
                let uid = MIDIUniqueID(truncatingIfNeeded: Int(bitPattern: src))
                let messages = self.decode(list, uid: uid)
                if messages.isEmpty { return }
                DispatchQueue.main.async { self.deliver(uid, messages) }
            }
        }
        refresh()
    }

    /// Connects any new source and tells the page which keyboards are there.
    func refresh() {
        guard started else { return }
        var ports: [[String: Any]] = []
        var present = Set<MIDIUniqueID>()
        for i in 0..<MIDIGetNumberOfSources() {
            let src = MIDIGetSource(i)
            if src == 0 { continue }
            var uid: MIDIUniqueID = 0
            MIDIObjectGetIntegerProperty(src, kMIDIPropertyUniqueID, &uid)
            if Self.offline(src) { continue }
            present.insert(uid)
            if !connected.contains(uid) {
                // the unique id travels with the packets as the connection's refCon
                if MIDIPortConnectSource(port, src, UnsafeMutableRawPointer(bitPattern: Int(uid))) == noErr {
                    connected.insert(uid)
                }
            }
            ports.append(["id": String(uid), "name": Self.name(src), "manufacturer": Self.string(src, kMIDIPropertyManufacturer)])
        }
        connected.formIntersection(present)
        guard let json = try? JSONSerialization.data(withJSONObject: ports), let s = String(data: json, encoding: .utf8) else { return }
        web?.evaluateJavaScript("window.__gp2mMidi && window.__gp2mMidi.ports(\(s))", completionHandler: nil)
    }

    private func deliver(_ uid: MIDIUniqueID, _ messages: [[UInt8]]) {
        let arr = messages.map { "[" + $0.map(String.init).joined(separator: ",") + "]" }.joined(separator: ",")
        web?.evaluateJavaScript("window.__gp2mMidi && window.__gp2mMidi.msg('\(uid)', [\(arr)])", completionHandler: nil)
    }

    // MARK: Universal MIDI Packets (MIDI 1.0 protocol) back to MIDI 1.0 bytes

    private func decode(_ list: UnsafePointer<MIDIEventList>, uid: MIDIUniqueID) -> [[UInt8]] {
        var out: [[UInt8]] = []
        lock.lock(); defer { lock.unlock() }
        for packet in list.unsafeSequence() {
            let count = Int(packet.pointee.wordCount)
            let words: [UInt32] = withUnsafeBytes(of: packet.pointee.words) { raw in
                Array(raw.bindMemory(to: UInt32.self).prefix(count))
            }
            var i = 0
            while i < words.count {
                let w = words[i]
                let type = w >> 28
                let size = [1, 1, 1, 2, 2, 4, 1, 1, 2, 2, 2, 3, 3, 4, 4, 4][Int(type)]
                let b1 = UInt8((w >> 16) & 0xff), b2 = UInt8((w >> 8) & 0x7f), b3 = UInt8(w & 0x7f)
                switch type {
                case 0x1:  // system common and real time (clock, start, stop...)
                    switch b1 {
                    case 0xf1, 0xf3: out.append([b1, b2])
                    case 0xf2: out.append([b1, b2, b3])
                    default: out.append([b1])
                    }
                case 0x2:  // MIDI 1.0 channel voice
                    let kind = b1 & 0xf0
                    out.append(kind == 0xc0 || kind == 0xd0 ? [b1, b2] : [b1, b2, b3])
                case 0x3 where i + 1 < words.count:  // SysEx, up to 6 bytes a packet
                    let status = (w >> 20) & 0xf, n = Int((w >> 16) & 0xf)
                    let w2 = words[i + 1]
                    let all: [UInt8] = [UInt8((w >> 8) & 0x7f), UInt8(w & 0x7f),
                                        UInt8((w2 >> 24) & 0x7f), UInt8((w2 >> 16) & 0x7f), UInt8((w2 >> 8) & 0x7f), UInt8(w2 & 0x7f)]
                    let data = Array(all.prefix(min(n, 6)))
                    switch status {
                    case 0: out.append([0xf0] + data + [0xf7])           // complete in one
                    case 1: sysex[uid] = data                            // start
                    case 2: sysex[uid, default: []] += data              // continue
                    default:                                             // end
                        out.append([0xf0] + (sysex[uid] ?? []) + data + [0xf7])
                        sysex[uid] = nil
                    }
                default: break  // MIDI 2.0 and utility messages: not sent with the 1.0 protocol
                }
                i += size
            }
        }
        return out
    }

    // MARK: names

    private static func offline(_ obj: MIDIObjectRef) -> Bool {
        var v: Int32 = 0
        MIDIObjectGetIntegerProperty(obj, kMIDIPropertyOffline, &v)
        return v != 0
    }

    private static func string(_ obj: MIDIObjectRef, _ prop: CFString) -> String {
        var s: Unmanaged<CFString>?
        guard MIDIObjectGetStringProperty(obj, prop, &s) == noErr, let v = s?.takeRetainedValue() else { return "" }
        return v as String
    }

    /// The name a person knows: the device's, as GarageBand shows it.
    private static func name(_ src: MIDIEndpointRef) -> String {
        let n = string(src, kMIDIPropertyDisplayName)
        return n.isEmpty ? (string(src, kMIDIPropertyName).isEmpty ? "MIDI" : string(src, kMIDIPropertyName)) : n
    }

    /// navigator.requestMIDIAccess for the page, injected before its own scripts. Inputs only:
    /// the app sends no MIDI out. Ports come from `__gp2mMidi.ports`, notes from `__gp2mMidi.msg`.
    static let shim = """
    (function () {
      if (navigator.requestMIDIAccess || !window.webkit || !window.webkit.messageHandlers.midi) return;
      var inputs = new Map(), outputs = new Map(), access = null, waiting = [];
      function Target() { this._l = {}; }
      Target.prototype.addEventListener = function (t, f) { (this._l[t] = this._l[t] || []).push(f); };
      Target.prototype.removeEventListener = function (t, f) { var l = this._l[t] || []; var i = l.indexOf(f); if (i >= 0) l.splice(i, 1); };
      Target.prototype._fire = function (t, ev) {
        var h = this["on" + t]; if (typeof h === "function") h.call(this, ev);
        (this._l[t] || []).slice().forEach(function (f) { f.call(this, ev); }, this);
      };
      function Input(p) {
        Target.call(this);
        this.id = p.id; this.name = p.name; this.manufacturer = p.manufacturer || ""; this.version = "";
        this.type = "input"; this.state = "connected"; this.connection = "open"; this.onmidimessage = null; this.onstatechange = null;
      }
      Input.prototype = Object.create(Target.prototype);
      Input.prototype.open = function () { return Promise.resolve(this); };
      Input.prototype.close = function () { return Promise.resolve(this); };
      window.__gp2mMidi = {
        ports: function (list) {
          var seen = {}, changed = [];
          list.forEach(function (p) {
            seen[p.id] = 1;
            var i = inputs.get(p.id);
            if (!i) { i = new Input(p); inputs.set(p.id, i); changed.push(i); }
            else if (i.state !== "connected") { i.state = "connected"; i.connection = "open"; changed.push(i); }
          });
          inputs.forEach(function (i, id) { if (!seen[id] && i.state !== "disconnected") { i.state = "disconnected"; i.connection = "closed"; changed.push(i); } });
          inputs.forEach(function (i, id) { if (i.state === "disconnected") inputs.delete(id); });
          if (!access) { access = new Target(); access.inputs = inputs; access.outputs = outputs; access.sysexEnabled = true; access.onstatechange = null;
            waiting.forEach(function (f) { f(access); }); waiting = []; return; }
          changed.forEach(function (port) { var ev = { port: port, target: access }; port._fire("statechange", ev); access._fire("statechange", ev); });
        },
        msg: function (id, list) {
          var i = inputs.get(id); if (!i) return;
          var t = performance.now();
          list.forEach(function (bytes) { i._fire("midimessage", { data: new Uint8Array(bytes), timeStamp: t, receivedTime: t, target: i, currentTarget: i }); });
        }
      };
      navigator.requestMIDIAccess = function () {
        return new Promise(function (resolve) {
          if (access) { resolve(access); return; }
          waiting.push(resolve);
          window.webkit.messageHandlers.midi.postMessage("start");
        });
      };
    })();
    """
}
