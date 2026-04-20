#!/usr/bin/env -S uv run --script
from pathlib import Path

import cv2
from PyQt6 import uic, QtWidgets
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QMainWindow,
    QSpinBox,
    QVBoxLayout,
)

SCRIPT_DIR = Path(__file__).parent.absolute()

class SpectrogramImportDialog(QDialog):
    """Dialog that collects the acoustic parameters needed to import a spectrogram PNG.

    The image is read up-front to determine its pixel height, which is used to
    compute and preview the maximum displayable frequency as the user adjusts
    fmin and bins-per-octave.
    """

    def __init__(self, filename, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Import Spectrogram Parameters")

        img = cv2.imread(filename, cv2.IMREAD_GRAYSCALE)
        if img is None:
            raise ValueError(f"Cannot read image: {filename}")
        self._img_height = img.shape[0]

        form = QFormLayout()

        self._fmin_spin = QDoubleSpinBox()
        self._fmin_spin.setRange(1.0, 20000.0)
        self._fmin_spin.setValue(32.7)
        self._fmin_spin.setDecimals(1)
        self._fmin_spin.setSuffix(" Hz")
        form.addRow("Min frequency (fmin):", self._fmin_spin)

        self._bpo_spin = QSpinBox()
        self._bpo_spin.setRange(1, 120)
        self._bpo_spin.setValue(24)
        form.addRow("Bins per octave:", self._bpo_spin)

        self._fmax_label = QLabel()
        form.addRow("Max frequency (computed):", self._fmax_label)

        self._sr_spin = QSpinBox()
        self._sr_spin.setRange(1000, 192000)
        self._sr_spin.setValue(44100)
        self._sr_spin.setSuffix(" Hz")
        form.addRow("Sample rate:", self._sr_spin)

        self._duration_spin = QDoubleSpinBox()
        self._duration_spin.setRange(0.01, 3600.0)
        self._duration_spin.setValue(10.0)
        self._duration_spin.setDecimals(2)
        self._duration_spin.setSuffix(" s")
        form.addRow("Duration:", self._duration_spin)

        self._db_min_spin = QDoubleSpinBox()
        self._db_min_spin.setRange(-200.0, 0.0)
        self._db_min_spin.setValue(-80.0)
        self._db_min_spin.setDecimals(1)
        self._db_min_spin.setSuffix(" dB")
        form.addRow("Min dB:", self._db_min_spin)

        self._db_max_spin = QDoubleSpinBox()
        self._db_max_spin.setRange(-100.0, 100.0)
        self._db_max_spin.setValue(0.0)
        self._db_max_spin.setDecimals(1)
        self._db_max_spin.setSuffix(" dB")
        form.addRow("Max dB:", self._db_max_spin)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout()
        layout.addLayout(form)
        layout.addWidget(buttons)
        self.setLayout(layout)

        self._fmin_spin.valueChanged.connect(self._update_fmax)
        self._bpo_spin.valueChanged.connect(self._update_fmax)
        self._update_fmax()

    def _update_fmax(self):
        # fmax = fmin * 2^(image_height_in_bins / bins_per_octave)
        # i.e. the frequency reached after stepping image_height semitone-bins up from fmin.
        fmax = self._fmin_spin.value() * 2 ** (self._img_height / self._bpo_spin.value())
        self._fmax_label.setText(f"{fmax:.1f} Hz")

    def get_params(self):
        return {
            'fmin': self._fmin_spin.value(),
            'bins_per_octave': self._bpo_spin.value(),
            'sample_rate': float(self._sr_spin.value()),
            'duration': self._duration_spin.value(),
            'db_min': self._db_min_spin.value(),
            'db_max': self._db_max_spin.value(),
        }


class MainWindow(QMainWindow):
    export_sound = pyqtSignal(str)
    export_spectrogram = pyqtSignal(str)

    def __init__(self, controller):
        super().__init__()
        uic.loadUi(f"{SCRIPT_DIR}/interface/main_window.ui", self)
        self.label_brush_size.set_orientation("vertical_top_to_bottom")
        self.label_brush_transparency.set_orientation("vertical_bottom_to_top")
        self._connect_signals()
        self.show()
        self.controller = controller

    def _connect_signals(self):
        self.button_import_sound.pressed.connect(lambda: self._open_file(import_type="audio"))
        self.slider_brush_size.valueChanged.connect(self._set_brush_size)
        self.slider_brush_transparency.valueChanged.connect(self._set_brush_transparency)
        self.button_export.pressed.connect(self._export_sound_file)
        self.export_sound.connect(self.viz_spectrogram.analyser.save_modified_audio)
        self.export_spectrogram.connect(self.viz_spectrogram.analyser.export_spectrogram)

    def _open_file(self, import_type):
        # type_filter = "Audio Files (*.wav *.mp3 *.flac);;Spectrogram (*.png)" if import_type == "audio"\
        #     else "Spectrogram (*.png);;Audio Files (*.wav *.mp3 *.flac)"
        type_filter = "Audio Files (*.wav *.mp3 *.flac)"
        filename, in_type = QtWidgets.QFileDialog.getOpenFileName(self,
                                                         "Open Sound File",
                                                         filter=type_filter)
        if filename:
            # QFileDialog returns the selected filter string, not just the extension.
            # Checking for "mp3" catches "Audio Files (*.wav *.mp3 *.flac)"; "png" catches the image filter.
            if "mp3" in in_type:
                self.viz_spectrogram.display_waiting_screen()
                self.viz_spectrogram.soundfile = filename
                self.viz_spectrogram.request_analysis.emit(filename)
            elif "png" in in_type:
                dialog = SpectrogramImportDialog(filename, self)
                if dialog.exec() == QDialog.DialogCode.Accepted:
                    p = dialog.get_params()
                    self.viz_spectrogram.display_waiting_screen()
                    self.viz_spectrogram.import_spectrogram.emit(
                        filename, p['fmin'], p['bins_per_octave'],
                        p['sample_rate'], p['duration'], p['db_min'], p['db_max'],
                    )

    def _export_sound_file(self):
        outfile = Path(self.viz_spectrogram.soundfile)
        outfile = outfile.with_stem(outfile.stem + "_painted")
        filename, out_type = QtWidgets.QFileDialog.getSaveFileName(self,
                                                                   "Save Sound File",
                                                                   str(outfile),
                                                                   # "Audio Files (*.wav *.mp3 *.flac);;Images (*.png)"
                                                                   "Audio Files (*.wav *.mp3 *.flac)"
                                                                   )
        print(filename, out_type)
        if "mp3" in out_type:
            self.export_sound.emit(filename)
        if "png" in out_type:
            self.export_spectrogram.emit(filename)

    def _set_brush_transparency(self, transparency):
        self.viz_spectrogram.analyser.set_brush_transparency(int(transparency))
        self.display_brush_transparency.setText(f"{int(transparency)}")

    def _set_brush_size(self, size):
        self.viz_spectrogram.analyser.set_brush_size(int(size))
        self.display_brush_size.setText(f"{int(size)}")

    def closeEvent(self, event):
        self.controller.close()
        event.accept()
        print("Program terminated.")


class Controller:
    def __init__(self):
        self.app = QApplication([])
        self.view = MainWindow(self)

        self.app.exec()

    def close(self):
        pass


if __name__ == "__main__":
    import sys
    import traceback


    def global_exception_handler(exctype, value, tb):
        print("Uncaught Exception:", exctype, value)
        traceback.print_tb(tb)
        sys.exit(1)


    sys.excepthook = global_exception_handler
    recorder = Controller()