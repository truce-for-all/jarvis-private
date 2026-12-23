import AppKit
let s: CGFloat = 1024, img = NSImage(size: NSSize(width: s, height: s)); img.lockFocus()
let r = NSBezierPath(roundedRect: NSRect(x: 100, y: 100, width: 824, height: 824), xRadius: 185, yRadius: 185)
NSGradient(starting: NSColor(red: 0.17, green: 0.175, blue: 0.19, alpha: 1), ending: NSColor(red: 0.08, green: 0.085, blue: 0.095, alpha: 1))!.draw(in: r, angle: -90)
for ring in 0..<7 { let n = ring == 0 ? 1 : Int((Double(ring) * 6.283).rounded())
  for i in 0..<n { let a = Double(i) / Double(n) * 2 * .pi + Double(ring % 2) * 0.12, d = CGFloat(ring) * 46, q = CGFloat(19 - ring) * (1 - CGFloat(ring) * 0.035)
    NSColor(red: 0.95, green: 0.65, blue: 0.24, alpha: 1 - CGFloat(ring) * 0.115).setFill()
    NSBezierPath(ovalIn: NSRect(x: 512 + cos(a) * d - q, y: 512 + sin(a) * d - q, width: 2 * q, height: 2 * q)).fill() } }
img.unlockFocus()
let b = NSBitmapImageRep(data: img.tiffRepresentation!)!; try! b.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
