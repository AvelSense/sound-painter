import traceback

from PyQt6 import QtWidgets
from pathlib import Path
import cv2
import numpy as np
from PyQt6.QtCore import Qt, QEvent, pyqtSignal
from PyQt6.QtGui import QPainter, QImage, QPixmap


class Cv2Displayer(QtWidgets.QWidget):
    """QWidget that displays an OpenCV (BGR) image with pan and zoom.

    The widget maintains a viewport into the full image defined by
    _image_display_limits = [min_x, min_y, max_x, max_y] in image-pixel coordinates.
    Middle-click-drag pans; scroll-wheel zooms centred on the cursor.
    Subclasses can override dropEvent to handle file drops.

    Emits image_moved after any pan or zoom operation.
    """

    image_moved = pyqtSignal()

    def __init__(self, parent=None):
        super(Cv2Displayer, self).__init__(parent)
        self._image = None
        self._pixmap = None
        self._pixmap_scaled = None
        self._image_filename = None
        self._image_size = None  # (width, height) of full image
        self._image_display_limits = None  # [min_x, min_y, max_x, max_y] of image displayed on GUI
        self._mouse_pos_limited = None  # [x_widget, y_widget, x_image, y_image], will stop at image borders
        self._mouse_pos_extended = None  # [x_widget, y_widget, x_image, y_image], can have values outside image
        self._drag_motion = None
        # Install an event filter to capture mouse events
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.installEventFilter(self)

    def convert_coords_image_to_gui(self, x, y):
        gui_min_x = (self.width() - self._pixmap_scaled.width()) // 2
        gui_min_y = (self.height() - self._pixmap_scaled.height()) // 2

        display_width = self._image_display_limits[2] - self._image_display_limits[0]
        display_height = self._image_display_limits[3] - self._image_display_limits[1]

        gui_x = (x - self._image_display_limits[0]) * self._pixmap_scaled.width() / display_width + gui_min_x
        gui_y = (y - self._image_display_limits[1]) * self._pixmap_scaled.height() / display_height + gui_min_y
        return gui_x, gui_y

    def convert_coords_gui_to_image(self, x, y, extended=True):
        # extended=True: coordinates may fall outside the image bounds (used for zoom math).
        # extended=False: coordinates are clamped to the image edges.
        gui_min_x = (self.width() - self._pixmap_scaled.width()) // 2
        gui_min_y = (self.height() - self._pixmap_scaled.height()) // 2
        if extended:
            gui_x = (x - gui_min_x) / self._pixmap_scaled.width()
            gui_y = (y - gui_min_y) / self._pixmap_scaled.height()
        else:
            gui_max_x = (self.width() + self._pixmap_scaled.width()) // 2
            gui_max_y = (self.height() + self._pixmap_scaled.height()) // 2
            gui_x = (min(max(gui_min_x, x), gui_max_x) - gui_min_x) / self._pixmap_scaled.width()
            gui_y = (min(max(gui_min_y, y), gui_max_y) - gui_min_y) / self._pixmap_scaled.height()

        display_width = self._image_display_limits[2] - self._image_display_limits[0]
        display_height = self._image_display_limits[3] - self._image_display_limits[1]
        image_x = gui_x * display_width + self._image_display_limits[0]
        image_y = gui_y * display_height + self._image_display_limits[1]
        return gui_x, gui_y, image_x, image_y

    def eventFilter(self, obj, event):
        if self._pixmap_scaled is not None:
            try:
                if event.type() == QEvent.Type.MouseMove:
                    self._mouse_pos_extended = self.convert_coords_gui_to_image(event.pos().x(), event.pos().y())

                    if self._drag_motion is not None:
                        self._drag_motion[2:] = self._mouse_pos_extended[2:]

                        delta_x = int(self._drag_motion[2] - self._drag_motion[0])
                        delta_y = int(self._drag_motion[3] - self._drag_motion[1])
                        min_x = self._image_display_limits[0] - delta_x
                        min_y = self._image_display_limits[1] - delta_y
                        max_x = self._image_display_limits[2] - delta_x
                        max_y = self._image_display_limits[3] - delta_y

                        if min_x < self._image_size[0] and min_y < self._image_size[1] \
                                and max_x > 0 and max_y > 0:
                            self._pixmap, *self._image_display_limits = self._generate_pixmap(
                                limits=[min_x, min_y, max_x, max_y])
                            self.update()

                if event.type() == QEvent.Type.Wheel:
                    img_min_x, img_min_y, img_max_x, img_max_y = self._image_display_limits
                    zoom_factor = 1 - 0.05 * np.sign(event.angleDelta().y())  # Zoom factor increases when zooming in
                    if img_max_x - img_min_x < 40 or img_max_y - img_min_y < 30:
                        zoom_factor = max(1, zoom_factor)
                    center_ratio_x = self._mouse_pos_extended[0]
                    center_ratio_y = self._mouse_pos_extended[1]

                    min_x = int(self._mouse_pos_extended[2] - center_ratio_x * zoom_factor * (img_max_x - img_min_x))
                    min_y = int(self._mouse_pos_extended[3] - center_ratio_y * zoom_factor * (img_max_y - img_min_y))
                    max_x = int(min_x + zoom_factor * (img_max_x - img_min_x))
                    max_y = int(min_y + zoom_factor * (img_max_y - img_min_y))

                    ratio_display = self.width() / self.height()
                    ratio_cropped = (img_max_x - img_min_x) / (img_max_y - img_min_y)

                    # After zoom the cropped region may no longer match the widget's aspect
                    # ratio, which would cause KeepAspectRatio to leave blank bars. Widen or
                    # tall the region to exactly fill the widget before regenerating.
                    if ratio_cropped < ratio_display:  # Could display more pixels horizontally
                        centre_x = (max_x + min_x) / 2
                        height = max_y - min_y
                        width = height * ratio_display
                        min_x = int(centre_x - width / 2)
                        max_x = int(centre_x + width / 2)

                    elif ratio_cropped > ratio_display:  # Could display more pixels vertically
                        centre_y = (max_y + min_y) / 2
                        width = max_x - min_x
                        height = width / ratio_display
                        min_y = int(centre_y - height / 2)
                        max_y = int(centre_y + height / 2)

                    if max_x - min_x > self._image_size[0] and max_y - min_y > self._image_size[1]:
                        min_x = 0
                        min_y = 0
                        max_x = self._image_size[0]
                        max_y = self._image_size[1]

                    self._pixmap, *self._image_display_limits = self._generate_pixmap(
                        limits=[min_x, min_y, max_x, max_y])
                    self.image_moved.emit()
                    self.update()

                elif event.type() == QEvent.Type.MouseButtonPress:
                    if event.button() == Qt.MouseButton.LeftButton:
                        button = "Left"
                    elif event.button() == Qt.MouseButton.RightButton:
                        button = "Right"
                    elif event.button() == Qt.MouseButton.MiddleButton:
                        # Store [start_x, start_y, current_x, current_y] in image coords.
                        # Duplicating the start position initialises current = start.
                        self._drag_motion = list(self._mouse_pos_extended[2:]) * 2

                elif event.type() == QEvent.Type.MouseButtonRelease:
                    if event.button() == Qt.MouseButton.LeftButton:
                        button = "Left"
                    elif event.button() == Qt.MouseButton.RightButton:
                        button = "Right"
                    elif event.button() == Qt.MouseButton.MiddleButton:
                        self._drag_motion = None
                        self.image_moved.emit()
            except Exception as e:
                traceback.print_exc()

        return super().eventFilter(obj, event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        md = event.mimeData()
        if md.hasUrls():
            for url in md.urls():
                if Path(url.toLocalFile()).suffix in ['.png', '.jpg', '.jpeg']:
                    self._image_filename = url.toLocalFile()
            event.acceptProposedAction()
        if self._image_filename is not None:
            self._image = cv2.imread(self._image_filename, cv2.IMREAD_UNCHANGED)
            self.load_cv2_image(self._image)

    def load_cv2_image(self, cv2_img, greyscale=False, limits=None):
        self._image = cv2_img
        self._image_size = (cv2_img.shape[1], cv2_img.shape[0])
        self._pixmap, *self._image_display_limits = self._generate_pixmap(greyscale=greyscale, limits=limits)
        self.update()

    def _generate_pixmap(self, limits=None, greyscale=False):  # limits = [min_x, min_y, max_x, max_y]
        img_origin = self._image
        if limits is None:
            min_x, min_y, max_x, max_y = 0, 0, img_origin.shape[1], img_origin.shape[0]
            display = img_origin
        else:
            min_x, min_y, max_x, max_y = limits
            img_min_x = max(min_x, 0)
            img_min_y = max(min_y, 0)
            img_max_x = min(max_x, img_origin.shape[1])
            img_max_y = min(max_y, img_origin.shape[0])

            cropped = np.array(img_origin[img_min_y:img_max_y, img_min_x:img_max_x])
            channels = 1 if greyscale else 3
            # Allocate the full requested region (which may extend outside the image) as
            # black zeros, then paste the valid crop into the correct offset position.
            display = np.zeros((max_y - min_y, max_x - min_x, channels), cropped.dtype)

            display[img_min_y - min_y:display.shape[0] - (max_y - img_max_y),
            img_min_x - min_x:display.shape[1] - (max_x - img_max_x),
            :] = cropped

        height, width, channel = display.shape

        bytesPerLine = width if greyscale else 3 * width
        qImg = QImage(display.data, width, height, bytesPerLine, QImage.Format.Format_Grayscale8) if greyscale \
            else QImage(display.data, width, height, bytesPerLine, QImage.Format.Format_BGR888)
        pixmap = QPixmap.fromImage(qImg)
        return pixmap, min_x, min_y, max_x, max_y

    def paintEvent(self, event):
        if self._pixmap is not None:
            painter = QPainter(self)
            # Scale while keeping aspect ratio
            self._pixmap_scaled = self._pixmap.scaled(
                self.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )

            # Center it in the widget
            x = (self.width() - self._pixmap_scaled.width()) // 2
            y = (self.height() - self._pixmap_scaled.height()) // 2

            painter.drawPixmap(x, y, self._pixmap_scaled)


if __name__ == "__main__":
    app = QtWidgets.QApplication([])
    window = QtWidgets.QMainWindow()
    window.setWindowTitle("Cv2Displayer")
    window.resize(800, 600)
    displayer = Cv2Displayer()
    window.setCentralWidget(displayer)

    image = np.zeros((600, 800, 1), dtype=np.uint8)
    image = cv2.putText(image, "Loading...", (200, 300),
                        cv2.FONT_HERSHEY_SIMPLEX, 3, 200, 2, cv2.LINE_AA)

    displayer.load_cv2_image(image, greyscale=True)

    window.show()
    app.exec()