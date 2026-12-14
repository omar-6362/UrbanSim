import * as maplibregl from "./vendor/maplibre-gl.mjs";

maplibregl.setWorkerUrl(new URL("./vendor/maplibre-gl-worker.mjs", import.meta.url).href);

const colors = {
  dark: {
    background: "#080B14", wardFill: "#0B1D2D", wardLine: "#00E5FF",
    road: "#5ACDE8", roadMajor: "#00E5FF", land: "#00B991", building: "#8799B4",
  },
  light: {
    background: "#EAF0F6", wardFill: "#DCEAF0", wardLine: "#007D94",
    road: "#5C758D", roadMajor: "#217E9B", land: "#328C74", building: "#627894",
  },
};

const startedAt = performance.now();
const map = new maplibregl.Map({
  container: "map",
  style: {
    version: 8,
    sources: {},
    layers: [{ id: "background", type: "background", paint: { "background-color": colors.dark.background } }],
  },
  center: [77.595, 12.930],
  zoom: 12.5,
  pitch: 52,
  bearing: -10,
  minZoom: 11.5,
  maxZoom: 19,
  maxPitch: 65,
  renderWorldCopies: false,
  attributionControl: false,
  fadeDuration: 120,
  maxTileCacheSize: 64,
});

map.addControl(new maplibregl.NavigationControl({ showCompass: true, visualizePitch: true }), "bottom-right");

const status = document.getElementById("map-status");
const layerState = { wards: true, roads: true, landuse: false, buildings: false };
let activeTheme = "dark";
let geoBridge = null;
let selectedFeature = null;
let searchDebounce = null;
let boundsWgs84;
let wardLabelPoints = [];
let initialRenderMs = null;
let buildingRenderMs = null;
let buildingAddedAt = null;
let buildingsAdded = false;
let wardFeatures;
let wardSummary = null;
const wardOverlay = document.getElementById("ward-overlay");
const wardLegend = document.getElementById("ward-legend");
const overlayUnits = {
  households: "households", individuals: "people", firms: "firms",
  population_per_km2: "people/km²", employed_residents: "employed residents",
  workplace_jobs: "workplace jobs", firms_per_km2: "firms/km²",
};

function updateWardOverlay() {
  const metric = wardOverlay.value;
  wardLegend.hidden = !metric;
  wardLegend.replaceChildren();
  const dark = activeTheme === "dark";
  const base = ["match", ["get", "ward_id"], [1, 3, 5, 46],
    dark ? "#10283B" : "#E0EDF2", dark ? "#101D31" : "#E8EFF5"];
  const ready = Boolean(metric && wardSummary?.wards.length && layerState.wards);
  let fill = base;
  if (ready) {
    const shades = dark ? ["#203950", "#20627A", "#178EAA", "#32D9EC", "#505063"]
      : ["#DCEAF1", "#A2DDE4", "#53AEC4", "#187188", "#9B96A3"];
    const groups = shades.map(() => []);
    const maximum = wardSummary.wards.reduce((highest, ward) => Math.max(highest, ward[metric] ?? 0), 0);
    for (const ward of wardSummary.wards) {
      const value = ward[metric];
      const band = value == null ? 4 : value === 0 ? 0 : Math.min(3, Math.ceil(value / maximum * 3));
      groups[band].push(ward.ward_id);
    }
    fill = expressionColor("ward_id", groups.flatMap((ids, index) => ids.length ? [[ids, shades[index]]] : []), shades[4]);
    wardLegend.append(document.createTextNode(`Synthetic · ${wardSummary.month} · ${overlayUnits[metric]}`));
    const density = metric.endsWith("_km2");
    const format = (value) => density
      ? value.toLocaleString(undefined, { maximumSignificantDigits: 4 })
      : Math.floor(value).toLocaleString();
    const edges = [0, maximum / 3, maximum * 2 / 3, maximum];
    const labels = ["0", ...edges.slice(1).map((upper, i) => `>${format(edges[i])} to ${format(upper)}`),
      "Unavailable"];
    for (const [index, ids] of groups.entries()) {
      if (!ids.length) continue;
      const row = document.createElement("div");
      const swatch = document.createElement("span");
      swatch.className = "swatch";
      swatch.style.backgroundColor = shades[index];
      row.append(swatch, labels[index]);
      wardLegend.append(row);
    }
    if (maximum) wardLegend.append(document.createTextNode(density
      ? "Scale relative to this close. Density bounds are rounded."
      : "Scale relative to this close."));
  } else if (metric) {
    wardLegend.textContent = layerState.wards ? "No published synthetic ward results for this close."
      : "Show ward boundaries to see this overlay.";
  }
  if (map.getLayer("ward-fill")) {
    map.setPaintProperty("ward-fill", "fill-color", fill);
    map.setPaintProperty("ward-fill", "fill-opacity", ready ? 0.83 : 0.55);
  }
}

function expressionColor(field, entries, fallback) {
  return ["match", ["get", field], ...entries.flatMap(([keys, value]) => [keys, value]), fallback];
}

function fitPadding() {
  return { top: 92, left: Math.min(286, innerWidth * 0.27), right: 66, bottom: 66 };
}

function addBaseLayers(data) {
  map.addSource("wards", { type: "geojson", data: wardFeatures, promoteId: "spatial_id" });
  map.addSource("roads", { type: "geojson", data: "urbansim://app/data/roads.geojson", promoteId: "spatial_id", lineMetrics: false });
  map.addSource("landuse", { type: "geojson", data: "urbansim://app/data/landuse.geojson", promoteId: "spatial_id" });

  map.addLayer({ id: "ward-fill", type: "fill", source: "wards", paint: {
    "fill-color": ["match", ["get", "ward_id"], [1, 3, 5, 46], activeTheme === "dark" ? "#10283B" : "#E0EDF2", activeTheme === "dark" ? "#101D31" : "#E8EFF5"],
    "fill-opacity": 0.55,
  } });
  map.addLayer({ id: "landuse-fill", type: "fill", source: "landuse", layout: { visibility: "none" }, paint: {
    "fill-color": ["case",
      ["any",
        ["in", ["get", "landuse"], ["literal", ["grass", "forest", "meadow", "village_green"]]],
        ["in", ["get", "natural"], ["literal", ["wood", "water", "scrub", "wetland"]]],
        ["in", ["get", "leisure"], ["literal", ["park", "garden", "nature_reserve", "recreation_ground"]]],
      ], activeTheme === "dark" ? "#00C9A7" : "#328C74",
      ["in", ["get", "landuse"], ["literal", ["commercial", "retail", "industrial"]]], activeTheme === "dark" ? "#C44DAD" : "#A94A8F",
      ["==", ["get", "landuse"], "residential"], activeTheme === "dark" ? "#3489D8" : "#668FC1",
      activeTheme === "dark" ? "#B57C31" : "#A18049"],
    "fill-opacity": 0.30,
    "fill-outline-color": activeTheme === "dark" ? "#39B6BC" : "#688B9B",
  } });

  const roadClass = ["get", "highway"];
  map.addLayer({ id: "road-glow", type: "line", source: "roads", layout: { visibility: "visible", "line-cap": "round", "line-join": "round" }, paint: {
    "line-color": expressionColor("highway", [[ ["motorway", "trunk", "primary"], activeTheme === "dark" ? "#00E5FF" : "#148EB2" ], [["secondary", "tertiary"], activeTheme === "dark" ? "#287BFF" : "#477EBB"]], activeTheme === "dark" ? "#42B7D0" : "#73889C"),
    "line-width": ["interpolate", ["linear"], ["zoom"], 11, 3, 15, 7],
    "line-opacity": 0.18,
    "line-blur": 2.2,
  } });
  map.addLayer({ id: "road-core", type: "line", source: "roads", layout: { visibility: "visible", "line-cap": "round", "line-join": "round" }, paint: {
    "line-color": expressionColor("highway", [[ ["motorway", "trunk", "primary"], activeTheme === "dark" ? "#00E5FF" : "#148EB2" ], [["secondary", "tertiary"], activeTheme === "dark" ? "#438CFF" : "#477EBB"]], activeTheme === "dark" ? "#75AFC0" : "#8295A8"),
    "line-width": ["interpolate", ["linear"], ["zoom"], 11, 0.55, 15, 2.15],
    "line-opacity": 0.86,
  } });
  map.addLayer({ id: "ward-outline-halo", type: "line", source: "wards", paint: {
    "line-color": activeTheme === "dark" ? "#00E5FF" : "#007D94",
    "line-width": ["interpolate", ["linear"], ["zoom"], 11, 3, 15, 5],
    "line-opacity": activeTheme === "dark" ? 0.2 : 0.13,
    "line-blur": 2.2,
  } });
  map.addLayer({ id: "ward-outline", type: "line", source: "wards", paint: {
    "line-color": activeTheme === "dark" ? "#27E6F3" : "#087C91",
    "line-width": ["interpolate", ["linear"], ["zoom"], 11, 1, 15, 1.65],
    "line-opacity": 0.92,
  } });

  map.addLayer({ id: "ward-selected-fill", type: "fill", source: "wards", layout: { visibility: "none" }, filter: ["==", ["get", "spatial_id"], "__none__"], paint: {
    "fill-color": activeTheme === "dark" ? "#FF36C7" : "#B52587",
    "fill-opacity": 0.16,
  } });
  map.addLayer({ id: "ward-selected-outline", type: "line", source: "wards", layout: { visibility: "none" }, filter: ["==", ["get", "spatial_id"], "__none__"], paint: {
    "line-color": activeTheme === "dark" ? "#FF36C7" : "#B52587",
    "line-width": ["interpolate", ["linear"], ["zoom"], 11, 2.4, 16, 4],
    "line-blur": 0.6,
  } });
  map.addLayer({ id: "road-selected-glow", type: "line", source: "roads", layout: { visibility: "none", "line-cap": "round", "line-join": "round" }, filter: ["==", ["get", "spatial_id"], "__none__"], paint: {
    "line-color": activeTheme === "dark" ? "#FF36C7" : "#B52587", "line-width": 8, "line-opacity": 0.28, "line-blur": 2.5,
  } });
  map.addLayer({ id: "road-selected-line", type: "line", source: "roads", layout: { visibility: "none", "line-cap": "round", "line-join": "round" }, filter: ["==", ["get", "spatial_id"], "__none__"], paint: {
    "line-color": activeTheme === "dark" ? "#FF72D7" : "#B52587", "line-width": ["interpolate", ["linear"], ["zoom"], 11, 2.2, 16, 4.2],
  } });
  map.addLayer({ id: "landuse-selected-fill", type: "fill", source: "landuse", layout: { visibility: "none" }, filter: ["==", ["get", "spatial_id"], "__none__"], paint: {
    "fill-color": activeTheme === "dark" ? "#FF36C7" : "#B52587", "fill-opacity": 0.22,
  } });
  map.addLayer({ id: "landuse-selected-outline", type: "line", source: "landuse", layout: { visibility: "none" }, filter: ["==", ["get", "spatial_id"], "__none__"], paint: {
    "line-color": activeTheme === "dark" ? "#FF72D7" : "#B52587", "line-width": 2.5,
  } });

  boundsWgs84 = data.bounds_wgs84;
  wardLabelPoints = data.ward_label_points;
  createWardLabels();
  map.fitBounds([[boundsWgs84[0], boundsWgs84[1]], [boundsWgs84[2], boundsWgs84[3]]], {
    padding: fitPadding(),
    maxZoom: 13.4,
    duration: 0,
  });
  map.setPitch(52);
  map.setBearing(-10);
  updateWardLabels();
  for (const layer of ["ward-fill", "landuse-fill", "road-core"]) {
    map.on("mouseenter", layer, () => { map.getCanvas().style.cursor = "pointer"; });
    map.on("mouseleave", layer, () => { map.getCanvas().style.cursor = ""; });
  }
}

function createWardLabels() {
  const container = document.getElementById("ward-labels");
  container.replaceChildren();
  for (const item of wardLabelPoints) {
    const label = document.createElement("div");
    label.className = "ward-label";
    label.dataset.wardId = String(item.ward_id);
    label.textContent = item.label;
    container.appendChild(label);
  }
}

function updateWardLabels() {
  if (!wardLabelPoints.length) return;
  const container = document.getElementById("ward-labels");
  container.style.display = layerState.wards ? "block" : "none";
  for (const point of wardLabelPoints) {
    const element = container.querySelector(`[data-ward-id="${point.ward_id}"]`);
    if (!element) continue;
    const pixel = map.project([point.longitude, point.latitude]);
    const visible = pixel.x > 0 && pixel.y > 0 && pixel.x < innerWidth && pixel.y < innerHeight;
    element.style.display = visible ? "block" : "none";
    element.style.left = `${pixel.x}px`;
    element.style.top = `${pixel.y}px`;
  }
}

function setLayerVisible(name, visible) {
  layerState[name] = visible;
  if (name === "buildings" && visible) {
    if (!buildingsAdded) addBuildingLayer();
    if (document.getElementById("extrusion-toggle").checked && !map.getLayer("building-extrusion")) addBuildingExtrusion();
  }
  const ids = {
    wards: ["ward-fill", "ward-outline-halo", "ward-outline"],
    roads: ["road-glow", "road-core"],
    landuse: ["landuse-fill"],
    buildings: ["building-fill", "building-outline", "building-extrusion"],
  }[name];
  for (const id of ids) {
    const enabled = visible && (id !== "building-extrusion" || document.getElementById("extrusion-toggle").checked);
    if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", enabled ? "visible" : "none");
  }
  const selectionIds = {
    wards: ["ward-selected-fill", "ward-selected-outline"],
    roads: ["road-selected-glow", "road-selected-line"],
    landuse: ["landuse-selected-fill", "landuse-selected-outline"],
    buildings: ["building-selected-fill", "building-selected-outline"],
  }[name];
  for (const id of selectionIds) {
    if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", visible && selectedFeature?.layer === name ? "visible" : "none");
  }
  if (name === "wards") updateWardOverlay();
  updateStatus();
}

function addBuildingExtrusion() {
  map.addLayer({
    id: "building-extrusion", type: "fill-extrusion", source: "buildings", minzoom: 13.1,
    paint: { "fill-extrusion-color": colors[activeTheme].building,
      "fill-extrusion-height": ["number", ["get", "schematic_height_m"], 0],
      "fill-extrusion-opacity": Number(document.getElementById("building-opacity").value) / 100 },
  }, "ward-outline-halo");
}

function addBuildingLayer() {
  buildingsAdded = true;
  buildingAddedAt = performance.now();
  map.addSource("buildings", { type: "geojson", data: "urbansim://app/data/buildings.geojson", promoteId: "spatial_id", maxzoom: 15 });
  map.addLayer({ id: "building-fill", type: "fill", source: "buildings", minzoom: 13.1, paint: {
    "fill-color": activeTheme === "dark" ? "#8294AF" : "#60758F",
    "fill-opacity": Number(document.getElementById("building-opacity").value) / 100,
  } }, "ward-outline-halo");
  map.addLayer({ id: "building-outline", type: "line", source: "buildings", minzoom: 13.1, paint: {
    "line-color": activeTheme === "dark" ? "#B8D4EE" : "#425C78",
    "line-width": 0.45,
    "line-opacity": 0.82,
  } }, "ward-outline-halo");
  map.addLayer({ id: "building-selected-fill", type: "fill", source: "buildings", minzoom: 13.1, layout: { visibility: "none" }, filter: ["==", ["get", "spatial_id"], "__none__"], paint: {
    "fill-color": activeTheme === "dark" ? "#FF36C7" : "#B52587", "fill-opacity": 0.3,
  } });
  map.addLayer({ id: "building-selected-outline", type: "line", source: "buildings", minzoom: 13.1, layout: { visibility: "none" }, filter: ["==", ["get", "spatial_id"], "__none__"], paint: {
    "line-color": activeTheme === "dark" ? "#FF72D7" : "#B52587", "line-width": 1.7,
  } });
  map.on("mouseenter", "building-fill", () => { map.getCanvas().style.cursor = "pointer"; });
  map.on("mouseleave", "building-fill", () => { map.getCanvas().style.cursor = ""; });
  map.on("sourcedata", (event) => {
    if (event.sourceId === "buildings" && event.isSourceLoaded && buildingRenderMs === null) {
      buildingRenderMs = performance.now() - buildingAddedAt;
      updateStatus();
    }
  });
}

function setOpacity(name, value) {
  if (name === "landuse" && map.getLayer("landuse-fill")) map.setPaintProperty("landuse-fill", "fill-opacity", value);
  if (name === "buildings" && map.getLayer("building-fill")) map.setPaintProperty("building-fill", "fill-opacity", value);
  if (name === "buildings" && map.getLayer("building-extrusion")) map.setPaintProperty("building-extrusion", "fill-extrusion-opacity", value);
}

function setTheme(theme) {
  if (!colors[theme]) return;
  activeTheme = theme;
  document.body.dataset.theme = theme;
  if (!map.getLayer("ward-fill")) return;
  const palette = colors[theme];
  map.setPaintProperty("background", "background-color", palette.background);
  updateWardOverlay();
  map.setPaintProperty("ward-outline-halo", "line-color", palette.wardLine);
  map.setPaintProperty("ward-outline", "line-color", theme === "dark" ? "#27E6F3" : "#087C91");
  map.setPaintProperty("landuse-fill", "fill-color", ["case",
    ["any",
      ["in", ["get", "landuse"], ["literal", ["grass", "forest", "meadow", "village_green"]]],
      ["in", ["get", "natural"], ["literal", ["wood", "water", "scrub", "wetland"]]],
      ["in", ["get", "leisure"], ["literal", ["park", "garden", "nature_reserve", "recreation_ground"]]],
    ], theme === "dark" ? "#00C9A7" : "#328C74",
    ["in", ["get", "landuse"], ["literal", ["commercial", "retail", "industrial"]]], theme === "dark" ? "#C44DAD" : "#A94A8F",
    ["==", ["get", "landuse"], "residential"], theme === "dark" ? "#3489D8" : "#668FC1",
    theme === "dark" ? "#B57C31" : "#A18049",
  ]);
  map.setPaintProperty("road-glow", "line-color", expressionColor("highway", [[ ["motorway", "trunk", "primary"], palette.roadMajor ], [["secondary", "tertiary"], theme === "dark" ? "#287BFF" : "#477EBB"]], palette.road));
  map.setPaintProperty("road-core", "line-color", expressionColor("highway", [[ ["motorway", "trunk", "primary"], palette.roadMajor ], [["secondary", "tertiary"], theme === "dark" ? "#438CFF" : "#477EBB"]], theme === "dark" ? "#75AFC0" : "#8295A8"));
  map.setPaintProperty("landuse-fill", "fill-outline-color", theme === "dark" ? "#39B6BC" : "#688B9B");
  const selectedColor = theme === "dark" ? "#FF36C7" : "#B52587";
  for (const id of ["ward-selected-fill", "ward-selected-outline", "road-selected-glow", "road-selected-line", "landuse-selected-fill", "landuse-selected-outline", "building-selected-fill", "building-selected-outline"]) {
    if (!map.getLayer(id)) continue;
    const property = id.includes("fill") ? "fill-color" : "line-color";
    map.setPaintProperty(id, property, selectedColor);
  }
  if (buildingsAdded) {
    map.setPaintProperty("building-fill", "fill-color", palette.building);
    if (map.getLayer("building-extrusion")) map.setPaintProperty("building-extrusion", "fill-extrusion-color", palette.building);
    map.setPaintProperty("building-outline", "line-color", theme === "dark" ? "#B8D4EE" : "#425C78");
  }
  updateStatus();
}

function updateStatus() {
  if (initialRenderMs === null) {
    status.textContent = "Loading local vector layers…";
    return;
  }
  const buildingText = buildingsAdded
    ? (buildingRenderMs === null ? " · building footprints loading" : " · 26,615 mapped footprints available")
    : " · buildings load on demand";
  status.textContent = `8 wards · 1,906 roads · offline${buildingText}`;
}

function clearSelection() {
  selectedFeature = null;
  for (const id of ["ward-selected-fill", "ward-selected-outline", "road-selected-glow", "road-selected-line", "landuse-selected-fill", "landuse-selected-outline", "building-selected-fill", "building-selected-outline"]) {
    if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", "none");
  }
  if (geoBridge) geoBridge.clearSelection();
}

function selectFeature(layer, featureId, anchor) {
  if (!geoBridge || !["wards", "roads", "landuse", "buildings"].includes(layer) || typeof featureId !== "string") return;
  selectedFeature = { layer, featureId };
  const overlays = {
    wards: ["ward-selected-fill", "ward-selected-outline"],
    roads: ["road-selected-glow", "road-selected-line"],
    landuse: ["landuse-selected-fill", "landuse-selected-outline"],
    buildings: ["building-selected-fill", "building-selected-outline"],
  };
  for (const [name, ids] of Object.entries(overlays)) {
    for (const id of ids) {
      if (!map.getLayer(id)) continue;
      map.setFilter(id, ["==", ["get", "spatial_id"], layer === name ? featureId : "__none__"]);
      map.setLayoutProperty(id, "visibility", name === layer ? "visible" : "none");
    }
  }
  geoBridge.inspectFeature(layer, featureId, (valid) => {
    if (!valid && selectedFeature?.featureId === featureId) clearSelection();
  });
  if (layer === "wards") {
    const ward = wardFeatures?.features.find(feature => feature.properties.spatial_id === featureId);
    if (ward) {
      const bounds = new maplibregl.LngLatBounds();
      const polygons = ward.geometry.type === "Polygon" ? [ward.geometry.coordinates] : ward.geometry.coordinates;
      for (const polygon of polygons) for (const point of polygon[0]) bounds.extend(point);
      map.fitBounds(bounds, { padding: fitPadding(), maxZoom: 16, duration: 450 });
    }
  } else if (anchor) {
    map.easeTo({ center: anchor, zoom: Math.max(map.getZoom(), 16), duration: 550 });
  }
}

function featureLayer(feature) {
  if (feature.layer.id.startsWith("ward-")) return "wards";
  if (feature.layer.id.startsWith("road-")) return "roads";
  if (feature.layer.id.startsWith("landuse-")) return "landuse";
  if (feature.layer.id.startsWith("building-")) return "buildings";
  return null;
}

function handleMapClick(event) {
  const layers = [];
  if (layerState.buildings && buildingsAdded) layers.push("building-fill");
  if (layerState.landuse) layers.push("landuse-fill");
  if (layerState.roads) layers.push("road-core");
  if (layerState.wards) layers.push("ward-fill");
  const features = map.queryRenderedFeatures(event.point, { layers });
  if (!features.length) { clearSelection(); return; }
  const ward = wardOverlay.value && features.find((item) => featureLayer(item) === "wards");
  const feature = ward || features.find((item) => featureLayer(item));
  const layer = feature && featureLayer(feature);
  const id = feature?.properties?.spatial_id;
  if (layer && id !== undefined && id !== null) selectFeature(layer, String(id));
}

function renderSearchResults(results) {
  const container = document.getElementById("search-results");
  container.replaceChildren();
  for (const result of results.slice(0, 10)) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "search-result";
    button.setAttribute("role", "option");
    const label = document.createElement("span");
    label.textContent = result.label;
    const subtitle = document.createElement("small");
    subtitle.textContent = result.subtitle;
    button.append(label, subtitle);
    button.addEventListener("click", () => {
      const layer = result.layer;
      if (!layerState[layer]) {
        const toggle = document.getElementById(`${layer}-toggle`);
        if (toggle) toggle.checked = true;
        setLayerVisible(layer, true);
      }
      const point = [Number(result.longitude), Number(result.latitude)];
      selectFeature(layer, result.feature_id, point);
      container.hidden = true;
      document.getElementById("geo-search").value = result.label;
    });
    container.appendChild(button);
  }
  container.hidden = results.length === 0;
}

function connectBridge() {
  if (!window.qt?.webChannelTransport || !window.QWebChannel) return;
  new QWebChannel(qt.webChannelTransport, (channel) => {
    geoBridge = channel.objects.geoBridge;
    const receiveSummary = (payload) => {
      wardSummary = JSON.parse(payload);
      updateWardOverlay();
    };
    geoBridge.ward_summary_changed.connect(receiveSummary);
    geoBridge.wardSummary(receiveSummary);
    geoBridge.feature_inspected.connect((record) => {
      if (selectedFeature?.layer === record.layer && selectedFeature?.featureId === record.feature_id) {
        document.body.dataset.selectedFeature = record.feature_id;
      }
    });
  });
}

function setCamera(mode) {
  const hybrid = mode === "hybrid";
  document.getElementById("hybrid-camera").classList.toggle("active", hybrid);
  document.getElementById("topdown-camera").classList.toggle("active", !hybrid);
  map.easeTo({ pitch: hybrid ? 52 : 0, bearing: hybrid ? -10 : 0, duration: 420, essential: false });
}

document.getElementById("wards-toggle").addEventListener("change", (event) => setLayerVisible("wards", event.target.checked));
wardOverlay.addEventListener("change", () => {
  if (wardOverlay.value && !layerState.wards) {
    document.getElementById("wards-toggle").checked = true;
    setLayerVisible("wards", true);
  } else {
    updateWardOverlay();
  }
});
document.getElementById("roads-toggle").addEventListener("change", (event) => setLayerVisible("roads", event.target.checked));
document.getElementById("landuse-toggle").addEventListener("change", (event) => setLayerVisible("landuse", event.target.checked));
document.getElementById("buildings-toggle").addEventListener("change", (event) => setLayerVisible("buildings", event.target.checked));
document.getElementById("extrusion-toggle").addEventListener("change", () => setLayerVisible("buildings", layerState.buildings));
document.getElementById("landuse-opacity").addEventListener("input", (event) => setOpacity("landuse", Number(event.target.value) / 100));
document.getElementById("building-opacity").addEventListener("input", (event) => setOpacity("buildings", Number(event.target.value) / 100));
document.getElementById("hybrid-camera").addEventListener("click", () => setCamera("hybrid"));
document.getElementById("topdown-camera").addEventListener("click", () => setCamera("topdown"));
document.getElementById("reset-camera").addEventListener("click", () => {
  const bounds = [[boundsWgs84[0], boundsWgs84[1]], [boundsWgs84[2], boundsWgs84[3]]];
  const camera = map.cameraForBounds(bounds, { padding: fitPadding(), maxZoom: 13.4 });
  document.getElementById("hybrid-camera").classList.add("active");
  document.getElementById("topdown-camera").classList.remove("active");
  map.easeTo({ ...camera, pitch: 52, bearing: -10, duration: 480 });
});
document.getElementById("reset-layers").addEventListener("click", () => {
  wardOverlay.value = "";
  document.getElementById("extrusion-toggle").checked = false;
  const defaults = { wards: true, roads: true, landuse: false, buildings: false };
  for (const [name, visible] of Object.entries(defaults)) {
    document.getElementById(`${name}-toggle`).checked = visible;
    setLayerVisible(name, visible);
  }
  document.getElementById("landuse-opacity").value = "30";
  document.getElementById("building-opacity").value = "32";
  setOpacity("landuse", 0.30);
  setOpacity("buildings", 0.32);
});
document.getElementById("geo-search").addEventListener("input", (event) => {
  clearTimeout(searchDebounce);
  const query = event.target.value.trim();
  if ((query.length < 2 && !/^\d$/.test(query)) || !geoBridge) { renderSearchResults([]); return; }
  searchDebounce = setTimeout(() => geoBridge.searchFeatures(query, renderSearchResults), 160);
});
document.addEventListener("click", (event) => {
  if (!event.target.closest(".search-box")) document.getElementById("search-results").hidden = true;
});
window.addEventListener("resize", () => map.resize());

map.on("load", async () => {
  try {
    const [response, wards] = await Promise.all([
      fetch("urbansim://app/data/manifest.json"),
      fetch("urbansim://app/data/wards.geojson"),
    ]);
    if (!response.ok) throw new Error(`Map manifest returned ${response.status}`);
    if (!wards.ok) throw new Error(`Ward data returned ${wards.status}`);
    wardFeatures = await wards.json();
    const data = await response.json();
    addBaseLayers(data);
    updateWardOverlay();
    map.on("idle", () => {
      if (initialRenderMs === null) {
        initialRenderMs = performance.now() - startedAt;
        updateStatus();
        document.title = `UrbanSim map ready · ${Math.round(initialRenderMs)} ms`;
      }
    });
  } catch (error) {
    status.textContent = "Unable to load the local M4 map data.";
    document.title = `UrbanSim map error · ${String(error)}`;
  }
});
map.on("click", (event) => {
  handleMapClick(event);
});
for (const eventName of ["move", "zoom", "rotate", "pitch", "resize"]) map.on(eventName, updateWardLabels);

connectBridge();

window.UrbanSimMap = {
  setTheme,
  clearSelection,
  focusWard: (wardId) => {
    const featureId = `ward:${wardId}`;
    if (!geoBridge || !map.getLayer("ward-fill") ||
        !wardFeatures.features.some((feature) => feature.properties.spatial_id === featureId)) return false;
    document.getElementById("wards-toggle").checked = true;
    setLayerVisible("wards", true);
    selectFeature("wards", featureId);
    return true;
  },
  resize: () => map.resize(),
  metrics: () => ({
    initialRenderMs,
    buildingRenderMs,
    schematicBuildingsVisible: map.getLayer("building-extrusion")
      ? map.getLayoutProperty("building-extrusion", "visibility") !== "none" : false,
    loaded: map.loaded(),
    zoom: map.getZoom(),
    pitch: map.getPitch(),
    bearing: map.getBearing(),
    layerState: { ...layerState },
    wardOverlay: wardOverlay.value,
    spatialMonth: wardSummary?.month ?? null,
    wardFill: map.getPaintProperty("ward-fill", "fill-color"),
    visibleLayers: {
      wards: map.getLayoutProperty("ward-fill", "visibility") !== "none",
      roads: map.getLayoutProperty("road-core", "visibility") !== "none",
      landuse: map.getLayoutProperty("landuse-fill", "visibility") !== "none",
      buildings: map.getLayer("building-fill") ? map.getLayoutProperty("building-fill", "visibility") !== "none" : false,
    },
    backgroundColor: map.getPaintProperty("background", "background-color"),
    sourceCount: buildingsAdded ? 4 : 3,
    selectedFeature: selectedFeature ? { ...selectedFeature } : null,
    bridgeReady: Boolean(geoBridge),
  }),
};
