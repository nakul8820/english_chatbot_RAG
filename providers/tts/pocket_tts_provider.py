import io
import os
import logging
import numpy as np
from pocket_tts import TTSModel
from scipy.io import wavfile
from core.base_tts import BaseTTSProvider


class PocketTTSProvider(BaseTTSProvider):
    def __init__(self, cfg: dict):
        self.device = cfg.get("device", "cpu")
        self.language = cfg.get("language", "english")
        self.model: TTSModel | None = None
        self.logger = logging.getLogger(__name__)

    def load(self) -> None:
        """Load the Pocket TTS model into memory.

        The model is loaded once and cached for subsequent synthesize calls.
        """
        if self.model is None:
            # Load the model with the desired device and language
            self.model = TTSModel.load_model(
                language=self.language,
                config=None,
                temp=0.7,
                lsd_decode_steps=20,
                noise_clamp=None,
                eos_threshold=0.5,
                quantize=False,
            )
            # Ensure the model runs on the selected device
            self.model.to(self.device)
            self.logger.info("[PocketTTS] Model loaded successfully on %s", self.device)
        else:
            self.logger.info("[PocketTTS] Model already loaded, reuse existing instance.")

    def synthesize(self, text: str, voice_id: str = "default") -> bytes:
        """Generate audio bytes for the given text using the native Pocket TTS API.

        Args:
            text: Text to synthesize.
            voice_id: Identifier for a specific voice. Currently unused – the provider uses the default voice.

        Returns:
            WAV‑encoded audio bytes.
        """
        if not text.strip():
            return b""

        # Ensure model is loaded
        if self.model is None:
            self.load()
        assert self.model is not None

        # Obtain a voice state; using a generic default voice if none specified.

        # Resolve default voice identifier to a known built‑in voice
        effective_voice_id = voice_id if voice_id != "default" else "alba"
        try:
            voice_state = self.model.get_state_for_audio_prompt(effective_voice_id)
        except Exception as e:
            self.logger.warning("[PocketTTS] Failed to get voice state for %s: %s; using built‑in 'alba' as fallback.", effective_voice_id, e)
            voice_state = self.model.get_state_for_audio_prompt("alba")


        # Generate audio tensor (shape: [channels, samples])
        audio_tensor = self.model.generate_audio(voice_state, text)

        # Convert tensor to numpy array, clamp, and scale to int16 PCM
        audio_np = audio_tensor.cpu().numpy()
        # Clamp to [-1, 1] range to avoid overflow 
        audio_np = np.clip(audio_np, -1, 1)
        # Scale to int16 range
        audio_int16 = (audio_np * 32767).astype('int16')
        # Ensure correct shape for wavfile (samples, channels)
        if audio_int16.ndim == 1:
            wav_data = audio_int16
        else:
            wav_data = audio_int16.T
        with io.BytesIO() as wav_io:
            wavfile.write(wav_io, self.model.sample_rate, wav_data)
            return wav_io.getvalue()
