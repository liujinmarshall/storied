import SwiftUI

struct FilterSheet: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            Form {
                Section("范围") {
                    let steps = AppModel.radiusSteps
                    let idx = steps.firstIndex(of: model.radius) ?? 2
                    VStack(alignment: .leading) {
                        Text(Geo.distanceText(model.radius)).font(.headline)
                        Slider(value: Binding(
                            get: { Double(idx) },
                            set: { model.radius = steps[Int($0.rounded())] }
                        ), in: 0...Double(steps.count - 1), step: 1)
                        HStack { Text("300 米"); Spacer(); Text("5 公里") }
                            .font(.caption).foregroundStyle(.secondary)
                    }
                }
                Section("年代") {
                    let periods = model.usesCenturies ? Period.centuries : Period.chinese
                    ChipGrid(items: periods, selected: model.filter.periods.intersection(periods),
                             label: { $0.range.isEmpty ? $0.title : "\($0.title) \($0.range)" }) { p in
                        model.filter.periods.formSymmetricDifference([p])
                    }
                }
                Section("类别") {
                    ChipGrid(items: StoryCategory.allCases, selected: model.filter.categories, label: { $0.title }) { c in
                        model.filter.categories.formSymmetricDifference([c])
                    }
                }
                if model.filter.isActive {
                    Button("清除筛选", role: .destructive) { model.filter = StoryFilter() }
                }
            }
            .navigationTitle("筛选")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("完成") { dismiss() } } }
        }
    }
}

private struct ChipGrid<Item: Hashable & Identifiable>: View {
    let items: [Item]
    let selected: Set<Item>
    let label: (Item) -> String
    let toggle: (Item) -> Void

    var body: some View {
        LazyVGrid(columns: [GridItem(.adaptive(minimum: 140), spacing: 8)], alignment: .leading, spacing: 8) {
            ForEach(items) { item in
                let on = selected.contains(item)
                Button { toggle(item) } label: {
                    Text(label(item))
                        .font(.subheadline)
                        .lineLimit(1).minimumScaleFactor(0.8)
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 8).padding(.horizontal, 8)
                        .background(on ? Color.accentColor.opacity(0.2) : Color.secondary.opacity(0.1),
                                    in: Capsule())
                        .overlay(Capsule().strokeBorder(on ? Color.accentColor : .clear))
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(on ? .isSelected : [])
            }
        }
        .padding(.vertical, 4)
        Text(selected.isEmpty ? "未选择时显示全部" : "已选 \(selected.count) 项")
            .font(.caption).foregroundStyle(.secondary)
    }
}
