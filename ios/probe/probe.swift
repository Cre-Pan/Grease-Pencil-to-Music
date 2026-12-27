import UIKit
import WebKit

final class Scheme: NSObject, WKURLSchemeHandler {
    func webView(_ w: WKWebView, start t: WKURLSchemeTask) {
        let d = Data(repeating: 7, count: 40000)
        t.didReceive(HTTPURLResponse(url: t.request.url!, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: ["Content-Type": "audio/mpeg", "Content-Length": "\(d.count)", "Access-Control-Allow-Origin": "*"])!)
        t.didReceive(d); t.didFinish()
    }
    func webView(_ w: WKWebView, stop t: WKURLSchemeTask) {}
}
final class Reply: NSObject, WKScriptMessageHandlerWithReply {
    func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage, replyHandler: @escaping (Any?, String?) -> Void) {
        replyHandler(Data(repeating: 7, count: 40000).base64EncodedString(), nil)
    }
}
@main final class App: UIResponder, UIApplicationDelegate, WKNavigationDelegate {
    var window: UIWindow?
    var web: WKWebView!
    var done: ((String) -> Void)?
    let live = URL(string: "https://cre-pan.github.io/Grease-Pencil-to-Music/app/")!
    func say(_ s: String) { print("PROBE " + s); fflush(stdout) }
    func application(_ a: UIApplication, didFinishLaunchingWithOptions o: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        let bound = Bundle.main.object(forInfoDictionaryKey: "WKAppBoundDomains") != nil
        let c = WKWebViewConfiguration()
        c.setURLSchemeHandler(Scheme(), forURLScheme: "app")
        c.limitsNavigationsToAppBoundDomains = bound
        c.userContentController.addScriptMessageHandler(Reply(), contentWorld: .page, name: "file")
        web = WKWebView(frame: UIScreen.main.bounds, configuration: c)
        web.navigationDelegate = self
        let w = UIWindow(frame: UIScreen.main.bounds); let vc = UIViewController(); vc.view = web
        w.rootViewController = vc; w.makeKeyAndVisible(); window = w
        Task { @MainActor in await self.run(bound) }
        return true
    }
    func webView(_ w: WKWebView, didFinish n: WKNavigation!) { let d = done; done = nil; d?("finish") }
    func webView(_ w: WKWebView, didFail n: WKNavigation!, withError e: Error) { let d = done; done = nil; d?("fail \(e)") }
    func webView(_ w: WKWebView, didFailProvisionalNavigation n: WKNavigation!, withError e: Error) { let d = done; done = nil; d?("failprov \(e)") }
    @MainActor func go(_ f: () -> Void) async -> String { await withCheckedContinuation { k in done = { k.resume(returning: $0) }; f() } }
    @MainActor func js(_ label: String, _ s: String) async {
        do { let r = try await web.callAsyncJavaScript(s, arguments: [:], in: nil, contentWorld: .page); say("\(label): \(r ?? "nil")") } catch { say("\(label): ERROR \(error)") }
    }
    @MainActor func checks(_ t: String) async {
        await js(t + " env", "return JSON.stringify({href: location.href, origin: self.origin, secure: isSecureContext, sw: 'serviceWorker' in navigator, ls: localStorage.getItem('probe'), projects: (localStorage.length), persist: await (navigator.storage && navigator.storage.persist ? navigator.storage.persist() : 'na'), hover: matchMedia('(pointer:fine)').matches})")
        await js(t + " app-fetch", "const t=performance.now(); try { const r = await fetch('app://local/samples/x.mp3'); const b = await r.arrayBuffer(); return 'OK ' + b.byteLength + ' ' + (performance.now()-t) + 'ms' } catch (e) { return 'BLOCKED ' + e }")
        await js(t + " reply", "const t=performance.now(); const s = await webkit.messageHandlers.file.postMessage('x'); return s.length + ' ' + (performance.now()-t) + 'ms'")
        await js(t + " net-fetch", "const t=performance.now(); try { const r = await fetch('samples/PIANO/61.mp3'); return r.status + ' ' + (await r.arrayBuffer()).byteLength + ' ' + (performance.now()-t) + 'ms' } catch (e) { return 'FAIL ' + e }")
        await js(t + " idb", "return await new Promise(ok => { const r = indexedDB.open('probe', 1); r.onupgradeneeded = () => r.result.createObjectStore('s'); r.onerror = () => ok('err'); r.onsuccess = () => { const s = r.result.transaction('s','readwrite').objectStore('s'); const g = s.get('k'); g.onsuccess = () => { s.put('\(t)', 'k'); ok('was ' + g.result) } } })")
        await js(t + " raf", "return await new Promise(ok => { let n = 0, t0; const f = t => { t0 ??= t; if (++n > 60) ok((60000/(t-t0)).toFixed(1)); else requestAnimationFrame(f) }; requestAnimationFrame(f) })")
        await js(t + " events", "return JSON.stringify({coal: 'getCoalescedEvents' in PointerEvent.prototype, pred: 'getPredictedEvents' in PointerEvent.prototype, raw: 'onpointerrawupdate' in window, off: typeof OffscreenCanvas, comp: typeof CompressionStream, ua: navigator.userAgent})")
    }
    @MainActor func run(_ bound: Bool) async {
        say("start bound=\(bound) iOS \(UIDevice.current.systemVersion)")
        var t0 = Date()
        say("live nav: " + (await go { web.load(URLRequest(url: live, cachePolicy: .reloadRevalidatingCacheData, timeoutInterval: 20)) }) + " \(Date().timeIntervalSince(t0))s")
        await js("mark", "localStorage.setItem('probe', 'set-on-live'); return 1")
        await checks("live")
        if bound {
            await js("sw ready", "if (!('serviceWorker' in navigator)) return 'none'; return await Promise.race([navigator.serviceWorker.ready.then(r => 'ready ' + (r.active && r.active.state)), new Promise(ok => setTimeout(() => ok('timeout'), 30000))])")
            await js("sw caches", "return JSON.stringify(await caches.keys())")
            t0 = Date()
            say("reload nav: " + (await go { web.load(URLRequest(url: live, cachePolicy: .reloadRevalidatingCacheData, timeoutInterval: 20)) }) + " \(Date().timeIntervalSince(t0))s")
            await js("sw controls", "return String(!!navigator.serviceWorker.controller)")
        }
        // the same address, the bytes from the app
        do {
            let (d, _) = try await URLSession.shared.data(from: live)
            t0 = Date()
            let r = HTTPURLResponse(url: live, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: ["Content-Type": "text/html; charset=utf-8"])!
            say("simulated nav: " + (await go { web.loadSimulatedRequest(URLRequest(url: live), response: r, responseData: d) }) + " \(Date().timeIntervalSince(t0))s bytes \(d.count)")
            await checks("sim")
        } catch { say("sim error \(error)") }
        say("END"); exit(0)
    }
}
