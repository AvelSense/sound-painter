#!/usr/bin/env python3
"""
Audio Tester Script
Generates an MP3 file containing increasing melodic scales (C-D-E-F-G-A-B)
from 10 Hz to around 44kHz.
"""

import numpy as np
import soundfile as sf

# Configuration
SAMPLE_RATE = 44100  # Standard sample rate for audio
DURATION_C = 0.5     # Duration for C notes in seconds
DURATION_OTHERS = 0.2  # Duration for other notes in seconds
OUTPUT_FILE = "melodic_scales.wav"

# Musical note frequencies (equal temperament)
# Notes: C, C#, D, D#, E, F, F#, G, G#, A, A#, B
NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def generate_tone(frequency, duration, sample_rate=SAMPLE_RATE):
    """
    Generate a sine wave tone at the given frequency and duration.

    Args:
        frequency: Frequency in Hz
        duration: Duration in seconds
        sample_rate: Sample rate in Hz

    Returns:
        numpy array of audio samples
    """
    t = np.linspace(0, duration, int(sample_rate * duration), False)
    # Generate sine wave
    wave = np.sin(2 * np.pi * frequency * t)

    # Apply envelope to reduce clicking at start/end
    envelope = np.ones_like(wave)
    fade_samples = int(0.01 * sample_rate)  # 10ms fade in/out
    if fade_samples > 0:
        envelope[:fade_samples] = np.linspace(0, 1, fade_samples)
        envelope[-fade_samples:] = np.linspace(1, 0, fade_samples)

    return wave * envelope


def note_to_frequency(note_number):
    """
    Convert a note number to frequency using equal temperament.
    Note 0 = C0 at approximately 16.35 Hz

    Args:
        note_number: Integer representing the note number

    Returns:
        Frequency in Hz
    """
    return 440.0 * (2.0 ** ((note_number - 69) / 12.0))


def generate_melodic_scales():
    """
    Generate melodic scales from low to high frequencies.

    Returns:
        numpy array containing concatenated audio samples
    """
    all_samples = []

    # Start from a very low note and go up
    current_note = -1  # Start from C0 (around 16.35 Hz)
    max_frequency = SAMPLE_RATE/2  # Target maximum frequency

    print("Generating melodic scales...")

    while True:
        current_note += 1

        # Get frequency for current note
        frequency = note_to_frequency(current_note)

        # Stop if we exceed our target frequency
        if frequency > max_frequency:
            break

        # Determine duration based on note name
        note_name = NOTE_NAMES[current_note % 12]
        if '#' in note_name:
            continue

        if current_note in [16, 69, 134]: # E1 (20.60 Hz), A3 (440 Hz), D11 (18794.55 Hz)
            duration = 1
        elif note_name == "C":
            duration = DURATION_C
        else:
            duration = DURATION_OTHERS

        # Generate the tone
        samples = generate_tone(frequency, duration)
        all_samples.append(samples)

        # Print progress
        if current_note % 12 == 0:  # Print every octave
            print(f"Generated {note_name}{current_note // 12}: {frequency:.2f} Hz")


    print(f"Generated tones up to {frequency:.2f} Hz")

    # Concatenate all samples
    return np.concatenate(all_samples)


def save_as_mp3(samples, filename=OUTPUT_FILE, sample_rate=SAMPLE_RATE):
    """
    Save audio samples as an MP3 file.

    Args:
        samples: numpy array of audio samples
        filename: Output filename
        sample_rate: Sample rate in Hz
    """
    # Normalize samples to 16-bit range
    samples_int16 = np.int16(samples * 32767)

    # Save as WAV first (soundfile requirement)
    sf.write(filename, samples_int16, sample_rate)

    print(f"Audio saved as {filename}")


def main():
    """
    Main function to generate and save the melodic scales.
    """
    print("Audio Tester - Melodic Scales Generator")
    print("=" * 50)

    # Generate the audio samples
    audio_samples = generate_melodic_scales()

    # Save as MP3
    save_as_mp3(audio_samples)

    print("=" * 50)
    print("Done!")


if __name__ == "__main__":
    main()