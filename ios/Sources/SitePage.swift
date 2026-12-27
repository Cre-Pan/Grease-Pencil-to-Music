import Foundation

/// The page the app shows. It opens from the iPad, at once and with no network, always under the
/// site's own address, so the compositions (WebKit keeps them by address) are the same online and
/// offline. The site is asked in the background: a new version is kept for the next launch, and the
/// page offers it (window.__gp2mUpdate).
///
/// Two copies: the one in the app, as old as the .ipa, and the last one downloaded. The newest
/// opens: an older page would not know the nodes of a composition saved by a newer one.
final class SitePage {
    static let live = URL(string: "https://cre-pan.github.io/Grease-Pencil-to-Music/app/")!

    private struct Stamp: Codable {
        var etag: String?
        var modified: Date
    }
    private let folder: URL
    private var pageFile: URL { folder.appendingPathComponent("index.html") }
    private var stampFile: URL { folder.appendingPathComponent("stamp.json") }
    private let session: URLSession = {
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 30
        return URLSession(configuration: config)
    }()
    private var asked = Date.distantPast
    private var asking = false
    /// What the web view was last given.
    private(set) var shown = Data()

    init() {
        let support = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        folder = support.appendingPathComponent("site", isDirectory: true)
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    }

    /// When the site in the app was committed (Info.plist, written by the build).
    private static let bundledDate: Date = {
        let text = Bundle.main.object(forInfoDictionaryKey: "SiteDate") as? String ?? ""
        return Date(timeIntervalSince1970: TimeInterval(text) ?? 0)
    }()

    private var stamp: Stamp? {
        (try? Data(contentsOf: stampFile)).flatMap { try? JSONDecoder().decode(Stamp.self, from: $0) }
    }

    /// The newest page on the iPad.
    func newest() -> Data {
        if let stamp = stamp, stamp.modified >= Self.bundledDate, let page = try? Data(contentsOf: pageFile), Self.whole(page) {
            shown = page
        } else {
            shown = (try? Data(contentsOf: BundledSite.root.appendingPathComponent("index.html"))) ?? Data()
        }
        return shown
    }

    /// A download cut short is not a page.
    private static func whole(_ page: Data) -> Bool {
        page.count > 100_000 && page.suffix(64).range(of: Data("</html>".utf8)) != nil
    }

    /// Asks the site for a newer page, at most every ten minutes; `found` runs on the main queue
    /// when one that is not on the screen has been kept.
    func refresh(found: @escaping () -> Void) {
        guard !asking, Date().timeIntervalSince(asked) > 600 else { return }
        asking = true
        var request = URLRequest(url: Self.live, cachePolicy: .reloadIgnoringLocalCacheData)
        if let etag = stamp?.etag, FileManager.default.fileExists(atPath: pageFile.path) {
            request.setValue(etag, forHTTPHeaderField: "If-None-Match")
        }
        session.dataTask(with: request) { [weak self] data, response, _ in
            DispatchQueue.main.async {
                guard let self = self else { return }
                self.asking = false
                guard let http = response as? HTTPURLResponse else { return }  // no network: asked again when the app comes back
                self.asked = Date()
                guard http.statusCode == 200, let data = data, Self.whole(data) else { return }
                let modified = http.value(forHTTPHeaderField: "Last-Modified").flatMap(Self.httpDate) ?? Date()
                let stamp = Stamp(etag: http.value(forHTTPHeaderField: "ETag"), modified: modified)
                guard modified >= Self.bundledDate, let json = try? JSONEncoder().encode(stamp) else { return }
                // the stamp goes last: without it the page is not used
                try? FileManager.default.removeItem(at: self.stampFile)
                guard (try? data.write(to: self.pageFile, options: .atomic)) != nil,
                      (try? json.write(to: self.stampFile, options: .atomic)) != nil else { return }
                if data != self.shown { found() }
            }
        }.resume()
    }

    private static func httpDate(_ text: String) -> Date? {
        let format = DateFormatter()
        format.locale = Locale(identifier: "en_US_POSIX")
        format.timeZone = TimeZone(identifier: "GMT")
        format.dateFormat = "EEE, dd MMM yyyy HH:mm:ss zzz"
        return format.date(from: text)
    }
}
