import MapKit
import SwiftUI

/// 详情页：两三句摘要、关键年份、“为什么有意思”、原文链接、来源和授权、“AI 摘要”标记
struct StoryDetailView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.openURL) private var openURL
    let story: Story
    @State private var showOther = false
    /// Coming back from another tab is not a second view.
    @State private var counted = false
    @State private var photo: StoryPhoto?
    @State private var otherMaps: [Directions.OtherApp] = []
    @State private var openingMaps = false
    @Environment(\.horizontalSizeClass) private var width

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(story.displayTitle).font(.title2.bold())
                    if !story.titleEn.isEmpty && story.titleEn != story.titleZh
                        && !(AppLanguage.isEnglish && story.hasGenericEnglishTitle) {
                        Text(AppLanguage.isEnglish ? story.titleZh : story.titleEn).font(.subheadline).foregroundStyle(.secondary)
                    }
                }

                if let photo { StoryPhotoView(photo: photo, title: story.displayTitle) }

                chips

                Text(story.displaySummary).font(.body).lineSpacing(4)

                if !story.displayWhy.isEmpty {
                    VStack(alignment: .leading, spacing: 4) {
                        Label("为什么有意思", systemImage: "sparkles").font(.subheadline.bold())
                        Text(story.displayWhy)
                    }
                    .padding(12)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(Color.accentColor.opacity(0.08), in: RoundedRectangle(cornerRadius: 10))
                }

                if story.isAI {
                    Label("AI 摘要：根据原文自动生成，可能有误，请以原文为准。", systemImage: "wand.and.stars")
                        .font(.footnote).foregroundStyle(.secondary)
                } else if AppLanguage.isEnglish && story.isEnglishAI {
                    Label("AI 翻译：由中文自动翻译，可能有误，请以原文为准。", systemImage: "wand.and.stars")
                        .font(.footnote).foregroundStyle(.secondary)
                }

                // The other language. In English, not when the Chinese field only repeats the English lead.
                if !story.summaryEn.isEmpty && !(AppLanguage.isEnglish && story.summaryEn == story.summaryZh) {
                    DisclosureGroup(AppLanguage.isEnglish ? "中文" as String : "English", isExpanded: $showOther) {
                        Text(AppLanguage.isEnglish ? story.summaryZh : story.summaryEn).font(.callout).padding(.top, 4)
                    }
                }

                Map(initialPosition: .region(MKCoordinateRegion(
                    center: story.coordinate, latitudinalMeters: 600, longitudinalMeters: 600))) {
                    Marker(story.displayTitle, systemImage: story.primaryCategory.symbol, coordinate: story.coordinate)
                        .tint(story.primaryCategory.color)
                    UserAnnotation()
                }
                .frame(height: width == .regular ? 320 : 180)
                .clipShape(RoundedRectangle(cornerRadius: 12))

                VStack(spacing: 10) {
                    directionsButtons
                    if let url = story.primaryURL {
                        Button { openURL(url) } label: {
                            Label("阅读原文", systemImage: "doc.text").frame(maxWidth: .infinity)
                        }
                        .buttonStyle(.bordered)
                    }
                    if let alt = story.secondaryURL {
                        Button { openURL(alt) } label: {
                            Label("英文维基百科", systemImage: "globe").frame(maxWidth: .infinity)
                        }
                        .buttonStyle(.bordered)
                    }
                }

                VStack(alignment: .leading, spacing: 4) {
                    Text("来源：\(story.sourceName)")
                    if !story.attribution.isEmpty { Text(story.displayAttribution) }
                    if !story.license.isEmpty { Text("授权：\(story.displayLicense)") }
                }
                .font(.caption).foregroundStyle(.secondary)
            }
            .padding()
            .frame(maxWidth: 720)
            .frame(maxWidth: .infinity)
        }
        .navigationBarTitleDisplayMode(.inline)
        .task(id: story.id) { photo = model.packs.photo(for: story) }
        .onAppear {
            otherMaps = Directions.available(for: story)
            guard !counted else { return }
            counted = true
            // No story id: with the distance it would place the user near a known point.
            Analytics.send("Story.viewed", ["storyCity": story.city.isEmpty ? AppModel.unknown : story.city,
                                            "userCity": model.analyticsCity,
                                            "distanceBucket": model.distanceBucket(to: story)])
        }
    }

    private var chips: some View {
        let near = model.nearby(story)
        return ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                if !story.whenText.isEmpty { chip(story.whenText, "calendar") }
                if let p = story.period, p.title != story.whenText { chip(p.title, "clock") }
                ForEach(story.categories) { c in chip(c.title, c.symbol, c.color) }
                if let near { chip("\(Geo.distanceText(near.distance)) · \(Geo.compassName(near.bearing))", "location") }
            }
        }
    }

    private func chip(_ text: String, _ symbol: String, _ color: Color = .secondary) -> some View {
        Label(text, systemImage: symbol)
            .font(.caption)
            .padding(.horizontal, 10).padding(.vertical, 6)
            .foregroundStyle(color)
            .background(color.opacity(0.12), in: Capsule())
    }

    @ViewBuilder private var directionsButtons: some View {
        let distance = model.nearby(story)?.distance
        Button {
            openingMaps = true
            Task {
                await Directions.openAppleMaps(to: story, distance: distance, user: model.location.location?.coordinate)
                openingMaps = false
            }
        } label: {
            Label("导航前往", systemImage: "arrow.triangle.turn.up.right.diamond.fill").frame(maxWidth: .infinity)
        }
        .buttonStyle(.borderedProminent)
        .disabled(openingMaps)
        if !otherMaps.isEmpty {
            HStack(spacing: 10) {
                ForEach(otherMaps) { app in
                    Button { Directions.open(app, to: story, distance: distance) } label: {
                        Text(app.title).frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.bordered)
                }
            }
        }
    }
}
