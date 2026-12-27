import WebKit
import XCTest
@testable import DoodleMusic

/// The app as it opens on the simulator, with the site it carries.
@MainActor
final class AppTests: XCTestCase {
    private var controller: WebViewController {
        let scene = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first!
        return scene.windows.compactMap { $0.rootViewController as? WebViewController }.first!
    }

    private func ready() async throws {
        for _ in 0..<300 where !controller.pageReady { try await Task.sleep(nanoseconds: 100_000_000) }
        XCTAssertTrue(controller.pageReady, "the page did not open")
    }

    private func js(_ body: String) async throws -> Any? {
        try await controller.web.callAsyncJavaScript(body, arguments: [:], in: nil, contentWorld: .page)
    }

    func testOpensUnderTheSiteAddress() async throws {
        try await ready()
        let origin = try await js("return location.origin") as? String
        XCTAssertEqual(origin, "https://cre-pan.github.io")
        let library = try await js("await libReady; return libOK") as? Bool
        XCTAssertEqual(library, true, "the library of compositions does not open")
    }

    /// Instruments, rooms, the Voce and the export's scripts with the network cut off.
    func testSoundsComeFromTheApp() async throws {
        try await ready()
        let sizes = try await js("""
            const real = window.fetch; window.fetch = () => Promise.reject(new Error("no network"));
            try {
              const out = [];
              for (const f of ["samples/PIANO/61.mp3", "rooms/church.mp3", "chimera/chimera.wasm", "chimera/cmudict.txt.gz"]) out.push((await fetchSample(f)).byteLength);
              await loadLame(); await loadMediabunny();
              return out;
            } finally { window.fetch = real; }
            """) as? [Int] ?? []
        XCTAssertEqual(sizes.count, 4)
        XCTAssertTrue(sizes.allSatisfy { $0 > 1000 }, "\(sizes)")
    }

    func testAssetsStayInsideTheSite() {
        XCTAssertNotNil(BundledSite.file("index.html"))
        XCTAssertNil(BundledSite.file("../Info.plist"))
    }

    /// The page that reloads itself gets the copy on the iPad, and finds what it saved.
    func testReloadKeepsTheData() async throws {
        try await ready()
        _ = try await js("localStorage.setItem('test-reload', 'kept'); window.beforeReload = true; setTimeout(() => location.reload(), 50); return 1")
        try await Task.sleep(nanoseconds: 1_500_000_000)
        try await ready()
        let fresh = try await js("return window.beforeReload === undefined && localStorage.getItem('test-reload') === 'kept'") as? Bool
        XCTAssertEqual(fresh, true)
    }

    /// A file opened with the app reaches the page whole, piece by piece.
    func testReadsAFileInPieces() async throws {
        try await ready()
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("prova.bin")
        let bytes = Data((0..<7_000_001).map { UInt8(truncatingIfNeeded: $0 &* 31) })
        try bytes.write(to: url)
        let bridge = FileBridge()
        let (token, size) = try XCTUnwrap(bridge.lend(url))
        XCTAssertEqual(size, bytes.count)
        controller.web.configuration.userContentController.addScriptMessageHandler(bridge, contentWorld: .page, name: "testFile")
        defer { controller.web.configuration.userContentController.removeScriptMessageHandler(forName: "testFile", contentWorld: .page) }
        let read = try await js("""
            let n = 0, sum = 0;
            for (let at = 0; at < \(size); at += NATIVE_PIECE) {
              const b = new Uint8Array(fromBase64(await webkit.messageHandlers.testFile.postMessage({ do: "read", token: \(token), at, size: NATIVE_PIECE })));
              n += b.length; for (const v of b) sum += v;
            }
            await webkit.messageHandlers.testFile.postMessage({ do: "close", token: \(token) });
            return [n, sum];
            """) as? [Int]
        XCTAssertEqual(read, [bytes.count, bytes.reduce(0) { $0 + Int($1) }])
        XCTAssertFalse(FileManager.default.fileExists(atPath: url.path), "the copy is not cleared")
    }

    /// An export in several pieces is the same file on the other side.
    func testWritesAFileInPieces() async throws {
        try await ready()
        let bridge = FileBridge()
        var shared: Data?
        bridge.share = { shared = try? Data(contentsOf: $0) }
        controller.web.configuration.userContentController.addScriptMessageHandler(bridge, contentWorld: .page, name: "testFile")
        defer { controller.web.configuration.userContentController.removeScriptMessageHandler(forName: "testFile", contentWorld: .page) }
        _ = try await js("""
            const all = new Uint8Array(7000001); for (let i = 0; i < all.length; i++) all[i] = i * 7;
            const blob = new Blob([all]);
            for (let at = 0; at < blob.size; at += NATIVE_PIECE) {
              const end = Math.min(blob.size, at + NATIVE_PIECE);
              await webkit.messageHandlers.testFile.postMessage({ do: "write", name: "../prova.bin", at, data: await blobBase64(blob.slice(at, end)), last: end === blob.size });
            }
            return 1;
            """)
        XCTAssertEqual(shared, Data((0..<7_000_001).map { UInt8(truncatingIfNeeded: $0 &* 7) }))
    }
}
