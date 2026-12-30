import AVFoundation
import UIKit
import WebKit

@main
final class AppDelegate: UIResponder, UIApplicationDelegate {
    func application(_ application: UIApplication, didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        Self.startAudioSession()
        return true
    }

    /// Sound even with the silent switch, like a music app. Called again when iPadOS resets its
    /// media services (the session's settings are lost then).
    static func startAudioSession() {
        try? AVAudioSession.sharedInstance().setCategory(.playback, mode: .default, options: [])
        try? AVAudioSession.sharedInstance().setActive(true)
    }

    func application(_ application: UIApplication, configurationForConnecting session: UISceneSession, options: UIScene.ConnectionOptions) -> UISceneConfiguration {
        let config = UISceneConfiguration(name: "Main", sessionRole: session.role)
        config.delegateClass = SceneDelegate.self
        return config
    }
}

/// The scene life cycle, which apps built with the iOS 26 SDK and later must adopt.
/// One window, resizable in iPadOS windowing; the web app lays itself out to any size.
final class SceneDelegate: UIResponder, UIWindowSceneDelegate {
    var window: UIWindow?

    func scene(_ scene: UIScene, willConnectTo session: UISceneSession, options connectionOptions: UIScene.ConnectionOptions) {
        guard let scene = scene as? UIWindowScene else { return }
        scene.sizeRestrictions?.minimumSize = CGSize(width: 500, height: 400)
        let window = UIWindow(windowScene: scene)
        let controller = WebViewController()
        window.rootViewController = controller
        window.makeKeyAndVisible()
        self.window = window
        // opened from a file (Files, Mail, AirDrop): the page takes it once it's ready
        for context in connectionOptions.urlContexts { controller.open(context.url) }
    }

    func scene(_ scene: UIScene, openURLContexts URLContexts: Set<UIOpenURLContext>) {
        guard let controller = window?.rootViewController as? WebViewController else { return }
        for context in URLContexts { controller.open(context.url) }
    }
}

/// The page reaches the bottom edge: no inset for the home indicator, which otherwise leaves a
/// band of empty space under the bottom bar. The other insets stay (the window controls when the
/// app is in a window).
final class FullScreenWebView: WKWebView {
    override var safeAreaInsets: UIEdgeInsets {
        var insets = super.safeAreaInsets
        insets.bottom = 0
        return insets
    }
    /// No system editing gestures on the page: a three-finger tap would bring up the Cut / Copy /
    /// Paste / Undo / Redo bar and three-finger swipes would undo and redo text, over the app's own
    /// three-finger gestures (the timelines' scale, the Tab pie).
    override var editingInteractionConfiguration: UIEditingInteractionConfiguration { .none }
}

/// WebKit's content view is the first responder that UIKit asks for its editing gestures, and it
/// answers .default (the three-finger bar). It is a private class, so its answer is replaced at run
/// time with the one above. If WebKit ever renames it, nothing happens and the bar comes back.
enum EditingGestures {
    static func turnOff() {
        let none: @convention(block) (AnyObject) -> Int = { _ in UIEditingInteractionConfiguration.none.rawValue }
        let sel = #selector(getter: UIResponder.editingInteractionConfiguration)
        for name in ["WKContentView", "WKApplicationStateTrackingView"] {
            guard let cls = NSClassFromString(name),
                  let method = class_getInstanceMethod(UIResponder.self, sel) else { continue }
            class_replaceMethod(cls, sel, imp_implementationWithBlock(none), method_getTypeEncoding(method))
        }
    }
}

/// The copy of the site inside the app (the "app" folder, docs/app).
enum BundledSite {
    static let root = Bundle.main.resourceURL!.appendingPathComponent("app", isDirectory: true)

    /// A file of the site, or nil when this app was built before it.
    static func file(_ path: String) -> Data? {
        let file = root.appendingPathComponent(path).standardizedFileURL
        guard file.path.hasPrefix(root.standardizedFileURL.path + "/") else { return nil }
        return try? Data(contentsOf: file)
    }
}

/// A transparent view over the web app's CTRL button. Touches on it stay in UIKit and never
/// reach WebKit, which on iPad lets no Pencil input through while a finger is down on the page:
/// here the finger holds CTRL and the Pencil still draws.
final class GripView: UIView {
    weak var web: WKWebView?
    private var finger: UITouch?

    override init(frame: CGRect) {
        super.init(frame: frame)
        backgroundColor = .clear
        isMultipleTouchEnabled = false
        isExclusiveTouch = false
    }
    required init?(coder: NSCoder) { fatalError() }

    private func call(_ js: String) { web?.evaluateJavaScript("window.__gp2mGrip && window.__gp2mGrip.\(js)", completionHandler: nil) }
    private func point(_ t: UITouch) -> CGPoint { t.location(in: web) }

    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent?) {
        guard finger == nil, let t = touches.first else { return }
        finger = t
        let p = point(t)
        call("start(\(p.x), \(p.y))")
    }
    override func touchesMoved(_ touches: Set<UITouch>, with event: UIEvent?) {
        guard let t = finger, touches.contains(t) else { return }
        let p = point(t)
        call("move(\(p.x), \(p.y))")
    }
    override func touchesEnded(_ touches: Set<UITouch>, with event: UIEvent?) {
        guard let t = finger, touches.contains(t) else { return }
        finger = nil
        call("end()")
    }
    override func touchesCancelled(_ touches: Set<UITouch>, with event: UIEvent?) {
        touchesEnded(touches, with: event)
    }
}

final class WebViewController: UIViewController, WKScriptMessageHandler, WKUIDelegate, WKNavigationDelegate, UIPencilInteractionDelegate {
    private(set) var web: WKWebView!
    /// The published web app: every new version reaches the app without reinstalling it.
    private let site = SitePage()
    private let files = FileBridge()
    private let folder = ProjectFolder()
    private let grip = GripView()
    private let midi = MidiBridge()
    /// The launch logo, as the launch screen shows it, until the page's own logo is in its place.
    private let cover = UIView()
    private(set) var pageReady = false
    private var pendingFiles: [URL] = []

    override var prefersStatusBarHidden: Bool { true }
    override var editingInteractionConfiguration: UIEditingInteractionConfiguration { .none }
    override var prefersHomeIndicatorAutoHidden: Bool { true }
    override var preferredScreenEdgesDeferringSystemGestures: UIRectEdge { .all }

    override func loadView() {
        let config = WKWebViewConfiguration()
        config.allowsInlineMediaPlayback = true
        config.mediaTypesRequiringUserActionForPlayback = []
        let content = WKUserContentController()
        content.add(self, name: "gripRect")
        content.add(self, name: "save")
        content.addScriptMessageHandler(files, contentWorld: .page, name: "file")
        content.addScriptMessageHandler(folder, contentWorld: .page, name: "folder")
        content.add(self, name: "midi")
        content.add(self, name: "pencil")
        content.add(self, name: "ready")
        content.add(self, name: "snap")
        content.add(self, name: "appIcon")
        content.addUserScript(WKUserScript(source: MidiBridge.shim, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        content.addUserScript(WKUserScript(source: Self.accessibilityScript(), injectionTime: .atDocumentStart, forMainFrameOnly: true))
        config.userContentController = content

        EditingGestures.turnOff()
        web = FullScreenWebView(frame: .zero, configuration: config)
        web.uiDelegate = self
        web.navigationDelegate = self
        web.allowsLinkPreview = false
        web.isOpaque = false
        web.backgroundColor = .black
        web.scrollView.isScrollEnabled = false
        web.scrollView.bounces = false
        web.scrollView.contentInsetAdjustmentBehavior = .never
        if #available(iOS 16.4, *) { web.isInspectable = true }  // Safari → Develop, to debug on the iPad

        let root = UIView()
        root.backgroundColor = .black
        web.translatesAutoresizingMaskIntoConstraints = false
        root.addSubview(web)
        NSLayoutConstraint.activate([
            web.leadingAnchor.constraint(equalTo: root.leadingAnchor),
            web.trailingAnchor.constraint(equalTo: root.trailingAnchor),
            web.topAnchor.constraint(equalTo: root.topAnchor),
            web.bottomAnchor.constraint(equalTo: root.bottomAnchor),
        ])
        grip.web = web
        midi.web = web
        files.share = { [weak self] url in self?.share(url) }
        folder.present = { [weak self] picker in self?.presentOnTop(picker) }
        folder.lend = { [weak self] url in self?.files.lend(url) }
        grip.frame = .zero
        root.addSubview(grip)

        let pencil = UIPencilInteraction()
        pencil.delegate = self
        root.addInteraction(pencil)

        // the same picture as the launch screen (LaunchLogo on LaunchBackground, 93 × 120 pt in the middle)
        cover.backgroundColor = UIColor(named: "LaunchBackground") ?? .black
        cover.translatesAutoresizingMaskIntoConstraints = false
        let logo = UIImageView(image: UIImage(named: "LaunchLogo"))
        logo.contentMode = .scaleAspectFit
        logo.translatesAutoresizingMaskIntoConstraints = false
        cover.addSubview(logo)
        root.addSubview(cover)
        NSLayoutConstraint.activate([
            cover.leadingAnchor.constraint(equalTo: root.leadingAnchor),
            cover.trailingAnchor.constraint(equalTo: root.trailingAnchor),
            cover.topAnchor.constraint(equalTo: root.topAnchor),
            cover.bottomAnchor.constraint(equalTo: root.bottomAnchor),
            logo.centerXAnchor.constraint(equalTo: cover.centerXAnchor),
            logo.centerYAnchor.constraint(equalTo: cover.centerYAnchor),
            logo.widthAnchor.constraint(equalToConstant: 93),
            logo.heightAnchor.constraint(equalToConstant: 120),
        ])
        view = root
    }

    /// The page shows its own launch logo (or, a page from before it, has simply loaded).
    private func showPage() {
        if !pageReady {
            pageReady = true
            let files = pendingFiles
            pendingFiles = []
            files.forEach(send)
            tellUpdate()
        }
        guard cover.superview != nil else { return }
        UIView.animate(withDuration: 0.12, animations: { self.cover.alpha = 0 }) { _ in self.cover.removeFromSuperview() }
    }

    // MARK: files opened with the app

    func open(_ url: URL) {
        if pageReady { send(url) } else { pendingFiles.append(url) }
    }

    /// The page reads the file in pieces (FileBridge): a video is not held whole in memory, twice.
    private func send(_ url: URL) {
        guard let (token, size) = files.lend(url),
              // its name and where it is: a file of the projects' folder opens that project, not a copy
              let name = (try? JSONSerialization.data(withJSONObject: [url.lastPathComponent, url.path])).flatMap({ String(data: $0, encoding: .utf8) }) else { return }
        web.evaluateJavaScript("window.__gp2mOpenPieces && window.__gp2mOpenPieces(\(name)[0], \(token), \(size), \(name)[1])", completionHandler: nil)
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        loadPage()
        for name in [UIAccessibility.reduceTransparencyStatusDidChangeNotification, UIAccessibility.darkerSystemColorsStatusDidChangeNotification] {
            NotificationCenter.default.addObserver(forName: name, object: nil, queue: .main) { [weak self] _ in
                self?.web.evaluateJavaScript(Self.accessibilityScript(), completionHandler: nil)
            }
        }
        watchAudioSession()
        NotificationCenter.default.addObserver(forName: UIApplication.didBecomeActiveNotification, object: nil, queue: .main) { [weak self] _ in
            self?.lookForUpdate()
        }
        NotificationCenter.default.addObserver(forName: UIApplication.didEnterBackgroundNotification, object: nil, queue: .main) { [weak self] _ in
            self?.keepFiles()
        }
    }

    /// Leaving the app: a little more time, for the page to write the open composition in its file.
    /// Not enough for it all? The rest is written the next time the app opens.
    private func keepFiles() {
        var task = UIBackgroundTaskIdentifier.invalid
        let end = { if task != .invalid { UIApplication.shared.endBackgroundTask(task); task = .invalid } }
        task = UIApplication.shared.beginBackgroundTask(withName: "projects", expirationHandler: end)
        guard task != .invalid else { return }
        web.callAsyncJavaScript("if (window.__gp2mFolder) await window.__gp2mFolder.flush(); return 1", arguments: [:], in: nil, in: .page) { _ in end() }
    }

    /// The newest page on the iPad, under the site's address.
    private func loadPage() {
        pageReady = false
        grip.frame = .zero
        let page = site.newest()
        let answer = HTTPURLResponse(url: SitePage.live, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: ["Content-Type": "text/html; charset=utf-8"])!
        web.loadSimulatedRequest(URLRequest(url: SitePage.live), response: answer, responseData: page)
    }

    /// A newer version on the site: the page says so ("Nuova versione pronta", Aggiorna).
    private func lookForUpdate() {
        site.refresh { [weak self] in self?.updateWaiting = true; self?.tellUpdate() }
    }
    private var updateWaiting = false
    private func tellUpdate() {
        guard updateWaiting, pageReady else { return }
        updateWaiting = false
        web.evaluateJavaScript("window.__gp2mUpdate && window.__gp2mUpdate()", completionHandler: nil)
    }

    // MARK: sound and memory

    /// What iPadOS does to the sound, told to the page (window.__gp2mAudio), which wakes its
    /// AudioContext or makes a new one: after a call, Siri or an alarm WebKit often leaves it
    /// "interrupted" and the app stays silent until it is closed.
    private func watchAudioSession() {
        let center = NotificationCenter.default
        let session = AVAudioSession.sharedInstance()
        center.addObserver(forName: AVAudioSession.interruptionNotification, object: session, queue: .main) { [weak self] note in
            guard let raw = note.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt,
                  AVAudioSession.InterruptionType(rawValue: raw) == .ended else { return }
            self?.wakeAudio("interruzione")
        }
        center.addObserver(forName: AVAudioSession.routeChangeNotification, object: session, queue: .main) { [weak self] note in
            // headphones or a speaker came out: the sound moves to the iPad's own speakers
            guard let raw = note.userInfo?[AVAudioSessionRouteChangeReasonKey] as? UInt,
                  let reason = AVAudioSession.RouteChangeReason(rawValue: raw),
                  reason == .oldDeviceUnavailable || reason == .newDeviceAvailable else { return }
            self?.wakeAudio("uscita audio")
        }
        center.addObserver(forName: AVAudioSession.mediaServicesWereResetNotification, object: session, queue: .main) { [weak self] _ in
            AppDelegate.startAudioSession()
            self?.web.evaluateJavaScript("window.__gp2mAudio && window.__gp2mAudio.reset()", completionHandler: nil)
        }
        center.addObserver(forName: UIApplication.didBecomeActiveNotification, object: nil, queue: .main) { [weak self] _ in
            self?.wakeAudio("ritorno")
        }
        center.addObserver(forName: UIApplication.didReceiveMemoryWarningNotification, object: nil, queue: .main) { [weak self] _ in
            self?.web.evaluateJavaScript("window.__gp2mAudio && window.__gp2mAudio.memory()", completionHandler: nil)
        }
    }

    private func wakeAudio(_ why: String) {
        try? AVAudioSession.sharedInstance().setActive(true)
        web.evaluateJavaScript("window.__gp2mAudio && window.__gp2mAudio.wake('\(why)')", completionHandler: nil)
    }

    /// iPadOS closed the page's process (memory, or a WebKit crash): the screen would stay blank.
    /// The page is loaded again; it saves at every change, so the composition comes back as it was.
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        loadPage()
    }

    /// Settings › Accessibility › Reduce Transparency and Increase Contrast, for the page's Liquid Glass
    /// (WebKit does not report prefers-reduced-transparency): classes on <html> that the CSS reads.
    static func accessibilityScript() -> String {
        let glass = UIAccessibility.isReduceTransparencyEnabled, contrast = UIAccessibility.isDarkerSystemColorsEnabled
        return "(function () { var f = function () { var d = document.documentElement; if (!d) return; d.classList.toggle('reduce-glass', \(glass)); d.classList.toggle('more-contrast', \(contrast)); }; f(); document.addEventListener('DOMContentLoaded', f); })();"
    }

    // A page from before the launch logo never says it's ready: shown a moment after it loads.
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { [weak self] in self?.showPage() }
    }
    // Links to other sites open in Safari, not in place of the app. A page that reloads itself is
    // given the newest copy on the iPad: asked to the network, offline it would stay blank.
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if let url = action.request.url, action.navigationType == .linkActivated,
           url.host != SitePage.live.host || !url.path.hasPrefix(SitePage.live.path) {
            UIApplication.shared.open(url); decisionHandler(.cancel); return
        }
        if action.navigationType == .reload, action.targetFrame?.isMainFrame == true {
            decisionHandler(.cancel); DispatchQueue.main.async { self.loadPage() }; return
        }
        decisionHandler(.allow)
    }

    // MARK: messages from the page

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        switch message.name {
        case "gripRect":
            guard let r = message.body as? [Double], r.count == 4 else { return }
            // a little larger than the button, as a finger is
            grip.frame = r[2] > 0 ? CGRect(x: r[0], y: r[1], width: r[2], height: r[3]).insetBy(dx: -8, dy: -8) : .zero
        case "midi":
            midi.start()
        case "pencil":
            // Preferenze › Pennello e Pencil: how long a squeeze is held before the Tab pie opens
            if let body = message.body as? [String: Any], let hold = body["squeezeHold"] as? Double, hold.isFinite {
                UserDefaults.standard.set(min(1, max(0.2, hold)), forKey: Self.squeezeHoldKey)
            }
        case "ready":
            showPage()
        case "snap":
            // the screen as it is: the cover of the composition in the library
            let config = WKSnapshotConfiguration()
            config.snapshotWidth = NSNumber(value: (message.body as? [String: Any])?["width"] as? Double ?? 640)
            config.afterScreenUpdates = false
            web.takeSnapshot(with: config) { [weak self] image, _ in
                guard let self = self else { return }
                let url = image?.jpegData(compressionQuality: 0.78).map { "data:image/jpeg;base64," + $0.base64EncodedString() } ?? ""
                self.web.evaluateJavaScript("window.__gp2mSnap && window.__gp2mSnap(\"\(url)\")", completionHandler: nil)
            }
        case "appIcon":
            // Preferenze › Interfaccia › Icona dell'app: the icons are in the app (iPadOS takes no other)
            guard UIApplication.shared.supportsAlternateIcons, let choice = message.body as? String else { return }
            let name: String? = choice == "black" ? "AppIcon-Black" : nil
            if UIApplication.shared.alternateIconName != name { UIApplication.shared.setAlternateIconName(name, completionHandler: nil) }
        case "save":
            guard let body = message.body as? [String: Any], let name = body["name"] as? String,
                  let b64 = body["data"] as? String, let data = Data(base64Encoded: b64) else { return }
            let url = FileManager.default.temporaryDirectory.appendingPathComponent((name as NSString).lastPathComponent)
            guard (try? data.write(to: url)) != nil else { return }
            share(url)
        default: break
        }
    }

    /// Over whatever is already open. UIKit ignores a second presentation from the same controller:
    /// an alert of the page asked while the share sheet is open would never be answered, and WebKit
    /// closes the app when that happens.
    private func presentOnTop(_ controller: UIViewController) {
        var top: UIViewController = self
        while let next = top.presentedViewController, !next.isBeingDismissed { top = next }
        controller.popoverPresentationController?.sourceView = top.view
        top.present(controller, animated: true)
    }

    /// The share sheet for an exported file, deleted once it has been saved or sent.
    private func share(_ url: URL) {
        let sheet = UIActivityViewController(activityItems: [url], applicationActivities: nil)
        sheet.popoverPresentationController?.sourceRect = CGRect(x: view.bounds.midX, y: 60, width: 1, height: 1)
        sheet.completionWithItemsHandler = { activity, done, _, _ in
            // nil activity: closed without choosing; otherwise only a finished one lets the file go
            if done || activity == nil { try? FileManager.default.removeItem(at: url) }
        }
        presentOnTop(sheet)
    }

    // MARK: Apple Pencil
    // Squeeze (Pro): a quick one plays or pauses; held (0.42 s, or as Preferenze › Pennello e Pencil
    // says), the Tab pie opens under the Pencil with a buzz in the Pencil, the hovering Pencil aims
    // and letting go picks; let go with nothing aimed, the pie closes (the page decides).
    // Double tap (2nd gen, Pro): the tool, as Settings › Apple Pencil says (eraser, or the tool before).
    // Triple tap: Shift+A, the Add menu of the desk under the Pencil.
    // The page answers through window.__gp2mPencil; a page from before it falls back to __gp2mGrip.

    private static let squeezeHoldKey = "squeezeHold"
    private static var squeezeHold: TimeInterval {
        let v = UserDefaults.standard.double(forKey: squeezeHoldKey)
        return v > 0 ? v : 0.42
    }
    private static let tapWindow: TimeInterval = 0.45
    private var squeezeTimer: Timer?
    private var squeezeLong = false
    private var tapTimer: Timer?
    private var taps = 0
    private var lastTapAt: TimeInterval = 0
    private var pencilHaptics: AnyObject?  // UICanvasFeedbackGenerator, iOS 17.5

    private func pencil(_ call: String, fallback: String? = nil) {
        let alt = fallback.map { "window.__gp2mGrip && window.__gp2mGrip.\($0)()" } ?? "0"
        web.evaluateJavaScript("window.__gp2mPencil ? window.__gp2mPencil.\(call) : (\(alt))", completionHandler: nil)
    }

    private static func js(_ p: CGPoint?) -> String {
        guard let p = p else { return "null, null" }
        return "\(Double(p.x)), \(Double(p.y))"
    }

    private func buzz(at p: CGPoint?) {
        if #available(iOS 17.5, *) {
            let g = (pencilHaptics as? UICanvasFeedbackGenerator) ?? UICanvasFeedbackGenerator(view: view)
            pencilHaptics = g
            g.alignmentOccurred(at: p ?? CGPoint(x: view.bounds.midX, y: view.bounds.midY))
        }
    }

    /// Settings › Apple Pencil › Double tap: back to the tool before, or the eraser (the default).
    private var tapMode: String {
        UIPencilInteraction.preferredTapAction == .switchPrevious ? "previous" : "eraser"
    }

    private func pencilTapped(at p: CGPoint?) {
        let now = ProcessInfo.processInfo.systemUptime
        if now - lastTapAt < 0.08 { return }  // the same tap told twice (old and new delegate calls)
        lastTapAt = now
        taps += 1
        tapTimer?.invalidate()
        if taps >= 2 {  // a tap again right after: the triple tap
            taps = 0
            pencil("add(\(Self.js(p)))")
            return
        }
        let mode = tapMode
        tapTimer = Timer.scheduledTimer(withTimeInterval: Self.tapWindow, repeats: false) { [weak self] _ in
            guard let self = self else { return }
            self.taps = 0
            self.pencil("swap('\(mode)')", fallback: "toggle")
        }
    }

    func pencilInteractionDidTap(_ interaction: UIPencilInteraction) { pencilTapped(at: nil) }

    @available(iOS 17.5, *)
    func pencilInteraction(_ interaction: UIPencilInteraction, didReceiveTap tap: UIPencilInteraction.Tap) {
        pencilTapped(at: tap.hoverPose?.location)
    }

    @available(iOS 17.5, *)
    func pencilInteraction(_ interaction: UIPencilInteraction, didReceiveSqueeze squeeze: UIPencilInteraction.Squeeze) {
        let p = squeeze.hoverPose?.location
        switch squeeze.phase {
        case .began:
            squeezeLong = false
            squeezeTimer?.invalidate()
            if #available(iOS 17.5, *) { (pencilHaptics as? UICanvasFeedbackGenerator)?.prepare() }
            squeezeTimer = Timer.scheduledTimer(withTimeInterval: Self.squeezeHold, repeats: false) { [weak self] _ in
                guard let self = self else { return }
                self.squeezeLong = true
                self.buzz(at: p)
                self.pencil("pie(\(Self.js(p)))")
            }
        case .changed:
            if squeezeLong, let p = p { pencil("aim(\(Self.js(p)))") }
        case .ended:
            squeezeTimer?.invalidate()
            if squeezeLong {
                if let p = p { pencil("aim(\(Self.js(p)))") }
                pencil("release()")
            } else {
                pencil("playPause()", fallback: "playPause")
            }
            squeezeLong = false
        case .cancelled:
            squeezeTimer?.invalidate()
            if squeezeLong { pencil("cancel && window.__gp2mPencil.cancel()") }
            squeezeLong = false
        @unknown default:
            break
        }
    }

    // MARK: alert / confirm / prompt from the page

    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        let a = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        a.addAction(UIAlertAction(title: "OK", style: .default) { _ in completionHandler() })
        presentOnTop(a)
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        let a = UIAlertController(title: nil, message: message, preferredStyle: .alert)
        a.addAction(UIAlertAction(title: "Annulla", style: .cancel) { _ in completionHandler(false) })
        a.addAction(UIAlertAction(title: "OK", style: .default) { _ in completionHandler(true) })
        presentOnTop(a)
    }

    func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String, defaultText: String?, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (String?) -> Void) {
        let a = UIAlertController(title: nil, message: prompt, preferredStyle: .alert)
        a.addTextField { $0.text = defaultText }
        a.addAction(UIAlertAction(title: "Annulla", style: .cancel) { _ in completionHandler(nil) })
        a.addAction(UIAlertAction(title: "OK", style: .default) { _ in completionHandler(a.textFields?.first?.text) })
        presentOnTop(a)
    }

    // Camera and microphone (voice, video): granted once the system asked.
    @available(iOS 15.0, *)
    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(.grant)
    }
}
