"""
Main entry point for the DistrictHeatingSim application.

This module provides a PySide6-based GUI application for planning and optimizing
district heating networks. It implements the Model-View-Presenter (MVP) pattern
with clear separation between data management, business logic, and user interface.

:author: M.Eng. Jonas Pfeiffer

The application provides:

    - Project management with variant support
    - Building heat demand calculation using BDEW profiles
    - Network generation from GIS data (OpenStreetMap)
    - Thermohydraulic simulation with pandapipes
    - Heat generator sizing and economic analysis
    - Multi-variant comparison

Architecture:

    - **Model**: ProjectConfigManager, DataManager, ProjectFolderManager
    - **View**: HeatSystemDesignGUI (main window with tab-based interface)
    - **Presenter**: HeatSystemPresenter (coordinates business logic)

.. note::
    The application uses time-based theme selection (light/dark mode) and
    supports Windows taskbar integration when available.
"""

import logging
import os
import sys
import warnings


def _replace_missing_streams():
    """
    Give the no-console exe a stdout and stderr that discard everything.

    There both are ``None``, and third-party code that writes to them fails, e.g. the progress bar
    (tqdm) of the pandapower time series: "'NoneType' object has no attribute 'write'".
    """
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))  # noqa: SIM115 - open until exit


# At import time, so that it also applies to the worker processes of the parallel time series.
_replace_missing_streams()

# Filter must precede the heavy PySide6/GUI imports to suppress their import-time
# DeprecationWarnings, so these imports are intentionally below it (noqa: E402).
warnings.filterwarnings("ignore", category=DeprecationWarning)

from PySide6 import QtWebEngineWidgets  # noqa: E402, F401 - must be imported before the QApplication exists
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from districtheatingsim.gui.MainTab.main_data_manager import (  # noqa: E402
    DataManager,
    ProjectConfigManager,
    ProjectFolderManager,
)
from districtheatingsim.gui.MainTab.main_presenter import HeatSystemPresenter  # noqa: E402
from districtheatingsim.gui.MainTab.main_view import HeatSystemDesignGUI  # noqa: E402
from districtheatingsim.utilities.logging_setup import configure_logging  # noqa: E402
from districtheatingsim.utilities.utilities import get_stylesheet_based_on_time, handle_global_exception  # noqa: E402

logger = logging.getLogger("districtheatingsim")


def _configure_stdio_encoding():
    """Force UTF-8 on stdout/stderr.

    Log messages emit non-ASCII characters (``°C``, ``Δh``, German umlauts). On
    Windows the default console codepage is cp1252, where those characters raise
    ``UnicodeEncodeError`` — which previously crashed e.g. the diameter
    optimization mid-run (when it still printed). Reconfiguring to UTF-8 with a
    replacing error handler keeps console output robust regardless of the codepage.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
        except (AttributeError, ValueError):
            # Stream is not reconfigurable (e.g. replaced by a test runner).
            pass


def main():
    """
    Initialize and launch the DistrictHeatingSim application.

    This function sets up the Qt application, initializes all managers (config,
    data, folder), creates the main GUI window, connects the MVP components,
    applies the theme, and starts the event loop.

    :raises SystemExit: Normal application termination
    :raises Exception: Caught by global exception handler for user-friendly error reporting

    .. note::
        Windows-specific taskbar integration is applied if available but
        fails gracefully on other platforms.
    """
    # Make console output robust against the Windows cp1252 console codepage
    _configure_stdio_encoding()

    # Console (if any) + rotating log file in %LOCALAPPDATA%\DistrictHeatingSim\logs
    log_file = configure_logging()
    logger.info("DistrictHeatingSim started (log file: %s)", log_file)

    # Configure global exception handling for user-friendly error reporting
    sys.excepthook = handle_global_exception

    # Initialize Qt application with Fusion style for consistent appearance
    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    # German "OK/Abbrechen/Ja/Nein", file dialogs and file tree headers (UT-M2)
    from districtheatingsim.gui.qt_translation import install_german_qt_translation

    install_german_qt_translation(app)

    # Configure Windows-specific taskbar integration for professional appearance
    try:
        import ctypes

        # Set unique application ID for proper Windows taskbar grouping
        myappid = "districtheatingsim.main.1.0"
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
    except (ImportError, Exception):
        pass  # Non-Windows or unavailable — graceful fallback

    # Initialize the core application managers with proper dependency injection
    config_manager = ProjectConfigManager()
    folder_manager = ProjectFolderManager(config_manager)
    data_manager = DataManager()

    # Create the main GUI window with manager dependencies
    view = HeatSystemDesignGUI(folder_manager, data_manager)

    # Initialize the presenter and establish MVP connections
    presenter = HeatSystemPresenter(view, folder_manager, data_manager, config_manager)
    view.set_presenter(presenter)

    # Apply time-based theme for optimal user experience
    theme_path = get_stylesheet_based_on_time()
    view.applyTheme(theme_path)

    # Load initial application data for immediate availability
    view.updateTemperatureData()
    view.updateHeatPumpData()

    # Configure window display with proper timing to ensure complete initialization
    QTimer.singleShot(0, lambda: view.showMaximized())
    QTimer.singleShot(0, lambda: view.update_project_folder_label(folder_manager.variant_folder))

    # Start the application event loop and handle clean shutdown
    exit_code = app.exec()
    sys.exit(exit_code)


if __name__ == "__main__":
    import multiprocessing

    # Worker processes of the parallel time series (spawn) re-run this entry point in a frozen
    # exe; freeze_support lets them start as workers instead of opening another GUI (BACKLOG G2).
    multiprocessing.freeze_support()

    # Check if stdin is available (console window exists)
    has_console = sys.stdin is not None and hasattr(sys.stdin, "fileno")

    try:
        if has_console:
            print("DistrictHeatingSim wird gestartet...")
            print("-" * 80)
        main()
    except Exception:
        # Goes to the console and the log file (the traceback is also printed by the logging
        # "last resort" handler if the error happened before logging was configured).
        logger.critical("FEHLER BEIM START DER ANWENDUNG", exc_info=True)
        if has_console:
            print("\nDrücken Sie ENTER zum Beenden...")
            try:
                input()
            except Exception:
                pass
        sys.exit(1)
    finally:
        # Keep console open when console window exists (debug builds, development)
        if has_console:
            print("\n" + "=" * 80)
            print("Drücken Sie ENTER zum Beenden der Konsole...")
            try:
                input()
            except Exception:
                pass
