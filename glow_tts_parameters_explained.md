# Glow-TTS Configuration Parameters Guide

You asked to add configuration parameters from the audio processor and understand what they do. I have added them to your `config.yaml` and updated the python code to apply them! 

Here is a quick overview of the two different categories of parameters you can experiment with.

## 1. Inference Parameters (Safe to Tune)

These parameters control *how* the trained model generates speech during inference. You can safely tune these to get different voices, pacing, and naturalness.

| Parameter | Description | Recommended Range |
| :--- | :--- | :--- |
| `add_blank` | Adds empty (blank) tokens between characters during text tokenization. This allows the model more time/space to generate realistic transitions and pauses between characters, which generally **increases naturalness**. | `true` or `false` (usually `true`) |
| `length_scale` | Controls the speaking rate. A lower value means faster speech, while a value greater than 1 means slower speech. *Note: In Coqui TTS, this is often exposed as the inverse `speed`.* | `0.8` to `1.2` |
| `noise_scale` | The variance of the latent variable used in Glow-TTS. Higher values lead to more expressive, varied, and emotional speech, but setting it too high might cause weird artifacts. | `0.1` to `0.8` (default `0.333`) |
| `noise_scale_w` | The variance of the stochastic duration predictor. Higher values mean the duration of individual phonemes will vary more, making the rhythm of the speech less monotonous. | `0.1` to `0.8` (default `0.333`) |

> [!TIP]
> **To get the most natural voice:** Make sure `add_blank` is `true`, and try experimenting with `noise_scale` and `noise_scale_w` between `0.3` and `0.6`.

---

## 2. Audio Processor Parameters (High Risk)

These parameters define how the raw audio waveforms were converted into Mel-spectrograms **during the training phase** of the model.

> [!WARNING]
> **Changing these values from their defaults will likely break the synthesis or produce heavy distortion.** The Neural Network was trained to generate spectrograms based on *exact* mathematical dimensions. For example, changing `num_mels` from 80 to 128 means the model will try to output a shape it has never learned.

If you are just doing inference, you generally **should not** touch these. However, here is what they mean if you want to experiment:

### Core Signal Properties
* **`sample_rate` (22050):** The number of audio samples per second.
* **`num_mels` (80):** The number of frequency bands in the Mel-spectrogram. 80 is standard.

### Fourier Transform (STFT) Settings
These control how audio is chopped into overlapping frames for frequency analysis.
* **`fft_size` (1024):** The size of the Fast Fourier Transform window.
* **`win_length` (1024):** The length of the window applied to each frame.
* **`hop_length` (256):** The number of samples to advance between frames. 

### Frequency Bounds
* **`mel_fmin` (50.0) / `mel_fmax` (7600.0):** The lowest and highest frequencies (in Hz) included in the Mel-spectrogram. This focuses the model's capacity on human speech frequencies.
* **`pitch_fmin` (1.0) / `pitch_fmax` (640.0):** The frequency boundaries used if the model relies on extracting the fundamental frequency (pitch/F0).

### Normalization and Post-processing
* **`power` (1.1):** The exponent applied to the magnitude spectrogram (1.0 = magnitude, 2.0 = power).
* **`griffin_lim_iters` (60):** The number of iterations used if converting spectrogram back to audio using the classic Griffin-Lim algorithm (usually overridden by modern vocoders like MelGAN).
* **`do_trim_silence` (true):** Whether to trim leading/trailing silence from the audio.
* **`trim_db` (60):** The threshold in decibels for what is considered "silence".
* **`min_level_db` (-100):** The minimum dB level for spectrogram values.
* **`clip_norm` (true) / `max_norm` (1.0):** Rules for clipping the audio signal to prevent clipping/distortion.

### About the missing '͡' character
You also saw `[!] Character '͡' not found in the vocabulary. Discarding it.` in your logs. **This is completely safe.** The `͡` character is a "tie bar" used in International Phonetic Alphabet (IPA) transcriptions to link two sounds (like `t͡ʃ` for the "ch" sound). The text tokenizer simply discards the tie bar while keeping the actual letters (`t` and `ʃ`), which works perfectly fine for the model.
