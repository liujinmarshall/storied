import SwiftUI

/// 卡片：标题、年代、类别、距离和一句话
struct StoryRow: View {
    let item: NearbyStory

    var body: some View {
        let s = item.story
        HStack(alignment: .top, spacing: 12) {
            Image(systemName: s.primaryCategory.symbol)
                .font(.system(size: 15, weight: .semibold))
                .foregroundStyle(.white)
                .frame(width: 32, height: 32)
                .background(s.primaryCategory.color, in: RoundedRectangle(cornerRadius: 8))
            VStack(alignment: .leading, spacing: 4) {
                Text(s.displayTitle).font(.headline).lineLimit(2)
                HStack(spacing: 6) {
                    if !s.whenText.isEmpty { Text(s.whenText) }
                    Text(s.categories.map(\.title).joined(separator: AppLanguage.isEnglish ? ", " : "、"))
                }
                .font(.caption).foregroundStyle(.secondary).lineLimit(1)
                Text(s.displayWhy.isEmpty ? s.displaySummary : s.displayWhy)
                    .font(.subheadline).foregroundStyle(.primary.opacity(0.85)).lineLimit(2)
            }
            Spacer(minLength: 0)
            VStack(alignment: .trailing, spacing: 4) {
                Text(Geo.distanceText(item.distance)).font(.caption.monospacedDigit())
                HStack(spacing: 2) {
                    Image(systemName: "location.north.fill")
                        .rotationEffect(.degrees(item.bearing))
                    Text(Geo.compassName(item.bearing))
                }
                .font(.caption2).foregroundStyle(.secondary)
            }
        }
        .padding(.vertical, 4)
        .accessibilityElement(children: .combine)
    }
}
