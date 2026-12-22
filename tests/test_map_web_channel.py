"""
The real map page and its web channel (BACKLOG I1).

Loads ``leaflet/map.html`` in the map tab's ``QWebEngineView`` and calls Python from JavaScript, so
a Qt update or a change of the binding cannot break the bridge unnoticed. Runs in a subprocess: a
crash of the browser engine must not take the test session down. No network access is needed.
"""

import json
import os
import subprocess
import sys

import pytest

_SCRIPT = """
import json, os, sys
from pathlib import Path
from PySide6 import QtWebEngineWidgets  # before the QApplication
from PySide6.QtCore import QEventLoop, QTimer, QUrl
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)
import districtheatingsim
from districtheatingsim.gui.LeafletTab.leaflet_tab import VisualizationTabView


def wait_until(condition, timeout_ms=60000):
    loop, poll = QEventLoop(), QTimer()
    poll.timeout.connect(lambda: condition() and loop.quit())
    poll.start(50)
    QTimer.singleShot(timeout_ms, loop.quit)
    loop.exec()
    if not condition():
        raise SystemExit("timeout")


view = VisualizationTabView()
page = view.web_view.page()
loaded, received = [], {}
view.web_view.loadFinished.connect(lambda ok: loaded.append(ok))
view.web_view.setUrl(QUrl.fromLocalFile(str(Path(districtheatingsim.__file__).parent / "leaflet" / "map.html")))
wait_until(lambda: loaded)


def js(code):
    result = []
    page.runJavaScript(code, lambda value: result.append(value))
    wait_until(lambda: result)
    return result[0]


wait_until(lambda: js("typeof window.pywebview") == "object")
receiver = view.geoJsonReceiver
receiver.coordinate_picked.connect(lambda lat, lon: received.update(coordinate=[lat, lon]))
receiver.polygon_drawn.connect(lambda polygon: received.update(polygon=polygon))
receiver.polygon_ready.connect(lambda: received.update(ready=True))
js("window.pywebview.receiveCoordinateFromMap(51.15, 14.98); 1")
js("window.pywebview.receivePolygonFromMap(JSON.stringify({type: 'Feature', properties: {name: 'Görlitz'}})); 1")
js("window.pywebview.polygonReadyForCapture(); 1")
wait_until(lambda: len(received) == 3)
received["loaded"] = loaded
received["map"] = js("typeof window.map")
received["no_polygon"] = bool(js("(function() { return null; })()"))
print("RESULT:" + json.dumps(received), flush=True)
os._exit(0)  # skip the browser teardown, it is not under test
"""


@pytest.mark.slow
def test_map_page_loads_and_calls_python():
    env = {
        **os.environ,
        "QT_QPA_PLATFORM": "offscreen",
        "PYTHONIOENCODING": "utf-8",
        "QTWEBENGINE_DISABLE_SANDBOX": "1",  # CI containers do not allow Chromium's sandbox
        "QTWEBENGINE_CHROMIUM_FLAGS": '--disable-gpu --host-resolver-rules="MAP * ~NOTFOUND"',
    }
    result = subprocess.run(
        [sys.executable, "-c", _SCRIPT], capture_output=True, text=True, encoding="utf-8", env=env, timeout=180
    )
    lines = [line for line in result.stdout.splitlines() if line.startswith("RESULT:")]
    assert lines, f"exit code {result.returncode}\n{result.stdout}\n{result.stderr}"
    assert json.loads(lines[0].removeprefix("RESULT:")) == {
        "loaded": [True],
        "map": "object",
        "coordinate": [51.15, 14.98],
        "polygon": {"type": "Feature", "properties": {"name": "Görlitz"}},
        "ready": True,
        "no_polygon": False,
    }
