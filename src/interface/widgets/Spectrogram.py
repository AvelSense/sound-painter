from pathlib import Path
import cv2
import numpy as np
import soundfile as sf
import librosa
from PyQt6.QtCore import QEvent, Qt, QObject, pyqtSignal, QThread, pyqtSlot
from PyQt6.QtGui import QPainter

from interface.widgets.Cv2Displayer import Cv2Displayer

# TODO: export processing/done icon
# TODO: Save as project (store sound, mask, maybe some settings)
# TODO: Undo / redo options
# TODO: Brush should add/remove dB instead of multiplicating mask
# TODO: Option to set brush size in Hz/s (variable ellipse) or pixels (fixed circular, current implementation)
# TODO: Option to update spectrogram by sound reconstruction
#  (currently: image multiplication with mask, close to but not actual output)
# TODO: Python input written by user to manipulate spectrogram as CV2 image (blur, threshold, morphological transforms)

# TODO: current max size for spectrogram is 32765 px wide (due to cv2 remap for log display).
#  With 48kHz audio sample rate, this is 174.74 s (8387559 samples). And application will become laggy if the file is
#  big. Need to find a way to handle big files more efficiently.

# TODO: first analysis / display is way slower than subsequent ones, no idea why.

class Spectrogram(Cv2Displayer):
    """Cv2Displayer subclass that visualises and edits a sound file's spectrogram.

    An Analyser instance runs on a background QThread and does all the heavy DSP
    work (STFT, log-frequency remapping, mask painting, audio reconstruction).
    Communication with the Analyser happens mainly through Qt signals to keep
    the GUI thread responsive.

    Left-click drag paints a transparency mask onto the spectrogram.
    Middle-click drag and scroll wheel pan/zoom (inherited from Cv2Displayer).
    """

    request_analysis = pyqtSignal(str)
    import_spectrogram = pyqtSignal(str, float, int, float, float, float, float)
    request_image = pyqtSignal(list, tuple)
    request_paint = pyqtSignal(float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.soundfile = None
        self._mouse_pos = None
        self._drawing = False
        self._loading = True
        self._export_pending = False
        self._pending_export_args = None
        self._thread = QThread()
        self.analyser = Analyser()
        self.analyser.moveToThread(self._thread)
        self.request_analysis.connect(self.analyser.analyse_soundfile)
        self.import_spectrogram.connect(self.analyser.import_spectrogram)
        self.request_image.connect(self.analyser.export_tfr)
        self.request_paint.connect(self.analyser.paint_mask)
        self.image_moved.connect(self._update_after_motion)
        self.analyser.new_image.connect(self._regenerate)
        self._thread.start()

        image = np.zeros((600, 800, 1), dtype=np.uint8)
        image = cv2.putText(image, "Drop a .flac,", (150, 200),
                            cv2.FONT_HERSHEY_SIMPLEX, 3, 200,
                            2, cv2.LINE_AA)
        image = cv2.putText(image, ".mp3 or.wav", (150, 300),
                            cv2.FONT_HERSHEY_SIMPLEX, 3, 200,
                            2, cv2.LINE_AA)
        image = cv2.putText(image, "file here", (150, 400),
                            cv2.FONT_HERSHEY_SIMPLEX, 3, 200,
                            2, cv2.LINE_AA)

        self.load_cv2_image(image, greyscale=True)

    def eventFilter(self, obj, event):
        if not self._loading and self._pixmap_scaled is not None:
            if event.type() in [QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease]:
                x, y = self.convert_coords_gui_to_image(event.pos().x(), event.pos().y())[2:4]
            if event.type() == QEvent.Type.MouseMove:
                self._mouse_pos = (x, y)
                if self._drawing:
                    # self.request_paint.emit(x, y) # Waaay too slow
                    self.analyser.paint_mask(x, y)
                self._request_image(self._image_display_limits, (x, y))
            elif event.type() == QEvent.Type.MouseButtonPress:
                if event.button() == Qt.MouseButton.LeftButton:
                    self.analyser.paint_mask(x, y, point=True)
                    self._drawing = True
                    self._request_image(self._image_display_limits, (x, y))
            elif event.type() == QEvent.Type.MouseButtonRelease:
                if event.button() == Qt.MouseButton.LeftButton:
                    self.analyser.paint_mask(x, y)  # End the current line
                    self._drawing = False
                    # Warp the mask back to linear frequency space only on release,
                    # not on every mouse-move, to avoid cumulative interpolation errors.
                    self.analyser.update_warped_mask()
                    self._request_image(self._image_display_limits, (x, y))
            return super().eventFilter(obj, event)
        # While loading, delegate unhandled events up to the parent widget
        return super().parent().eventFilter(obj, event)

    def dropEvent(self, event):
        md = event.mimeData()
        if md.hasUrls():
            for url in md.urls():
                if Path(url.toLocalFile()).suffix in ['.wav', '.mp3', '.flac']:
                    self.soundfile = url.toLocalFile()
                    print(self.soundfile)
            event.acceptProposedAction()
        if self.soundfile is not None:
            self.display_waiting_screen()
            self.request_analysis.emit(self.soundfile)

    def _update_after_motion(self):
        self._request_image(self._image_display_limits, (-1, -1))

    def _request_image(self, limits, cursor):
        """Throttle export_tfr: at most 1 call in-flight + 1 pending (latest wins)."""
        if self._export_pending:
            self._pending_export_args = (limits, cursor)
        else:
            self._export_pending = True
            self.request_image.emit(limits, cursor)

    @pyqtSlot(np.ndarray)
    def _regenerate(self, tf_representation):
        self._loading = False
        # On the very first export after a new file is loaded (new_analysis is True)
        # reset the viewport to show the full image; otherwise keep the current zoom.
        self.load_cv2_image(tf_representation,
                            limits=None if self.analyser.new_analysis else self._image_display_limits,
                            # greyscale=True
                            )
        self._export_pending = False
        if self._pending_export_args is not None:
            args = self._pending_export_args
            self._pending_export_args = None
            self._request_image(*args)

    def display_waiting_screen(self):
        self._loading = True
        image = np.zeros((600, 800, 1), dtype=np.uint8)
        image = cv2.putText(image, "Loading...", (200, 300),
                            cv2.FONT_HERSHEY_SIMPLEX, 3, 200,
                            2, cv2.LINE_AA)
        self.load_cv2_image(image, greyscale=True)

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self._loading and self._pixmap_scaled is not None:
            painter = QPainter(self)
            self._update_axes(painter, self._image_display_limits)

    def _update_axes(self, painter, limits_extended):  # limits = [min_x, min_y, max_x, max_y]
        min_x = max(0, limits_extended[0])
        min_y = max(0, limits_extended[1])
        max_x = min(limits_extended[2], self.analyser.tf_representation.shape[1])
        max_y = min(limits_extended[3], self.analyser.tf_representation.shape[0])
        full_h, full_w = self.analyser.tf_representation.shape[:2]
        full_duration = self.analyser.nb_samples / self.analyser.sample_rate
        time_limits = self.analyser.display_times[[min_x, max_x - 1]]
        freq_limits = self.analyser.display_freqs[[max_y - 1, min_y]] # min, max are in image perspective, top-down

        scales = list(range(int(np.log2(freq_limits[0]/440)+3), int(np.log2(freq_limits[1]/440)+3)+2))
        for scale in scales:
            tones = {'A': 9}
            if freq_limits[1] / freq_limits[0] < 4: # Less than 2 octaves
                tones.update({'C': 0, 'E': 4, 'G': 7})
            for tone, tone_index in tones.items():
                f = 440 * 2**((scale-3)+(tone_index-9)/12)
                y_image = self.analyser.freq_to_row_map(f)
                x_gui, y_gui = map(round, self.convert_coords_image_to_gui(min_x, y_image))
                painter.drawLine(x_gui, y_gui, x_gui + 5, y_gui)
                painter.drawText(x_gui +2, y_gui-10, 100, 20,
                                 Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                                 f"{tone}{scale} {f:.0f} Hz")

        match span:= time_limits[1] - time_limits[0]:
            case _ if span < 4:
                time_resolution = 0.1
            case _ if span < 30:
                time_resolution = 1
            case _ if span < 60:
                time_resolution = 5
            case _ if span < 120:
                time_resolution = 10
            case _:
                time_resolution = 30

        x_gui, y_gui = map(round, self.convert_coords_image_to_gui(0, max_y))
        painter.translate(0, y_gui)
        for t in np.arange(time_resolution *(time_limits[0]//time_resolution), time_limits[1], time_resolution):
            x_image = t * full_w / full_duration
            x_gui, y_gui = map(round, self.convert_coords_image_to_gui(x_image, max_y))

            painter.translate(x_gui, 0)
            painter.drawLine(0, 0, 0, -5)
            painter.translate(-10, -20)
            painter.rotate(-45)
            painter.drawText(0, 0, 100, 20,
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                             f"{t:.2f} s")
            painter.rotate(45)
            painter.translate(10, 20)
            painter.translate(-x_gui, 0)

    def closeEvent(self, event):
        self._thread.quit()
        self._thread.wait()
        super().closeEvent(event)


class Analyser(QObject):
    """Runs DSP operations on a background thread and emits new_image when ready.

    Workflow:
      1. analyse_soundfile() loads audio, computes the STFT, and builds the log-frequency
         time-frequency representation (TFR).
      2. paint_mask() lets the user erase frequency bands by drawing on a mask image.
      3. export_tfr() composites TFR × mask and emits the result as new_image.
      4. save_modified_audio() reconstructs audio from the masked STFT and writes a file.
    """

    new_image = pyqtSignal(np.ndarray)

    def __init__(self):
        super().__init__()
        self._S = None
        self._S_phase = None
        self._S_db = None
        self.sample_rate = None
        self.nb_samples = None
        self.tf_representation = None
        self.display_times = None
        self._time_to_row_map = None
        self.display_freqs = None
        self._row_to_freq_map = None
        self.freq_to_row_map = None
        self._row_log_to_linear = None
        self._frequency_max = None
        self._frequency_min = 20.0
        self._mask_log_space = None  # binary mask for editing (255 = keep, 0 = erase)
        # Three-state flag used to reset the viewport after a new file is loaded:
        #   None  → analysis just finished, export_tfr not yet called
        #   True  → first export_tfr call after analysis (Spectrogram resets viewport)
        #   False → subsequent calls (Spectrogram preserves current zoom/pan)
        self.new_analysis = None
        self._brush_size = 10
        self._brush_transparency = 0
        self._painting_line_from = None
        self._previous_limits = None

    def set_brush_size(self, brush_size):
        self._brush_size = int(brush_size)

    def set_brush_transparency(self, brush_transparency):
        # brush_transparency is 0–100 (% erased). Convert to a mask pixel value where
        # 255 = fully keep and 0 = fully erase, so transparency 100 → pixel 0.
        self._brush_transparency = 255 - int(round(255 * brush_transparency / 100))

    @pyqtSlot(str)
    def analyse_soundfile(self, filename):
        if Path(filename).suffix in ['.wav', '.mp3', '.flac']:
            signal, sample_rate = librosa.load(filename, sr=None)
            self.sample_rate = sample_rate
            self.nb_samples = len(signal)
            self._frequency_max = self.sample_rate / 2
            self._S = librosa.stft(signal,
                                   # The number of samples per FFT window, Large n_fft → sharper in frequency, blurrier in time.
                                   n_fft=4096,
                                   # The step size (in samples) between consecutive FFT windows.
                                   # Small hop_length → more frames, smoother time detail, but larger output array.
                                   hop_length=256)

            self._S_phase = np.angle(self._S)
            self._S_db = librosa.amplitude_to_db(np.abs(self._S))

            # Prepare log conversions
            h, w = self._S_db.shape
            full_duration = self.nb_samples / self.sample_rate
            self.display_times = np.arange(w) * full_duration / w
            self._time_to_row_map = lambda t: t * self.sample_rate
            fmax = self._frequency_max
            fmin = self._frequency_min  # lowest displayed frequency (Hz)
            i = np.arange(h, dtype=np.float32)  # row numbers. At this point, lower rows store lower frequencies.
            # We want to map the frequencies in the STFT to the frequencies in the log-scale display,
            # with lower rows (top of image) storing highest frequencies.
            self._row_to_freq_map = lambda y: fmax * (fmin / fmax) ** (y / (h - 1))  # Row index to frequency (log scale)
            self.freq_to_row_map = lambda f: (h - 1) * np.log(f / fmax) / np.log(fmin / fmax) # Opposite transformation
            self.display_freqs = self._row_to_freq_map(i)  # Frequencies that the new rows (log scale) will store.
            self._row_log_to_linear = ((h - 1) * self.display_freqs / fmax)  # display (log scale) row → linear STFT row
            # e.g. _row_log_to_linear[0] = h-1 → top row of the new image stores bottom row of the original STFT image.
            #  _row_log_to_linear[h - 1] = fmin * (h-1)/fmax → bottom row of the new image stores row closest to fmin.

            # Start with no modifications
            self._generate_tfr()
            self._mask_log_space = np.full(self.tf_representation.shape[:2], 255, dtype=np.uint8)
            self.new_analysis = None

            # Display first-time
            self.export_tfr()

    def _generate_tfr(self):
        """Time Frequency Representation as CV2 image, with log frequency scale."""
        S_db = self._S_db
        img = 255 * (S_db - S_db.min()) / (S_db.max() - S_db.min())
        img = img.astype(np.uint8)
        img_log = self._convert_linear_to_log(img)
        img_color = cv2.applyColorMap(img_log, cv2.COLORMAP_MAGMA)
        self.tf_representation = img_color

    @pyqtSlot(float, float)
    def paint_mask(self, x, y, point=False):
        x, y = int(x), int(y)
        if point:
            cv2.circle(self._mask_log_space, (x, y),
                       self._brush_size // 2 + 1, self._brush_transparency, -1)  # zero out spectrogram where painted
        elif self._painting_line_from is not None:
            cv2.line(self._mask_log_space, self._painting_line_from, (x, y),
                     self._brush_transparency, self._brush_size)  # zero out spectrogram where painted
        self._painting_line_from = (x, y)

    @pyqtSlot(list, tuple)
    def export_tfr(self, limits=None, cursor=(np.inf, np.inf)):
        mask_3ch = cv2.cvtColor(self._mask_log_space, cv2.COLOR_GRAY2BGR)
        image = cv2.multiply(self.tf_representation, mask_3ch, scale=1.0 / 255.0)  # optimised to avoid type conversions

        if self.new_analysis is None:
            self.new_analysis = True
        elif self.new_analysis:
            self.new_analysis = False

        if self._previous_limits is None or self._previous_limits != limits:
            self._previous_limits = limits

        if cursor[0] != np.inf:
            x, y = int(cursor[0]), int(cursor[1])
            cv2.circle(image, (x, y), self._brush_size // 2 + 1, (255, 0, 0), 1)

        # self.new_image.emit(mask_3ch)
        self.new_image.emit(image)

    def update_warped_mask(self):
        mask_linear = self._compute_mask_linear_space()
        self._mask_log_space = self._convert_linear_to_log(mask_linear)

    def _compute_mask_linear_space(self):
        h, w = self._mask_log_space.shape
        # Inverse-remap mask from log-display space to linear STFT space.
        # log_freq_map is decreasing (row 0 ≈ h-1, row h-1 ≈ 0); reverse for np.interp.
        inv_map = np.interp(np.arange(h, dtype=np.float32),
                            self._row_log_to_linear[::-1],
                            np.arange(h - 1, -1, -1, dtype=np.float32))
        src_rows = np.tile(inv_map[:, np.newaxis].astype(np.float32), (1, w))
        src_cols = np.tile(np.arange(w, dtype=np.float32)[np.newaxis, :], (h, 1))
        # mask_2d = self._mask_log_space.astype(np.float32) / 255.0
        mask_linear = cv2.remap(self._mask_log_space, src_cols, src_rows, cv2.INTER_LINEAR)
        return mask_linear

    def _convert_linear_to_log(self, img):
        h, w = img.shape[:2]
        src_rows = np.tile(self._row_log_to_linear[:, np.newaxis].astype(np.float32), (1, w))
        src_cols = np.tile(np.arange(w, dtype=np.float32)[np.newaxis, :], (h, 1))
        return cv2.remap(img, src_cols, src_rows, cv2.INTER_LINEAR)

    @pyqtSlot()
    def import_spectrogram(self):
        print("Not implemented yet.")

    @pyqtSlot(str)
    def export_spectrogram(self, outfile):
        print("Not implemented yet.")

    @pyqtSlot(str)
    def save_modified_audio(self, outfile):
        # Reconstruct audio from the masked spectrogram:
        # 1. Remap the display-space mask back to linear STFT frequency bins.
        # 2. Multiply the original amplitude spectrum by the mask (0–1 float).
        # 3. Re-attach the original phase to get a complex spectrum.
        # 4. Invert the STFT to recover the time-domain signal.
        mask_linear = self._compute_mask_linear_space().astype(np.float32) / 255
        S_mod = librosa.db_to_amplitude(self._S_db) * mask_linear
        spectrum_reconstructed = S_mod * np.exp(1j * self._S_phase)
        signal_reconstructed = librosa.istft(spectrum_reconstructed, hop_length=256, win_length=4096)
        sf.write(outfile, signal_reconstructed, self.sample_rate)
        print("Export complete")