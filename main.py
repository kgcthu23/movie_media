import sys
import qdarkstyle
from PyQt6.QtWidgets import QApplication, QMessageBox

# Import the main window
from ui_main import MediaManager

def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(qdarkstyle.load_stylesheet_pyqt6())
    
    try:
        window = MediaManager()
        window.show()
        sys.exit(app.exec())
    except Exception as e:
        QMessageBox.critical(None, "Fatal Error", f"Application failed to start: {str(e)}")
        sys.exit(1)

if __name__ == '__main__':
    main()