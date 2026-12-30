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

    // MARK: the projects' folder in Files

    /// A handler with its own folder and settings, answering the page as "testFolder".
    private func folder(_ name: String) throws -> (ProjectFolder, URL, UserDefaults) {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("test-" + name + "-" + UUID().uuidString, isDirectory: true)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        let defaults = try XCTUnwrap(UserDefaults(suiteName: "test-" + UUID().uuidString))
        return (ProjectFolder(documents: root, defaults: defaults), root, defaults)
    }

    private func asPage(_ folder: ProjectFolder, _ body: String) async throws -> Any? {
        let content = controller.web.configuration.userContentController
        content.addScriptMessageHandler(folder, contentWorld: .page, name: "testFolder")
        defer { content.removeScriptMessageHandler(forName: "testFolder", contentWorld: .page) }
        return try await js("""
            const ask = m => webkit.messageHandlers.testFolder.postMessage(m);
            const put = (path, text, was) => ask({ do: "write", path, at: 0, data: btoa(text), last: true, was: was || null });
            const fails = async p => { try { await p; return "no"; } catch (e) { return String((e && e.message) || e); } };
            const list = async () => (await ask({ do: "list" })).map(f => f.path).sort();
            \(body)
            """)
    }

    func testFolderKeepsTheProjects() async throws {
        try await ready()
        let (folder, root, _) = try folder("own")
        let out = try await asPage(folder, """
            const a = await put("Film/Tema è.doodle", "uno");
            const l1 = await ask({ do: "list" });
            const same = l1[0].size === a[0] && l1[0].modified === a[1];
            const covered = await fails(put("Film/Tema è.doodle", "altro"));
            const b = await put("Film/Tema è.doodle", "due!", a);
            const old = await fails(put("Film/Tema è.doodle", "tre", a));
            await ask({ do: "move", path: "Film/Tema è.doodle", to: "Tema.doodle" });
            const l2 = await list();
            await put("Via.doodle", "x"); await ask({ do: "trash", path: "Via.doodle" });
            return [String(same), covered, String(b[0]), old, l2.join(), (await list()).join(),
              await fails(put("../fuori.doodle", "x")), await fails(put(".nascosto.doodle", "x")), await fails(put("altro.txt", "x"))];
            """) as? [String]
        XCTAssertEqual(out, ["true", "changed", "4", "changed", "Tema.doodle", "Tema.doodle", "path", "path", "path"])
        XCTAssertEqual(try String(contentsOf: root.appendingPathComponent("Tema.doodle"), encoding: .utf8), "due!")
        XCTAssertFalse(FileManager.default.fileExists(atPath: root.appendingPathComponent("Film").path), "the empty folder stays")
    }

    /// A chosen folder is found again by a new launch, and says so when it is gone.
    func testChosenFolderIsRemembered() async throws {
        try await ready()
        let (folder, _, defaults) = try folder("before")
        let chosen = FileManager.default.temporaryDirectory.appendingPathComponent("scelta-" + UUID().uuidString, isDirectory: true)
        try FileManager.default.createDirectory(at: chosen, withIntermediateDirectories: true)
        try Data("nota".utf8).write(to: chosen.appendingPathComponent("altro.txt"))
        try folder.choose(chosen)
        _ = try await asPage(folder, "return await put('Uno.doodle', 'x')")
        XCTAssertTrue(FileManager.default.fileExists(atPath: chosen.appendingPathComponent("Doodle Music/Uno.doodle").path))
        let next = ProjectFolder(documents: FileManager.default.temporaryDirectory, defaults: defaults)
        let found = try await asPage(next, "return (await list()).join()") as? String
        XCTAssertEqual(found, "Uno.doodle")
        try FileManager.default.removeItem(at: chosen)
        let gone = ProjectFolder(documents: FileManager.default.temporaryDirectory, defaults: defaults)
        let ok = try await asPage(gone, "return (await ask({ do: 'where' })).ok") as? Bool
        XCTAssertEqual(ok, false)
        let back = try await asPage(gone, "return (await ask({ do: 'own' })).kind") as? String
        XCTAssertEqual(back, "app")
    }

    func testSubfolder() throws {
        let base = FileManager.default.temporaryDirectory.appendingPathComponent("sub-" + UUID().uuidString, isDirectory: true)
        try FileManager.default.createDirectory(at: base, withIntermediateDirectories: true)
        XCTAssertEqual(ProjectFolder.subfolder(for: base), "")
        try Data().write(to: base.appendingPathComponent("foto.jpg"))
        XCTAssertEqual(ProjectFolder.subfolder(for: base), "Doodle Music")
        try Data().write(to: base.appendingPathComponent("Uno.doodle"))
        XCTAssertEqual(ProjectFolder.subfolder(for: base), "")
    }

    /// A project of the library becomes a file in Documents, which the Files app shows; a file
    /// opened where it is must not be deleted after reading, as the system's copies are.
    func testProjectsReachTheFilesApp() async throws {
        try await ready()
        XCTAssertEqual(Bundle.main.object(forInfoDictionaryKey: "UIFileSharingEnabled") as? Bool, true)
        XCTAssertEqual(Bundle.main.object(forInfoDictionaryKey: "LSSupportsOpeningDocumentsInPlace") as? Bool, true)
        let path = try await js("""
            await libReady; await openGallery(); await folderSync();
            const r = libNew(null); state.name = "Prova File"; save(); await folderSync(); await folderSync();
            return folderSt.files[r.id].path;
            """) as? String
        let documents = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
        let file = documents.appendingPathComponent(try XCTUnwrap(path))
        XCTAssertTrue(FileManager.default.fileExists(atPath: file.path))
        XCTAssertFalse(FileBridge.isCopy(file))
        XCTAssertTrue(FileBridge.isCopy(documents.appendingPathComponent("Inbox/x.doodle")))
        controller.open(file)
        let count = try await js("await new Promise(ok => setTimeout(ok, 3000)); return [[...lib.values()].filter(r => r.name === 'Prova File').length, String(galleryOpen()), state.name].join()") as? String
        XCTAssertEqual(count, "1,false,Prova File")
        XCTAssertTrue(FileManager.default.fileExists(atPath: file.path), "opening it deleted it")
    }
}
