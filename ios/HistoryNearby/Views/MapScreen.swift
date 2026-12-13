import MapKit
import SwiftUI

/// 地图：标注按类别着色，缩放时聚合；可以拖到任何地方看那里的故事。
struct MapScreen: View {
    @Environment(AppModel.self) private var model
    @State private var selected: Story?
    @State private var visibleCenter: CLLocationCoordinate2D?
    @State private var showFilters = false
    @State private var recenter = 0
    @Environment(\.horizontalSizeClass) private var width

    var body: some View {
        HStack(spacing: 0) {
            mapPane
            if width == .regular, let s = selected {
                Divider().ignoresSafeArea()
                panel(s).frame(width: 360).transition(.move(edge: .trailing))
            }
        }
        .animation(.snappy, value: selected == nil)
            .toolbar(.hidden, for: .navigationBar)
            #if DEBUG
            // Screenshot hook: -openFirstStory (with -tab map)
            .onChange(of: model.results.count, initial: true) {
                if selected == nil, ProcessInfo.processInfo.arguments.contains("-openFirstStory") {
                    selected = model.results.first?.story
                }
            }
            #endif
            .sheet(item: width == .regular ? .constant(nil) : $selected) { s in
                NavigationStack { StoryDetailView(story: s) }
                    .presentationDetents([.medium, .large])
            }
            .sheet(isPresented: $showFilters) { FilterSheet().presentationDetents([.medium, .large]) }
    }

    private var mapPane: some View {
        StoryMapView(model: model, selected: $selected, visibleCenter: $visibleCenter, recenterToken: recenter,
                     fix: model.location.location?.coordinate)
            .ignoresSafeArea(edges: width == .regular ? .all : .top)
            .overlay(alignment: .bottom) {
                Button {
                    guard let c = visibleCenter else { return }
                    model.browseName = String(localized: "地图选点附近")
                    model.browseCenter = c
                    model.tab = .nearby
                    Analytics.send("Map.browsedPoint", ["city": model.packCity(at: c)])
                } label: {
                    Label("看这里的故事列表", systemImage: "list.bullet")
                        .padding(.horizontal, 6)
                }
                .buttonStyle(.borderedProminent)
                .padding(.bottom, 16)
            }
            .overlay(alignment: .topTrailing) {
                VStack(spacing: 10) {
                    mapButton("location.fill", String(localized: "我的位置")) { recenter += 1 }
                    mapButton(model.filter.isActive ? "line.3.horizontal.decrease.circle.fill"
                              : "line.3.horizontal.decrease.circle", String(localized: "筛选")) { showFilters = true }
                }
                .padding(.top, width == .regular ? 16 : 60).padding(.trailing, 12)
            }
    }

    /// On a wide screen the story sits beside the map instead of covering it.
    private func panel(_ s: Story) -> some View {
        StoryDetailView(story: s).id(s.id)
            .environment(\.horizontalSizeClass, .compact)
            .safeAreaInset(edge: .top, spacing: 0) {
                HStack {
                    Spacer()
                    Button("关闭", systemImage: "xmark.circle.fill") { selected = nil }
                        .labelStyle(.iconOnly).font(.title2)
                        .symbolRenderingMode(.hierarchical).foregroundStyle(.secondary)
                        .frame(width: 44, height: 44)
                }
                .padding(.horizontal, 4)
            }
            .background(Color(.systemBackground), ignoresSafeAreaEdges: .all)
    }

    private func mapButton(_ symbol: String, _ label: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Image(systemName: symbol)
                .font(.system(size: 17, weight: .semibold))
                .frame(width: 44, height: 44)
                .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 10))
        }
        .accessibilityLabel(label)
    }
}

final class StoryAnnotation: NSObject, MKAnnotation {
    let story: Story
    var coordinate: CLLocationCoordinate2D { story.coordinate }
    var title: String? { story.displayTitle }
    var subtitle: String? { [story.whenText, story.primaryCategory.title].filter { !$0.isEmpty }.joined(separator: " · ") }
    init(_ story: Story) { self.story = story }
}

/// MKMapView wrapper: SwiftUI's Map has no clustering, MKMapView does.
struct StoryMapView: UIViewRepresentable {
    let model: AppModel
    @Binding var selected: Story?
    @Binding var visibleCenter: CLLocationCoordinate2D?
    let recenterToken: Int
    /// The latest location fix; passing it in makes SwiftUI call updateUIView when it changes.
    let fix: CLLocationCoordinate2D?

    func makeCoordinator() -> Coordinator { Coordinator(self) }

    func makeUIView(context: Context) -> MKMapView {
        let map = MKMapView()
        map.delegate = context.coordinator
        map.showsUserLocation = true
        map.pointOfInterestFilter = .excludingAll
        map.register(StoryMarkerView.self, forAnnotationViewWithReuseIdentifier: MKMapViewDefaultAnnotationViewReuseIdentifier)
        map.register(ClusterMarkerView.self, forAnnotationViewWithReuseIdentifier: MKMapViewDefaultClusterAnnotationViewReuseIdentifier)
        let start = model.center ?? CLLocationCoordinate2D(latitude: 37.3230, longitude: -122.0322)  // Cupertino
        map.setRegion(MKCoordinateRegion(center: start, latitudinalMeters: 2500, longitudinalMeters: 2500), animated: false)
        // Follow the location fixes (the first one can be stale) until the user drags the map.
        context.coordinator.followed = model.center
        context.coordinator.lastRecenter = recenterToken
        return map
    }

    func updateUIView(_ map: MKMapView, context: Context) {
        let coord = context.coordinator
        coord.parent = self
        if coord.lastRecenter != recenterToken {
            coord.lastRecenter = recenterToken
            if let c = model.location.location?.coordinate {
                map.setRegion(MKCoordinateRegion(center: c, latitudinalMeters: 2000, longitudinalMeters: 2000), animated: true)
            }
        }
        if coord.following, let fix, model.browseCenter == nil {
            let last = coord.followed
            if last == nil || abs(fix.latitude - last!.latitude) > 5e-4 || abs(fix.longitude - last!.longitude) > 5e-4 {
                coord.followed = fix
                map.setRegion(MKCoordinateRegion(center: fix, latitudinalMeters: 2000, longitudinalMeters: 2000), animated: false)
            }
        }
        if coord.lastFilter != model.filter {
            coord.lastFilter = model.filter
            coord.reload(map)
        }
    }

    @MainActor
    final class Coordinator: NSObject, MKMapViewDelegate {
        var parent: StoryMapView
        var lastRecenter = 0
        var lastFilter = StoryFilter()
        /// True until the user drags or zooms the map.
        var following = true
        var followed: CLLocationCoordinate2D?
        private var shown: [String: StoryAnnotation] = [:]
        private var pending: DispatchWorkItem?

        init(_ parent: StoryMapView) { self.parent = parent }

        func reload(_ map: MKMapView) {
            let r = map.region
            let pad = 0.15
            let minLat = r.center.latitude - r.span.latitudeDelta * (0.5 + pad)
            let maxLat = r.center.latitude + r.span.latitudeDelta * (0.5 + pad)
            let minLon = r.center.longitude - r.span.longitudeDelta * (0.5 + pad)
            let maxLon = r.center.longitude + r.span.longitudeDelta * (0.5 + pad)
            // Very zoomed out: don't scan the whole pack.
            let stories: [Story] = r.span.latitudeDelta > 1.5 ? []
                : parent.model.mapStories(minLat: minLat, maxLat: maxLat, minLon: minLon, maxLon: maxLon)
            let want = Dictionary(stories.map { ($0.id, $0) }, uniquingKeysWith: { a, _ in a })
            let remove = shown.filter { want[$0.key] == nil }
            map.removeAnnotations(Array(remove.values))
            remove.keys.forEach { shown.removeValue(forKey: $0) }
            let add = want.filter { shown[$0.key] == nil }.map { StoryAnnotation($0.value) }
            add.forEach { shown[$0.story.id] = $0 }
            map.addAnnotations(add)
        }

        func mapView(_ map: MKMapView, regionWillChangeAnimated animated: Bool) {
            let gestures = map.subviews.first?.gestureRecognizers ?? []
            if gestures.contains(where: { $0.state == .began || $0.state == .changed }) { following = false }
        }

        func mapView(_ map: MKMapView, regionDidChangeAnimated animated: Bool) {
            parent.visibleCenter = map.region.center
            pending?.cancel()
            let work = DispatchWorkItem { [weak self, weak map] in
                guard let self, let map else { return }
                MainActor.assumeIsolated { self.reload(map) }
            }
            pending = work
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.25, execute: work)
        }

        func mapView(_ map: MKMapView, didSelect annotation: MKAnnotation) {
            if let a = annotation as? StoryAnnotation {
                parent.selected = a.story
                map.deselectAnnotation(a, animated: false)
            } else if let cluster = annotation as? MKClusterAnnotation {
                map.showAnnotations(cluster.memberAnnotations, animated: true)
            }
        }
    }
}

final class StoryMarkerView: MKMarkerAnnotationView {
    override var annotation: MKAnnotation? {
        didSet { configure() }
    }

    override init(annotation: MKAnnotation?, reuseIdentifier: String?) {
        super.init(annotation: annotation, reuseIdentifier: reuseIdentifier)
        configure()
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    private func configure() {
        guard let a = annotation as? StoryAnnotation else { return }
        clusteringIdentifier = "story"
        let c = a.story.primaryCategory
        markerTintColor = c.uiColor
        glyphImage = UIImage(systemName: c.symbol)
        // Higher-scored stories survive when markers collide.
        displayPriority = a.story.score >= 7 ? .defaultHigh : .defaultLow
        canShowCallout = false
    }
}

/// Cluster bubbles in a neutral slate gray, so a zoomed-out city does not
/// look like a sea of red warnings.
final class ClusterMarkerView: MKMarkerAnnotationView {
    override var annotation: MKAnnotation? {
        didSet { configure() }
    }

    override init(annotation: MKAnnotation?, reuseIdentifier: String?) {
        super.init(annotation: annotation, reuseIdentifier: reuseIdentifier)
        configure()
    }

    required init?(coder: NSCoder) { fatalError("not used") }

    private func configure() {
        markerTintColor = UIColor { $0.userInterfaceStyle == .dark
            ? UIColor(red: 0.55, green: 0.58, blue: 0.62, alpha: 1)
            : UIColor(red: 0.36, green: 0.40, blue: 0.45, alpha: 1) }
        displayPriority = .defaultHigh
    }
}
