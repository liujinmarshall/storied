import SwiftUI

/// 图片加作者和许可。先显示离线缩略图，有网时换成大图；都没有就不占位置。
struct StoryPhotoView: View {
    let photo: StoryPhoto
    let title: String
    @State private var full: UIImage?
    @State private var loading = true
    @Environment(\.openURL) private var openURL
    @Environment(\.horizontalSizeClass) private var width

    private var image: UIImage? { full ?? photo.thumb.flatMap(UIImage.init(data:)) }

    var body: some View {
        Group {
            if let image {
                VStack(alignment: .leading, spacing: 6) {
                    Image(uiImage: image)
                        .resizable().scaledToFit()
                        .clipShape(RoundedRectangle(cornerRadius: 12))
                        .frame(maxHeight: width == .regular ? 460 : 320)
                        .frame(maxWidth: .infinity)
                        .accessibilityLabel(Text("\(title)的图片"))
                    credit
                }
            } else if loading {
                RoundedRectangle(cornerRadius: 12).fill(.quaternary)
                    .frame(height: 200)
                    .overlay { ProgressView() }
            }
        }
        .task(id: photo.url) {
            if let url = photo.url { full = await PhotoLoader.load(url) }
            loading = false
        }
    }

    private var credit: some View {
        HStack(alignment: .firstTextBaseline, spacing: 4) {
            Button { if let u = photo.page { openURL(u) } } label: {
                Text("图：\(photo.displayAuthor)，维基共享资源").underline().multilineTextAlignment(.leading)
            }
            Text(verbatim: "·")
            if let u = photo.licenseURL {
                Button { openURL(u) } label: { Text(photo.license).underline() }.layoutPriority(1)
            } else {
                Text(photo.license).layoutPriority(1)
            }
        }
        .buttonStyle(.plain)
        .font(.caption).foregroundStyle(.secondary)
    }
}
