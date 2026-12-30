import UIKit
import UniformTypeIdentifiers
import WebKit

/// The folder of the projects in the Files app, one .doodle each (window.webkit.messageHandlers.folder).
/// The app's own (Su iPad › Doodle Music), which iPadOS deletes with the app, or one you choose, in
/// iCloud Drive or anywhere in Files, which stays. The page decides what to write and what to read
/// (web/app.html, "Progetti in File"); here are the files:
///   { do: "where" }                              { id, kind, path, ok }
///   { do: "pick" }                               the system's folder picker; the same answer, or null
///   { do: "own" }                                back to the app's own folder
///   { do: "list" }                               [{ path, size, modified, away }], paths from the folder
///   { do: "inside", file }                       the path in the folder of a file opened with the app, or null
///   { do: "open", path }                         [token, size], read and closed through FileBridge
///   { do: "write", path, at, data, last, was }   in pieces; with the last one the file takes its place
///   { do: "move", path, to } and { do: "trash", path }
/// `was` is [size, modified] of the file as the page knows it, or null for a new one: when what is
/// there is something else, it is not touched and the answer is the error "changed".
final class ProjectFolder: NSObject, WKScriptMessageHandlerWithReply, UIDocumentPickerDelegate {
    static let name = "Doodle Music"
    private static let bookmarkKey = "projectFolder", idKey = "projectFolderId", subKey = "projectFolderSub"

    var present: (UIViewController) -> Void = { _ in }
    var lend: (URL) -> (Int, Int)? = { _ in nil }

    /// One at a time and never on the main queue: iCloud may have to download a file first.
    private let work = DispatchQueue(label: "project-folder", qos: .utility)
    private let documents: URL
    private let defaults: UserDefaults
    private var picking: ((Any?, String?) -> Void)?
    private var chosen: URL?  // resolved and opened once, for as long as the app lives
    private var writing: (path: String, url: URL, handle: FileHandle)?

    init(documents: URL = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0], defaults: UserDefaults = .standard) {
        self.documents = documents
        self.defaults = defaults
        super.init()
        try? FileManager.default.removeItem(at: Self.scratch)
    }
    private static let scratch = FileManager.default.temporaryDirectory.appendingPathComponent("folder", isDirectory: true)
    private static func scratchFile() throws -> URL {
        try FileManager.default.createDirectory(at: scratch, withIntermediateDirectories: true)
        return scratch.appendingPathComponent(UUID().uuidString)
    }

    // MARK: which folder

    private var isChosen: Bool { defaults.data(forKey: Self.bookmarkKey) != nil }

    /// The folder in use, or nil when the chosen one is not there (deleted, or its provider is gone).
    private func root() -> URL? {
        guard let bookmark = defaults.data(forKey: Self.bookmarkKey) else { return documents }
        if chosen == nil {
            var stale = false
            guard let url = try? URL(resolvingBookmarkData: bookmark, bookmarkDataIsStale: &stale) else { return nil }
            guard url.startAccessingSecurityScopedResource() else { return nil }
            chosen = url
            if stale, let fresh = try? url.bookmarkData() { defaults.set(fresh, forKey: Self.bookmarkKey) }
        }
        guard let base = chosen, !base.pathComponents.contains(".Trash"), Self.isFolder(base) else {
            chosen?.stopAccessingSecurityScopedResource(); chosen = nil  // moved meanwhile: resolved again next time
            return nil
        }
        guard let sub = defaults.string(forKey: Self.subKey), !sub.isEmpty else { return base }
        let folder = base.appendingPathComponent(sub, isDirectory: true)
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        return Self.isFolder(folder) ? folder : nil
    }

    private static func isFolder(_ url: URL) -> Bool {
        var folder: ObjCBool = false
        return FileManager.default.fileExists(atPath: url.path, isDirectory: &folder) && folder.boolValue
    }

    private func whereNow() -> [String: Any] {
        guard isChosen else { return ["id": "app", "kind": "app", "path": [Self.name], "ok": true] }
        let id = defaults.string(forKey: Self.idKey) ?? "chosen"
        guard let url = root() else { return ["id": id, "kind": "other", "path": [String](), "ok": false] }
        let parts = url.pathComponents
        if let at = parts.firstIndex(of: "com~apple~CloudDocs") { return ["id": id, "kind": "icloud", "path": Array(parts[(at + 1)...]), "ok": true] }
        return ["id": id, "kind": "other", "path": [url.lastPathComponent], "ok": true]
    }

    /// A folder with other things in it (iCloud Drive itself) gets a "Doodle Music" of its own inside.
    static func subfolder(for url: URL) -> String {
        if url.lastPathComponent == name { return "" }
        let inside = (try? FileManager.default.contentsOfDirectory(atPath: url.path))?.filter { !$0.hasPrefix(".") || $0.hasSuffix(".icloud") } ?? []
        if inside.contains(name) { return name }
        return inside.isEmpty || inside.contains(where: { $0.lowercased().hasSuffix(".doodle") || $0.lowercased().hasSuffix(".doodle.icloud") }) ? "" : name
    }

    func choose(_ url: URL) throws {
        guard url.startAccessingSecurityScopedResource() || FileManager.default.isWritableFile(atPath: url.path) else { throw CocoaError(.fileReadNoPermission) }
        let bookmark = try url.bookmarkData()
        let before = root()?.resolvingSymlinksInPath().path
        chosen?.stopAccessingSecurityScopedResource()
        chosen = url
        defaults.set(bookmark, forKey: Self.bookmarkKey)
        defaults.set(Self.subfolder(for: url), forKey: Self.subKey)
        // the same folder chosen again is still the same for the page
        if defaults.string(forKey: Self.idKey) == nil || root()?.resolvingSymlinksInPath().path != before { defaults.set(UUID().uuidString, forKey: Self.idKey) }
    }

    private func useOwn() {
        chosen?.stopAccessingSecurityScopedResource(); chosen = nil
        for key in [Self.bookmarkKey, Self.idKey, Self.subKey] { defaults.removeObject(forKey: key) }
    }

    private func pick(_ reply: @escaping (Any?, String?) -> Void) {
        picking?(nil, nil)
        picking = reply
        let picker = UIDocumentPickerViewController(forOpeningContentTypes: [.folder])
        picker.delegate = self
        present(picker)
    }
    func documentPicker(_ controller: UIDocumentPickerViewController, didPickDocumentsAt urls: [URL]) {
        let reply = picking; picking = nil
        guard let url = urls.first else { reply?(nil, nil); return }
        work.async {
            do { try self.choose(url); self.answer(reply, self.whereNow()) } catch { self.answer(reply, nil, error) }
        }
    }
    func documentPickerWasCancelled(_ controller: UIDocumentPickerViewController) { picking?(nil, nil); picking = nil }

    /// The path in the folder of a file opened with the app, or nil when it is not one of them.
    private func path(of url: URL) -> String? {
        guard let root = root() else { return nil }
        let base = root.resolvingSymlinksInPath().path + "/", file = url.resolvingSymlinksInPath().path
        guard file.hasPrefix(base) else { return nil }
        let path = String(file.dropFirst(base.count))
        return path.hasPrefix("Inbox/") && !isChosen ? nil : path
    }

    // MARK: messages

    private func answer(_ reply: ((Any?, String?) -> Void)?, _ value: Any?, _ error: Error? = nil) {
        DispatchQueue.main.async { reply?(value, error.map { ($0 as? Refused)?.text ?? $0.localizedDescription }) }
    }
    private struct Refused: Error { let text: String }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage, replyHandler: @escaping (Any?, String?) -> Void) {
        guard message.frameInfo.isMainFrame, let body = message.body as? [String: Any], let what = body["do"] as? String else { return replyHandler(nil, "message") }
        if what == "pick" { return pick(replyHandler) }
        work.async {
            do {
                switch what {
                case "where": self.answer(replyHandler, self.whereNow())
                case "own": self.useOwn(); self.answer(replyHandler, self.whereNow())
                case "inside": self.answer(replyHandler, (body["file"] as? String).flatMap { self.path(of: URL(fileURLWithPath: $0)) })
                case "list": self.answer(replyHandler, try self.list())
                case "open":
                    let copy = try self.copyOut(try self.file(body["path"]))
                    DispatchQueue.main.async {
                        guard let (token, size) = self.lend(copy) else { return replyHandler(nil, "file") }
                        replyHandler([token, size], nil)
                    }
                case "write": self.answer(replyHandler, try self.write(body))
                case "move": self.answer(replyHandler, try self.move(try self.file(body["path"]), to: try self.file(body["to"])))
                case "trash": try self.trash(try self.file(body["path"])); self.answer(replyHandler, true)
                default: self.answer(replyHandler, nil, Refused(text: "message"))
                }
            } catch { self.answer(replyHandler, nil, error) }
        }
    }

    // MARK: files

    /// A path of the page as a file inside the folder, and never outside.
    private func file(_ path: Any?) throws -> URL {
        guard let root = root() else { throw Refused(text: "folder") }
        guard let path = path as? String, !path.isEmpty else { throw Refused(text: "message") }
        let parts = path.components(separatedBy: "/")
        guard parts.allSatisfy({ !$0.isEmpty && !$0.hasPrefix(".") }), path.lowercased().hasSuffix(".doodle") else { throw Refused(text: "path") }
        return parts.reduce(root) { $0.appendingPathComponent($1) }
    }

    private static func stamp(_ url: URL) -> [Int]? {
        guard let a = try? FileManager.default.attributesOfItem(atPath: url.path), a[.type] as? FileAttributeType == .typeRegular,
              let size = a[.size] as? Int, let date = a[.modificationDate] as? Date else { return nil }
        return [size, Int((date.timeIntervalSince1970 * 1000).rounded())]
    }

    func list() throws -> [[String: Any]] {
        guard let root = root() else { throw Refused(text: "folder") }
        var out: [[String: Any]] = []
        func look(_ folder: URL, _ prefix: String, _ depth: Int) throws {
            for name in try FileManager.default.contentsOfDirectory(atPath: folder.path) {
                let url = folder.appendingPathComponent(name)
                if name.hasPrefix(".") {  // ".Nome.doodle.icloud": in iCloud and not on the iPad (iPadOS before 26)
                    guard name.hasSuffix(".doodle.icloud") else { continue }
                    try? FileManager.default.startDownloadingUbiquitousItem(at: url)
                    out.append(["path": prefix + String(name.dropFirst().dropLast(7)), "size": 0, "modified": 0, "away": true])
                } else if Self.isFolder(url) {
                    if depth < 8, !(prefix.isEmpty && name == "Inbox" && !isChosen) { try? look(url, prefix + name + "/", depth + 1) }
                } else if name.lowercased().hasSuffix(".doodle"), let s = Self.stamp(url) {
                    out.append(["path": prefix + name, "size": s[0], "modified": s[1], "away": false])
                }
            }
        }
        try look(root, "", 0)
        return out
    }

    /// Together with whoever else uses the file (iCloud, the Files app); given up after a minute.
    private func coordinate(_ body: (NSFileCoordinator, NSErrorPointer) -> Void) throws {
        let coordinator = NSFileCoordinator()
        let giveUp = DispatchWorkItem { coordinator.cancel() }
        DispatchQueue.global().asyncAfter(deadline: .now() + 60, execute: giveUp)
        defer { giveUp.cancel() }
        var error: NSError?
        body(coordinator, &error)
        if let error = error { throw error }
    }

    /// A copy to read at leisure; FileBridge deletes it once the page has it all.
    private func copyOut(_ url: URL) throws -> URL {
        let copy = try Self.scratchFile()
        var failed: Error?
        try coordinate { c, e in
            c.coordinate(readingItemAt: url, options: [], error: e) { real in
                do { try FileManager.default.copyItem(at: real, to: copy) } catch { failed = error }
            }
        }
        if let failed = failed { throw failed }
        return copy
    }

    private func write(_ body: [String: Any]) throws -> Any {
        guard let path = body["path"] as? String, let at = body["at"] as? Int,
              let text = body["data"] as? String, let data = Data(base64Encoded: text) else { throw Refused(text: "message") }
        let dest = try file(path)
        if at == 0 {
            dropWriting()
            let url = try Self.scratchFile()
            try Data().write(to: url)
            writing = (path, url, try FileHandle(forWritingTo: url))
        }
        guard let now = writing, now.path == path, try now.handle.offset() == UInt64(at) else { throw Refused(text: "message") }
        do {
            try now.handle.write(contentsOf: data)
            guard body["last"] as? Bool == true else { return true }
            try now.handle.close()
            defer { dropWriting() }
            return try put(now.url, at: dest, was: body["was"] as? [Int])
        } catch { dropWriting(); throw error }
    }
    private func dropWriting() {
        guard let now = writing else { return }
        writing = nil
        try? now.handle.close()
        try? FileManager.default.removeItem(at: now.url)
    }

    /// The new file takes the place of the old one in one go: closed halfway, the old one is still whole.
    private func put(_ new: URL, at dest: URL, was: [Int]?) throws -> [Int] {
        let files = FileManager.default
        try files.createDirectory(at: dest.deletingLastPathComponent(), withIntermediateDirectories: true)
        var failed: Error?
        try coordinate { c, e in
            c.coordinate(writingItemAt: dest, options: .forReplacing, error: e) { real in
                do {
                    guard Self.stamp(real) == was, was != nil || !files.fileExists(atPath: real.path) else { throw Refused(text: "changed") }
                    if was == nil { try files.moveItem(at: new, to: real) }
                    else if (try? files.replaceItemAt(real, withItemAt: new)) == nil {  // a provider that cannot swap files
                        try Data(contentsOf: new, options: .mappedIfSafe).write(to: real, options: .atomic)
                    }
                } catch { failed = error }
            }
        }
        if let failed = failed { throw failed }
        guard let now = Self.stamp(dest) else { throw CocoaError(.fileWriteUnknown) }
        return now
    }

    private func move(_ from: URL, to: URL) throws -> [Int] {
        let files = FileManager.default
        try files.createDirectory(at: to.deletingLastPathComponent(), withIntermediateDirectories: true)
        var failed: Error?
        try coordinate { c, e in
            c.coordinate(writingItemAt: from, options: .forMoving, writingItemAt: to, options: .forReplacing, error: e) { a, b in
                do {
                    try files.moveItem(at: a, to: b)
                    c.item(at: a, didMoveTo: b)
                } catch { failed = error }
            }
        }
        if let failed = failed { throw failed }
        tidy(from.deletingLastPathComponent())
        guard let now = Self.stamp(to) else { throw CocoaError(.fileNoSuchFile) }
        return now
    }

    /// To Eliminati di recente of the Files app, where there is one.
    private func trash(_ url: URL) throws {
        var failed: Error?
        try coordinate { c, e in
            c.coordinate(writingItemAt: url, options: .forDeleting, error: e) { real in
                do { try FileManager.default.trashItem(at: real, resultingItemURL: nil) } catch {
                    do { try FileManager.default.removeItem(at: real) } catch { failed = error }
                }
            }
        }
        if let failed = failed { throw failed }
        tidy(url.deletingLastPathComponent())
    }

    /// The folders left empty by a move or a deletion go (rmdir: only when there is nothing inside).
    private func tidy(_ folder: URL) {
        guard let top = root()?.resolvingSymlinksInPath().path else { return }
        var at = folder.resolvingSymlinksInPath()
        while at.path.hasPrefix(top + "/"), rmdir(at.path) == 0 { at.deleteLastPathComponent() }
    }
}
