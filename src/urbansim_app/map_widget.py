"""Offline Qt WebEngine container for the locally bundled MapLibre map."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QThread, QUrl, Signal, Qt
from PySide6.QtWidgets import QLabel, QStackedLayout, QVBoxLayout, QWidget

from urbansim_app.data_paths import DATA_ROOT
from urbansim_app.feature_bridge import GeoFeatureBridge
from urbansim_app.map_data import MAP_DATA_DIR, ensure_display_data
from urbansim_app.spatial_lookup import SpatialLookup

WEBENGINE_IMPORT_ERROR: str | None = None
try:
    from PySide6.QtWebEngineCore import (
        QWebEnginePage,
        QWebEngineProfile,
        QWebEngineSettings,
        QWebEngineUrlRequestInterceptor,
        QWebEngineUrlRequestJob,
        QWebEngineUrlScheme,
        QWebEngineUrlSchemeHandler,
    )
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWebChannel import QWebChannel
except ImportError as error:  # Keep the shell launchable without the optional map extra.
    QWebEngineView = None
    WEBENGINE_IMPORT_ERROR = f"{type(error).__name__}: {error}"


LOGGER = logging.getLogger(__name__)
WEB_ROOT = Path(__file__).resolve().parent / "web"
_MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
    ".json": "application/json; charset=utf-8",
}


def register_map_scheme() -> None:
    """Register a secure local URL scheme before QApplication is created."""
    if QWebEngineView is None or QWebEngineUrlScheme.schemeByName(b"urbansim").name():
        return
    scheme = QWebEngineUrlScheme(QByteArray(b"urbansim"))
    scheme.setSyntax(QWebEngineUrlScheme.Syntax.Host)
    scheme.setDefaultPort(-1)
    scheme.setFlags(
        QWebEngineUrlScheme.Flag.SecureScheme
        | QWebEngineUrlScheme.Flag.LocalScheme
        | QWebEngineUrlScheme.Flag.LocalAccessAllowed
        | QWebEngineUrlScheme.Flag.CorsEnabled
        | QWebEngineUrlScheme.Flag.FetchApiAllowed
    )
    QWebEngineUrlScheme.registerScheme(scheme)


register_map_scheme()


class _MapDataWorker(QThread):
    ready = Signal(object)
    failed = Signal(str)
    lookup_requested = Signal(object)
    lookup_ready = Signal(object, str)

    def run(self) -> None:
        try:
            from urbansim.geography import load_south_study_area
            from urbansim_app.feature_repository import GeoFeatureRepository

            spatial_data = load_south_study_area(DATA_ROOT)
            if self.isInterruptionRequested():
                return
            manifest = ensure_display_data(spatial_data)
            if self.isInterruptionRequested():
                return
            repository = GeoFeatureRepository(spatial_data)
            lookup = SpatialLookup(spatial_data)
            self.lookup_requested.connect(lookup.inspect, Qt.ConnectionType.QueuedConnection)
            lookup.result.connect(self.lookup_ready)
            self.ready.emit((manifest, repository))
            if not self.isInterruptionRequested():
                self.exec()
        except Exception as error:  # Surface data problems in the map instead of crashing the UI.
            LOGGER.exception("Could not prepare the local map layers")
            self.failed.emit(str(error))


if QWebEngineView is not None:

    class _OfflineRequestInterceptor(QWebEngineUrlRequestInterceptor):
        """Block all network and file requests outside the custom local scheme."""

        def __init__(self, parent: QWidget) -> None:
            super().__init__(parent)
            self.blocked_requests: list[str] = []

        def interceptRequest(self, info) -> None:  # noqa: N802 - Qt API override.
            request_url = info.requestUrl()
            scheme = request_url.scheme()
            if scheme in ("urbansim", "blob", "data"):
                return
            if scheme == "qrc" and request_url.path() == "/qtwebchannel/qwebchannel.js":
                return
            self.blocked_requests.append(info.requestUrl().toString())
            info.block(True)


    class _LocalAssetHandler(QWebEngineUrlSchemeHandler):
        """Serve a fixed allow-list of bundled files and generated M4 cache data."""

        def requestStarted(self, job: QWebEngineUrlRequestJob) -> None:  # noqa: N802 - Qt API override.
            url = job.requestUrl()
            if url.host() != "app":
                job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
                return
            path = url.path().lstrip("/")
            candidate = self._resolve(path)
            if candidate is None or not candidate.is_file():
                job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
                return
            try:
                content = candidate.read_bytes()
            except OSError:
                job.fail(QWebEngineUrlRequestJob.Error.RequestFailed)
                return
            device = QBuffer(job)
            device.setData(QByteArray(content))
            device.open(QIODevice.OpenModeFlag.ReadOnly)
            mime_type = _MIME_TYPES.get(candidate.suffix.lower(), "application/octet-stream")
            job.reply(QByteArray(mime_type.encode("ascii")), device)

        @staticmethod
        def _resolve(path: str) -> Path | None:
            if path.startswith("data/"):
                name = path.removeprefix("data/")
                if name in {"manifest.json", "wards.geojson", "roads.geojson", "landuse.geojson", "buildings.geojson"}:
                    return MAP_DATA_DIR / name
                return None
            if path in {"index.html", "map.css", "map.js"}:
                return WEB_ROOT / path
            if path.startswith("vendor/"):
                name = path.removeprefix("vendor/")
                if name in {
                    "maplibre-gl.mjs", "maplibre-gl-worker.mjs", "maplibre-gl.css",
                    "inter-latin-400.woff2", "inter-latin-600.woff2",
                }:
                    return WEB_ROOT / "vendor" / name
            return None


    class _LocalOnlyPage(QWebEnginePage):
        def acceptNavigationRequest(self, url: QUrl, navigation_type, is_main_frame: bool) -> bool:  # noqa: N802
            del navigation_type, is_main_frame
            return url.scheme() in ("urbansim", "about", "blob", "data")

        def javaScriptConsoleMessage(self, level, message: str, line_number: int, source_id: str) -> None:  # noqa: N802
            del level
            LOGGER.debug("Map JS %s:%s: %s", source_id, line_number, message)


class MapWorkspace(QWidget):
    """A responsive, offline map that does not depend on a simulation run."""

    feature_selected = Signal(object)
    selection_cleared = Signal()
    infrastructure_ready = Signal(object)
    infrastructure_failed = Signal(str)
    lookup_ready = Signal(object, str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("MapWorkspace")
        self._theme = "dark"
        self._shutting_down = False
        self._worker: _MapDataWorker | None = None
        self.data_status = "Not checked"
        self.page_status = "Not checked"
        self.map_error = None
        self._build_loading_surface()
        if QWebEngineView is None:
            self.page_status = "Unavailable"
            self._show_error("Qt map support is unavailable in this interpreter. See Help → Diagnostics.")
            return
        self._build_web_view()
        self._worker = _MapDataWorker(self)
        self._worker.ready.connect(self._on_data_ready)
        self._worker.failed.connect(self._show_error)
        self._worker.lookup_ready.connect(self.lookup_ready)
        self._worker.start()

    @property
    def web_view(self):
        return getattr(self, "_web_view", None)

    @property
    def request_interceptor(self):
        return getattr(self, "_request_interceptor", None)

    def request_lookup(self, request):
        if self._worker is not None and self.data_status == "Passed" and not self._shutting_down:
            self._worker.lookup_requested.emit(request)

    def set_theme(self, theme: str) -> None:
        """Change map paint and controls without rebuilding its state."""
        self._theme = theme
        if self.web_view is not None:
            self.web_view.page().runJavaScript(f"window.UrbanSimMap?.setTheme({json.dumps(theme)})")

    def set_ward_summary(self, payload: dict | None) -> None:
        if self._shutting_down:
            return
        self._ward_summary_json = json.dumps(payload, allow_nan=False)
        if hasattr(self, "_bridge"):
            self._bridge.set_ward_summary(self._ward_summary_json)

    def clear_selection(self) -> None:
        if self.web_view is not None:
            self.web_view.page().runJavaScript("window.UrbanSimMap?.clearSelection()")

    def focus_ward(self, ward_id: int, callback) -> None:
        if self.web_view is None:
            callback(False)
        else:
            self.web_view.page().runJavaScript(f"window.UrbanSimMap?.focusWard({int(ward_id)})", callback)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API override.
        super().resizeEvent(event)
        if self.web_view is not None:
            self.web_view.page().runJavaScript("window.UrbanSimMap?.resize()")

    def _build_loading_surface(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._stack = QStackedLayout()
        self._stack.setStackingMode(QStackedLayout.StackingMode.StackAll)
        layout.addLayout(self._stack)
        self._loading_label = QLabel("PREPARING OFFLINE MAP\n\nValidating the eight-ward pilot and local GIS layers…")
        self._loading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._loading_label.setObjectName("MapLoading")
        self._loading_label.setWordWrap(True)
        self._stack.addWidget(self._loading_label)

    def _build_web_view(self) -> None:
        self._web_view = QWebEngineView(self)
        self._web_view.setObjectName("MapLibreView")
        self._web_view.destroyed.connect(self._web_view_destroyed)
        profile = QWebEngineProfile(self)
        self._request_interceptor = _OfflineRequestInterceptor(self)
        profile.setUrlRequestInterceptor(self._request_interceptor)
        self._asset_handler = _LocalAssetHandler(self)
        profile.installUrlSchemeHandler(QByteArray(b"urbansim"), self._asset_handler)
        page = _LocalOnlyPage(profile, self._web_view)
        self._web_view.setPage(page)
        settings = page.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, False)
        self._stack.addWidget(self._web_view)
        self._stack.setCurrentWidget(self._loading_label)
        page.loadFinished.connect(self._on_page_loaded)

    def _on_data_ready(self, prepared: tuple) -> None:
        if self._shutting_down:
            return
        manifest, repository = prepared
        self.data_status = "Passed"
        LOGGER.info(
            "M7.3 map repository ready: %s; cache build %.3fs",
            manifest.get("feature_counts"), manifest.get("build_seconds"),
        )
        self._channel = QWebChannel(self._web_view.page())
        self._bridge = GeoFeatureBridge(repository, self._channel)
        self._bridge.set_ward_summary(getattr(self, "_ward_summary_json", "null"))
        self._bridge.feature_inspected.connect(self.feature_selected)
        self._bridge.selection_cleared.connect(self.selection_cleared)
        self._channel.registerObject("geoBridge", self._bridge)
        self._web_view.page().setWebChannel(self._channel)
        self._stack.setCurrentWidget(self._web_view)
        self._web_view.setUrl(QUrl("urbansim://app/index.html"))
        self.infrastructure_ready.emit((manifest["feature_counts"], repository.ward_coverage()))

    def _on_page_loaded(self, succeeded: bool) -> None:
        if self._shutting_down:
            return
        if not succeeded:
            self._show_error("MapLibre could not load the bundled offline map assets.")
            return
        self._stack.setCurrentWidget(self._web_view)
        self.page_status = "Passed"
        self.set_theme(self._theme)

    def _show_error(self, message: str) -> None:
        if self._shutting_down:
            return
        self.map_error = message
        if self.page_status != "Unavailable":
            if hasattr(self, "_bridge"):
                self.page_status = "Failed"
            else:
                self.data_status = "Failed"
        if not hasattr(self, "_bridge"):
            self.infrastructure_failed.emit(message)
        self._loading_label.setText(f"OFFLINE MAP UNAVAILABLE\n\n{message}\n\nSee the data placement steps in the desktop guide.")
        self._loading_label.setObjectName("MapError")
        self._loading_label.style().unpolish(self._loading_label)
        self._loading_label.style().polish(self._loading_label)
        self._stack.setCurrentWidget(self._loading_label)

    def begin_shutdown(self) -> None:
        self._shutting_down = True
        if self.web_view is not None:
            # The view owns the page. Dispose of both while their profile is alive.
            self.web_view.deleteLater()
        if self._worker is not None:
            self._worker.requestInterruption()
            self._worker.quit()

    def _web_view_destroyed(self) -> None:
        self._web_view = None
