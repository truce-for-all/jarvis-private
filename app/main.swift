// Jarvis Private: the window, menu bar icon, shortcut and microphone permission.
// The very first thing it does is ask macOS to block all networking for itself and everything it starts.
import AppKit
import AVFoundation
import Carbon.HIToolbox
import CoreAudio
import WebKit

@_silgen_name("sandbox_init") func sandbox_init(_ profile: UnsafePointer<CChar>, _ flags: UInt64, _ err: UnsafeMutablePointer<UnsafeMutablePointer<CChar>?>) -> Int32

let home = NSHomeDirectory()
let support = ProcessInfo.processInfo.environment["JARVIS_HOME"] ?? home + "/Library/Application Support/Jarvis Private"
let assets = ProcessInfo.processInfo.environment["JARVIS_ASSETS"] ?? home + "/Library/Application Support/Jarvis Private"

func blockNetwork() -> Bool {
    let secret = [".ssh", ".aws", ".gnupg", ".config/gh", "Library/Keychains", "Library/Messages", "Library/Mail", "Library/Safari", "Library/Cookies", "Library/Application Support/Google", "Library/Application Support/Firefox"]
        .map { "(subpath \"\(home)/\($0)\")" }.joined(separator: " ")
    let profile = """
    (version 1)
    (allow default)
    (deny network*)
    (allow network-bind (literal "\(support)/run/llm.sock"))
    (allow network-inbound (literal "\(support)/run/llm.sock"))
    (allow network-outbound (literal "\(support)/run/llm.sock"))
    (deny file-read-data \(secret))
    (deny file-write* \(secret))
    """
    var err: UnsafeMutablePointer<CChar>?
    let r = sandbox_init(profile, 0, &err)
    if r != 0, let e = err { NSLog("network block failed: %@", String(cString: e)) }
    return r == 0
}

func networkIsBlocked() -> Bool {               // asks for a way out without sending anything
    let s = socket(AF_INET, SOCK_DGRAM, 0); defer { close(s) }
    var a = sockaddr_in(); a.sin_len = UInt8(MemoryLayout<sockaddr_in>.size); a.sin_family = sa_family_t(AF_INET); a.sin_port = UInt16(53).bigEndian; a.sin_addr.s_addr = inet_addr("1.1.1.1")
    let r = withUnsafePointer(to: &a) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { connect(s, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) } }
    return r != 0 && errno == EPERM
}

let blockApplied = blockNetwork()

final class Files: NSObject, WKURLSchemeHandler {       // the window's own pages come from inside the app, not a web server
    func webView(_ w: WKWebView, start t: WKURLSchemeTask) {
        let name = (t.request.url!.lastPathComponent as NSString).lastPathComponent
        let kinds = ["html": "text/html", "js": "text/javascript", "css": "text/css"]
        guard let kind = kinds[(name as NSString).pathExtension], let d = FileManager.default.contents(atPath: Bundle.main.resourcePath! + "/ui/" + name) else { t.didFailWithError(URLError(.fileDoesNotExist)); return }
        t.didReceive(HTTPURLResponse(url: t.request.url!, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: ["Content-Type": kind + "; charset=utf-8"])!)
        t.didReceive(d); t.didFinish()
    }
    func webView(_ w: WKWebView, stop t: WKURLSchemeTask) {}
}

final class App: NSObject, NSApplicationDelegate, WKScriptMessageHandler, WKNavigationDelegate, NSWindowDelegate, NSMenuDelegate {
    var window: NSWindow!, web: WKWebView!, item: NSStatusItem!, engine: Process?, toEngine: FileHandle?, buffer = Data(), quitting = false, restarts = 0, loaded = false, waiting: [String] = [], hotkey = false, muted = false, last: [String: String] = [:]
    var awake: NSObjectProtocol?
    let writes = DispatchQueue(label: "engine.write")

    func applicationDidFinishLaunching(_ n: Notification) {
        signal(SIGPIPE, SIG_IGN)
        // Keep listening at full attention with the window closed; the Mac may still go to sleep as usual.
        awake = ProcessInfo.processInfo.beginActivity(options: [.userInitiatedAllowingIdleSystemSleep, .latencyCritical], reason: "Listening for Hey Jarvis")
        let c = WKWebViewConfiguration()
        c.setURLSchemeHandler(Files(), forURLScheme: "jarvis"); c.userContentController.add(self, name: "jarvis"); c.websiteDataStore = .nonPersistent()
        web = WKWebView(frame: .zero, configuration: c); web.navigationDelegate = self; web.setValue(false, forKey: "drawsBackground")
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1080, height: 760), styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView], backing: .buffered, defer: false)
        window.title = "Jarvis Private"; window.titlebarAppearsTransparent = true; window.titleVisibility = .hidden; window.isReleasedWhenClosed = false; window.minSize = NSSize(width: 760, height: 560)
        window.backgroundColor = NSColor(red: 0.09, green: 0.094, blue: 0.102, alpha: 1); window.contentView = web; window.delegate = self; window.center(); window.setFrameAutosaveName("main")
        WKContentRuleListStore.default().compileContentRuleList(forIdentifier: "none", encodedContentRuleList: "[{\"trigger\":{\"url-filter\":\"^https?:\"},\"action\":{\"type\":\"block\"}},{\"trigger\":{\"url-filter\":\"^wss?:\"},\"action\":{\"type\":\"block\"}},{\"trigger\":{\"url-filter\":\"^ftp:\"},\"action\":{\"type\":\"block\"}}]") { r, e in
            if let e = e { NSLog("web filter failed: %@", e.localizedDescription) }
            if let r = r { self.web.configuration.userContentController.add(r) }
            self.web.load(URLRequest(url: URL(string: "jarvis://app/index.html")!))
        }
        menus(); statusItem(); hotKey(); startEngine(); watchDevices()
        if ProcessInfo.processInfo.environment["JARVIS_HIDDEN"] == nil { show() }
        #if TESTHOOK
        DispatchQueue.main.asyncAfter(deadline: .now() + 7) { self.toWeb("(go('settings'),{ev:'x'})"); DispatchQueue.main.asyncAfter(deadline: .now() + 1) { self.web.evaluateJavaScript("document.body.innerText + ' | fetch:' + window.t") { r, e in print("TEXT", r ?? e as Any); self.web.takeSnapshot(with: nil) { i, _ in try? NSBitmapImageRep(data: i!.tiffRepresentation!)!.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: ProcessInfo.processInfo.environment["SHOT"]!)); NSApp.terminate(nil) } } } }
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) { self.web.evaluateJavaScript("window.t='';for(const u of ['https://example.com/x','http://127.0.0.1:8931/']){fetch(u,{mode:'no-cors'}).then(()=>t+=' OPEN '+u,()=>t+=' shut');const i=new Image();i.onload=()=>t+=' OPENIMG';i.src=u}location.href='https://example.com';1", completionHandler: nil) }
        return
        #else
        let status = AVCaptureDevice.authorizationStatus(for: .audio)
        if status == .authorized { send(["cmd": "mic_ok", "ok": true]) }
        else { send(["cmd": "mic_ok", "ok": false]); AVCaptureDevice.requestAccess(for: .audio) { ok in DispatchQueue.main.async { self.send(["cmd": "mic_ok", "ok": ok]) } } }
        #endif
    }

    // ---- engine
    func startEngine() {
        let p = Process(), i = Pipe(), o = Pipe()
        p.executableURL = URL(fileURLWithPath: assets + "/runtime/python/bin/python3.12")
        p.arguments = ["-I", "-B", Bundle.main.resourcePath! + "/engine/start.py"]
        p.standardInput = i; p.standardOutput = o
        let log = support + "/run/engine.log"; try? FileManager.default.createDirectory(atPath: support + "/run", withIntermediateDirectories: true)
        FileManager.default.createFile(atPath: log, contents: nil); p.standardError = FileHandle(forWritingAtPath: log)
        p.currentDirectoryURL = URL(fileURLWithPath: support)
        o.fileHandleForReading.readabilityHandler = { h in let d = h.availableData; if d.isEmpty { h.readabilityHandler = nil } else { DispatchQueue.main.async { self.receive(d) } } }
        p.terminationHandler = { _ in DispatchQueue.main.async { self.engineStopped() } }
        do { try p.run(); engine = p; toEngine = i.fileHandleForWriting } catch { alert("Jarvis couldn't start its engine.", error.localizedDescription) }
    }
    func engineStopped() {
        guard !quitting else { return }
        restarts += 1
        if restarts > 3 { alert("Jarvis keeps stopping.", "Quit it and open it again. If it still happens, the details are in \(support)/run/engine.log"); return }
        buffer = Data(); startEngine(); send(["cmd": "mic_ok", "ok": AVCaptureDevice.authorizationStatus(for: .audio) == .authorized])
        toWeb("{\"ev\":\"stopped\"}"); DispatchQueue.main.asyncAfter(deadline: .now() + 1) { self.web.reload() }
    }
    func send(_ m: [String: Any]) { if let d = try? JSONSerialization.data(withJSONObject: m) { sendRaw(d) } }
    func sendRaw(_ d: Data) { let h = toEngine; writes.async { try? h?.write(contentsOf: d + Data([10])) } }
    func receive(_ d: Data) {
        buffer.append(d)
        while let i = buffer.firstIndex(of: 10) {
            let line = buffer[buffer.startIndex..<i]; buffer = Data(buffer[(i + 1)...])
            guard let s = String(data: line, encoding: .utf8), let m = try? JSONSerialization.jsonObject(with: line) as? [String: Any] else { continue }
            if m["ev"] as? String == "status" { muted = (m["muted"] as? Bool) ?? false; for k in ["model", "loading"] { last[k] = m[k] as? String }; look((m["settings"] as? [String: Any])?["theme"] as? String) }
            if m["ev"] as? String == "state" { icon(m["state"] as? String ?? "idle") }
            if m["ev"] as? String == "level", !window.isVisible { continue }
            toWeb(s)
        }
    }
    func toWeb(_ json: String) {
        guard loaded else { if waiting.count < 500 { waiting.append(json) }; return }
        web.evaluateJavaScript("window.jarvis(" + json.replacingOccurrences(of: "\u{2028}", with: " ").replacingOccurrences(of: "\u{2029}", with: " ") + ")", completionHandler: nil)
    }
    func webView(_ w: WKWebView, didFinish n: WKNavigation!) {
        loaded = true; waiting.forEach(toWeb); waiting = []
        toWeb("{\"ev\":\"app\",\"blocked\":\(blockApplied && networkIsBlocked()),\"hotkey\":\(hotkey)}")
    }
    func webView(_ w: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler d: @escaping (WKNavigationActionPolicy) -> Void) { d(a.request.url?.scheme == "jarvis" ? .allow : .cancel) }
    func look(_ t: String?) { let light = t == "light"; window.appearance = NSAppearance(named: light ? .aqua : .darkAqua); window.backgroundColor = light ? NSColor(red: 0.965, green: 0.957, blue: 0.941, alpha: 1) : NSColor(red: 0.09, green: 0.094, blue: 0.102, alpha: 1) }

    // ---- messages from the window
    func userContentController(_ u: WKUserContentController, didReceive m: WKScriptMessage) {
        guard let s = m.body as? String, let d = s.data(using: .utf8), let j = try? JSONSerialization.jsonObject(with: d) as? [String: Any] else { return }
        guard let ask = j["native"] as? String else { sendRaw(d); return }
        let id = j["id"] as? Int ?? 0
        func reply(_ v: Any) { if let x = try? JSONSerialization.data(withJSONObject: ["ev": "rpc", "id": id, "result": v]) { toWeb(String(data: x, encoding: .utf8)!) } }
        switch ask {
        case "quit": NSApp.terminate(nil)
        case "open":
            let p = ((j["path"] as? String ?? "") as NSString).standardizingPath
            if p == home + "/Jarvis Private/Notes" || p.hasPrefix(home + "/Jarvis Private/Notes/") { NSWorkspace.shared.open(URL(fileURLWithPath: p)) }
            reply(true)
        case "pick":
            let k = j["kind"] as? String, o = NSOpenPanel(); o.canChooseDirectories = k == "folder"; o.canChooseFiles = k != "folder"; o.allowsMultipleSelection = false; o.prompt = "Connect"
            if k == "app" { o.directoryURL = URL(fileURLWithPath: "/Applications"); o.allowedContentTypes = [.application] }
            o.beginSheetModal(for: window) { r in reply(r == .OK ? (o.url?.path ?? "") : "") }
        default: reply(false)
        }
    }

    // ---- menus, icon, shortcut
    func menus() {
        let bar = NSMenu(), a = NSMenu(), e = NSMenu(title: "Edit"), w = NSMenu(title: "Window")
        a.addItem(withTitle: "Hide Jarvis Private", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h"); a.addItem(.separator()); a.addItem(withTitle: "Quit Jarvis Private", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        for (t, s, k) in [("Undo", "undo:", "z"), ("Cut", "cut:", "x"), ("Copy", "copy:", "c"), ("Paste", "paste:", "v"), ("Select All", "selectAll:", "a")] { e.addItem(withTitle: t, action: Selector((s)), keyEquivalent: k) }
        w.addItem(withTitle: "Close Window", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w"); w.addItem(withTitle: "Minimize", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        for m in [a, e, w] { let i = NSMenuItem(title: m.title, action: nil, keyEquivalent: ""); i.submenu = m; bar.addItem(i) }
        NSApp.mainMenu = bar
    }
    func statusItem() { item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength); icon("idle"); let m = NSMenu(); m.delegate = self; item.menu = m }
    func icon(_ s: String) {
        let n = muted ? "mic.slash" : ["listening": "waveform", "thinking": "ellipsis.circle", "speaking": "speaker.wave.2.fill"][s] ?? "circle.grid.3x3.fill"
        let i = NSImage(systemSymbolName: n, accessibilityDescription: "Jarvis Private"); i?.isTemplate = true; item.button?.image = i
    }
    func menuNeedsUpdate(_ m: NSMenu) {
        m.removeAllItems()
        let t = NSMenuItem(title: last["loading"].map { $0 + "…" } ?? (muted ? "Microphone muted" : "Listening for \"Hey Jarvis\""), action: nil, keyEquivalent: ""); t.isEnabled = false; m.addItem(t); m.addItem(.separator())
        for (t, s) in [("Open Window", #selector(show)), ("Talk Now", #selector(talk)), ("Stop Talking", #selector(stopTalking)), (muted ? "Unmute Microphone" : "Mute Microphone", #selector(mute))] { m.addItem(withTitle: t, action: s, keyEquivalent: "").target = self }
        m.addItem(.separator()); m.addItem(withTitle: "Quit Jarvis Private", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "")
    }
    @objc func show() { NSApp.setActivationPolicy(.regular); window.makeKeyAndOrderFront(nil); NSApp.activate(ignoringOtherApps: true) }
    @objc func talk() { send(["cmd": "talk"]) }
    @objc func stopTalking() { send(["cmd": "stop"]) }
    @objc func mute() { send(["cmd": "rpc", "id": 0, "method": "setting", "params": ["key": "muted", "value": !muted]]) }
    func hotKey() {                                         // Control-Option-Space
        var kind = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed)), ref: EventHotKeyRef?
        InstallEventHandler(GetApplicationEventTarget(), { _, _, _ in DispatchQueue.main.async { (NSApp.delegate as! App).talk() }; return noErr }, 1, &kind, nil, nil)
        hotkey = RegisterEventHotKey(UInt32(kVK_Space), UInt32(controlKey | optionKey), EventHotKeyID(signature: 0x4A505256, id: 1), GetApplicationEventTarget(), 0, &ref) == noErr
    }
    var deviceTimer: Timer?
    func watchDevices() {
        var a = AudioObjectPropertyAddress(mSelector: kAudioHardwarePropertyDevices, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
        AudioObjectAddPropertyListenerBlock(AudioObjectID(kAudioObjectSystemObject), &a, .main) { _, _ in
            self.deviceTimer?.invalidate(); self.deviceTimer = Timer.scheduledTimer(withTimeInterval: 1.5, repeats: false) { _ in self.send(["cmd": "devices"]) }
        }
        NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didWakeNotification, object: nil, queue: .main) { _ in self.send(["cmd": "devices"]) }
    }
    func alert(_ t: String, _ d: String) { let a = NSAlert(); a.messageText = t; a.informativeText = d; a.runModal() }

    // Closing the window keeps Jarvis listening from the menu bar.
    func applicationShouldTerminateAfterLastWindowClosed(_ s: NSApplication) -> Bool { false }
    func applicationShouldHandleReopen(_ s: NSApplication, hasVisibleWindows f: Bool) -> Bool { show(); return true }
    func applicationWillTerminate(_ n: Notification) {
        quitting = true; send(["cmd": "quit"]); writes.sync {}
        let t = Date(); while engine?.isRunning == true && Date().timeIntervalSince(t) < 6 { usleep(50_000) }
        if engine?.isRunning == true { engine?.terminate() }
    }
}

let app = NSApplication.shared, delegate = App()
app.delegate = delegate; app.setActivationPolicy(.regular); app.run()
