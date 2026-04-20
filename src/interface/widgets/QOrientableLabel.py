
from PyQt6.QtWidgets import QLabel
from PyQt6.QtGui import QPainter


class QOrientableLabel(QLabel):
    """QLabel that can be rendered horizontally or vertically.

    Orientation values: "horizontal", "vertical_top_to_bottom", "vertical_bottom_to_top".
    """

    def __init__(self, parent=None, text=None):
        if text is None:
            super().__init__(parent=parent)
        else:
            super().__init__(text=text, parent=parent)
        self._orientation = "horizontal"

    def sizeHint(self):
        sh = super().sizeHint()
        if self._orientation != "horizontal":
            sh = sh.transposed()
        return sh

    def paintEvent(self, event):
        painter = QPainter(self)

        # Rotate the painter's coordinate system so text renders along the vertical axis.
        # The translation moves the origin to the new top-left corner after rotation.
        if self._orientation == "vertical_top_to_bottom":
            painter.translate(self.width(), 0)
            painter.rotate(90)
        elif self._orientation == "vertical_bottom_to_top":
            painter.translate(0, self.height())
            painter.rotate(-90)

        # After rotation the logical width/height are swapped, so transpose the rect.
        rect = self.rect().transposed() if self._orientation != "horizontal" else self.rect()
        painter.drawText(rect, self.alignment(), self.text())

    def orientation(self):
        return self._orientation

    def set_orientation(self, orientation):
        self._orientation = orientation


if __name__ == '__main__':
    from PyQt6.QtWidgets import (
        QMainWindow,
        QApplication,
        QWidget,
        QVBoxLayout
    )


    class Window(QMainWindow):
        def __init__(self):
            super(Window, self).__init__(None)
            self.resize(500, 500)
            self.setWindowTitle('Vertical Label')
            self.setStyleSheet("background:#007AC3;")

            self.widget = QOrientableLabel(text="Some vertical text", parent=self)
            main_container = QWidget()
            self.setCentralWidget(main_container)

            mainLayout = QVBoxLayout()
            main_container.setLayout(mainLayout)
            mainLayout.addWidget(self.widget)


    app = QApplication([])
    window = Window()
    window.show()

    window.widget.set_orientation("vertical_bottom_to_top")

    app.exec()