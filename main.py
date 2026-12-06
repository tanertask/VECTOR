import sys
from PySide6.QtWidgets import QApplication
from ari.gui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("ARI CNC VECTOR")
    from ari.gui.theme import apply_theme
    apply_theme(app)
    w = MainWindow()
    w.show()
    if len(sys.argv) > 1:
        w.open_image(sys.argv[1])
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
