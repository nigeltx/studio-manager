"""Start the app: python -m sm"""
import logging
import sys


def main() -> int:
    if len(sys.argv) >= 3 and sys.argv[1] == "--selftest":     # the clean-PC check run by the release workflow
        from sm.selftest import run
        return run(sys.argv[2])
    from sm import APP_NAME, __version__
    from sm.logs import install_excepthook, setup
    setup()
    logging.getLogger("sm").info("Starting %s %s", APP_NAME, __version__)
    install_excepthook()
    from PySide6.QtWidgets import QApplication
    from sm.settings import Settings
    from sm.ui.main_window import MainWindow
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    from sm.ui.style import no_blue
    no_blue(app)        # the selection, the stripes and the sliders in grey, not Fusion's blue
    import os
    from PySide6.QtGui import QIcon
    from sm.selftest import data_file
    icon = data_file("icon.png")
    if os.path.exists(icon):
        app.setWindowIcon(QIcon(icon))
    # Watches the window from outside and writes every thread's stack to the log if it stops answering, which
    # is the only way to see what a frozen window is stuck on. Silent unless something is wrong.
    from sm.stuck import UiPulse
    pulse = UiPulse().start()
    w = MainWindow(Settings.load())
    w.show()
    w.updates.start()           # checks GitHub for a new version, as set in Settings or Help ▾ › Update settings
    try:
        return app.exec()
    finally:
        pulse.stop()


if __name__ == "__main__":
    sys.exit(main())
