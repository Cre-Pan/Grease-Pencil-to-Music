import QuickLookThumbnailing
import UIKit

/// The icon of a .doodle in the Files app: its cover (cover.jpg, the last screen of the composition;
/// cover.png from Blender, the drawing).
/// The app writes the cover first in the zip and stored, so it is read straight out of the file.
final class ThumbnailProvider: QLThumbnailProvider {
    override func provideThumbnail(for request: QLFileThumbnailRequest, _ handler: @escaping (QLThumbnailReply?, Error?) -> Void) {
        guard let data = try? Data(contentsOf: request.fileURL, options: .mappedIfSafe),
              let jpeg = DoodleZip.file(named: "cover.jpg", in: data) ?? DoodleZip.file(named: "cover.png", in: data),
              let image = UIImage(data: jpeg), image.size.width > 0, image.size.height > 0 else {
            handler(nil, nil)
            return
        }
        let box = request.maximumSize
        let scale = min(box.width / image.size.width, box.height / image.size.height)
        let size = CGSize(width: floor(image.size.width * scale), height: floor(image.size.height * scale))
        handler(QLThumbnailReply(contextSize: size, currentContextDrawing: { () -> Bool in
            let rect = CGRect(origin: .zero, size: size)
            UIBezierPath(roundedRect: rect, cornerRadius: min(size.width, size.height) * 0.08).addClip()
            image.draw(in: rect)
            return true
        }), nil)
    }
}

/// Just enough of the zip format: a stored (not deflated) file found through the central directory.
enum DoodleZip {
    static func file(named name: String, in data: Data) -> Data? {
        let bytes = data  // mapped, not copied: with a video inside it is larger than the memory this extension gets
        func u16(_ o: Int) -> Int { o + 1 < bytes.count ? Int(bytes[o]) | Int(bytes[o + 1]) << 8 : 0 }
        func u32(_ o: Int) -> Int { u16(o) | u16(o + 2) << 16 }
        guard bytes.count >= 22 else { return nil }
        var end = -1
        var i = bytes.count - 22
        while i >= max(0, bytes.count - 65_557) {
            if u32(i) == 0x0605_4b50 { end = i; break }
            i -= 1
        }
        guard end >= 0 else { return nil }
        var p = u32(end + 16)
        for _ in 0..<u16(end + 10) {
            guard p + 46 <= bytes.count, u32(p) == 0x0201_4b50 else { return nil }
            let method = u16(p + 10), size = u32(p + 20), nameLength = u16(p + 28), offset = u32(p + 42)
            let entry = String(decoding: bytes[(p + 46)..<min(bytes.count, p + 46 + nameLength)], as: UTF8.self)
            if entry == name, method == 0 {
                let start = offset + 30 + u16(offset + 26) + u16(offset + 28)
                guard start >= 0, start + size <= bytes.count else { return nil }
                return data.subdata(in: start..<(start + size))
            }
            p += 46 + nameLength + u16(p + 30) + u16(p + 32)
        }
        return nil
    }
}
