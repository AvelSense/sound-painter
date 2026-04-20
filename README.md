Sound Painter: visualise and edit audio files using a STFT spectrogram.
===

This is an easy-to-use tool to remove unwanted noises from audio files.

Example
---

| Before (with chirp)                                                     | After (chirp removed)                                                      |
|-------------------------------------------------------------------------|----------------------------------------------------------------------------|
| [ode_to_joy_chirp.wav](src/test_data/ode_to_joy_chirp.wav)              | [ode_to_joy_chirp_painted.wav](src/test_data/ode_to_joy_chirp_painted.wav) |
| ![Spectrogram Before](documentation/before_edit.png "Audio with chirp") | ![Spectrogram After](documentation/after_edit.png "Audio without chirp")   |

Usage
---

- Execute the program (either from the .exe or the Python version).
- Click the "Import" button or directly drop an audio file on the window (No more than 174.74 seconds of audio).
- The file will be processed and displayed in the graph.
- You can zoom in/out and pan the graph using the mouse wheel and middle button.
- The left button is used to edit the graph. Use the sliders on the right to change the size and transparency of the
  brush.
- Click the "Export" button to save the modified audio file.

Installation
---

- Quick install (Windows only):
    - Go to [the releases page](https://github.com/AvelSense/sound-painter/releases)
    - Download the latest installer (*.exe*)
    - Run it and follow the instructions
    - You can now use the program. On the first run, it automatically downloads the required dependencies (Internet
      access is required).

- Developers or Linux users:
    - Git clone this repository on your computer
    - If not already done,
      install [uv package and project manager](https://docs.astral.sh/uv/getting-started/installation/)
    - At the root of the project, run `uv sync` to install the dependencies (`uv run` will do it if not done before).
    - Run `uv run sound_painter.py` to start the program

Limitations
---

- Audio files limited to 8,387,559 samples (174.74 s at 48 kHz audio sample rate) due to cv2 remap for log display.
- Big files can make the program slow.
- First analysis / display is way slower than later ones.
- No indication in the main GUI that the export is done, you have to check the console.
- Cannot currently add sounds, only remove/mute.
- Visualisation after edit may be slightly different from the actual export.