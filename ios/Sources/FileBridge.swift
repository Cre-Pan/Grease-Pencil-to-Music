import Foundation
import WebKit

/// Files between the page and the app, in pieces of a few MB (window.webkit.messageHandlers.file):
/// each message gets an answer, so the page sends or asks for the next piece only when this one is done.
///   { do: "asset", path }                  a file of the site inside the app (base64): a page on
///                                          https may not fetch() from an app's own scheme
///   { do: "write", name, at, data, last }  an exported file; with the last piece, the share sheet
///   { do: "read", token, at, size }        a file opened with the app (base64)
///   { do: "close", token }                 the page has it all
final class FileBridge: NSObject, WKScriptMessageHandlerWithReply {
    var share: (URL) -> Void = { _ in }

    private struct Lent { let url: URL; let handle: FileHandle; let scoped: Bool }
    private var lent: [Int: Lent] = [:]
    private var lastToken = 0
    private var writing: (url: URL, handle: FileHandle)?

    override init() {
        super.init()
        try? FileManager.default.removeItem(at: Self.exports)  // left by a launch that was closed halfway
    }
    private static let exports = FileManager.default.temporaryDirectory.appendingPathComponent("exports", isDirectory: true)

    /// A file opened with the app, for the page to read: its number and size.
    func lend(_ url: URL) -> (Int, Int)? {
        let scoped = url.startAccessingSecurityScopedResource()
        guard let handle = try? FileHandle(forReadingFrom: url), let size = try? handle.seekToEnd() else {
            if scoped { url.stopAccessingSecurityScopedResource() }
            return nil
        }
        lastToken += 1
        lent[lastToken] = Lent(url: url, handle: handle, scoped: scoped)
        return (lastToken, Int(size))
    }

    private func giveBack(_ token: Int) {
        guard let file = lent.removeValue(forKey: token) else { return }
        try? file.handle.close()
        if file.scoped { file.url.stopAccessingSecurityScopedResource() }
        // iPadOS leaves a copy in the app for each file opened with it
        if Self.isCopy(file.url) { try? FileManager.default.removeItem(at: file.url) }
    }

    /// One of those copies, and not the file itself: from Files it is opened where it is.
    static func isCopy(_ url: URL) -> Bool {
        let inbox = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0].appendingPathComponent("Inbox", isDirectory: true)
        let path = url.resolvingSymlinksInPath().path
        return [FileManager.default.temporaryDirectory, inbox].contains { path.hasPrefix($0.resolvingSymlinksInPath().path + "/") }
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage, replyHandler: @escaping (Any?, String?) -> Void) {
        guard message.frameInfo.isMainFrame, let body = message.body as? [String: Any], let what = body["do"] as? String else { return replyHandler(nil, "message") }
        do {
            switch what {
            case "asset":
                guard let path = body["path"] as? String else { return replyHandler(nil, "message") }
                DispatchQueue.global(qos: .userInitiated).async {
                    let text = BundledSite.file(path)?.base64EncodedString()
                    DispatchQueue.main.async { replyHandler(text, text == nil ? "file" : nil) }
                }
            case "write": try write(body); replyHandler(true, nil)
            case "read":
                guard let token = body["token"] as? Int, let file = lent[token], let at = body["at"] as? Int, let size = body["size"] as? Int, at >= 0, size > 0 else { return replyHandler(nil, "file") }
                try file.handle.seek(toOffset: UInt64(at))
                replyHandler((try file.handle.read(upToCount: size) ?? Data()).base64EncodedString(), nil)
            case "close":
                if let token = body["token"] as? Int { giveBack(token) }
                replyHandler(true, nil)
            default: replyHandler(nil, "message")
            }
        } catch {
            replyHandler(nil, error.localizedDescription)
        }
    }

    private func write(_ body: [String: Any]) throws {
        guard let name = body["name"] as? String, let at = body["at"] as? Int,
              let text = body["data"] as? String, let data = Data(base64Encoded: text) else { throw CocoaError(.fileWriteUnknown) }
        if at == 0 {
            try? writing?.handle.close()
            let folder = Self.exports.appendingPathComponent(UUID().uuidString, isDirectory: true)
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            let url = folder.appendingPathComponent((name as NSString).lastPathComponent)
            try Data().write(to: url)
            writing = (url, try FileHandle(forWritingTo: url))
        }
        guard let file = writing, try file.handle.offset() == UInt64(at) else { throw CocoaError(.fileWriteUnknown) }
        do { try file.handle.write(contentsOf: data) } catch {  // no space left: nothing half written stays
            try? file.handle.close(); writing = nil
            try? FileManager.default.removeItem(at: file.url)
            throw error
        }
        if body["last"] as? Bool == true {
            try file.handle.close(); writing = nil
            share(file.url)
        }
    }
}
