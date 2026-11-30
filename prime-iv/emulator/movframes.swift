// Decode frames of a movie the emulated camera recorded, with macOS's own
// decoder (AVFoundation / VideoToolbox), to check the board's H.264 stream:
//     swift prime-iv/emulator/movframes.swift IMGP0001.MOV /tmp/f 0 1.5
// writes /tmp/f0.png and /tmp/f1.5.png and prints one line per time;
// exits 1 if a frame does not decode. `avmediainfo FILE` checks the MOV.
import AVFoundation
import AppKit

let a = CommandLine.arguments
guard a.count > 3 else { print("usage: movframes.swift MOV OUTPREFIX SECONDS..."); exit(2) }
let g = AVAssetImageGenerator(asset: AVURLAsset(url: URL(fileURLWithPath: a[1])))
g.requestedTimeToleranceBefore = .zero
g.requestedTimeToleranceAfter = .zero
var bad = false
for t in a[3...] {
    do {
        let im = try g.copyCGImage(at: CMTime(seconds: Double(t) ?? 0, preferredTimescale: 30000), actualTime: nil)
        let png = NSBitmapImageRep(cgImage: im).representation(using: .png, properties: [:])!
        try png.write(to: URL(fileURLWithPath: "\(a[2])\(t).png"))
        print("t=\(t) \(im.width)x\(im.height) ok")
    } catch {
        print("t=\(t) error \(error)")
        bad = true
    }
}
exit(bad ? 1 : 0)
