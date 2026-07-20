# providers/tts/piper_provider.py
# ─────────────────────────────────────────────────────────────
# TTS provider using Piper (extremely fast, local-first TTS)
# Uses ONNX models — no complex dependencies.
# ─────────────────────────────────────────────────────────────

import io
import os
import wave
import numpy as np
from typing import Optional
from core.base_tts import BaseTTSProvider

class PiperProvider(BaseTTSProvider):
    def __init__(self, cfg: dict):
        self.device = cfg.get("device", "cpu")
        self.model_path = cfg.get("piper_model", "models/tts/en_US-hfc_female-medium.onnx")
        self.voice = None

    def _resolve_model_path(self) -> Optional[str]:
        """Resolve the configured model path, with a fallback search under models/."""
        if os.path.exists(self.model_path):
            return self.model_path

        target_name = os.path.basename(self.model_path)
        search_roots = ("models", ".")
        for root in search_roots:
            for dirpath, _, filenames in os.walk(root):
                if target_name in filenames:
                    return os.path.join(dirpath, target_name)
        return None

    def load(self) -> None:
        """Load Piper model."""
        try:
            from piper import PiperVoice
        except ImportError:
            print("[Piper] Error: piper-tts not installed. Run 'pip install piper-tts'")
            return

        resolved_model_path = self._resolve_model_path()
        if not resolved_model_path:
            print(f"[Piper] Model file not found at {self.model_path}")
            print(f"[Piper] Please download your chosen model and place it at {self.model_path}")
            return

        self.model_path = resolved_model_path
        self.voice = PiperVoice.load(self.model_path)
        print(f"[Piper] Model loaded successfully from {self.model_path}.")

    def synthesize(self, text: str, voice_id: str = "default") -> bytes:
        """Synthesize text using Piper."""
        if self.voice is None:
            return b""

        # Create a buffer for the WAV output
        buffer = io.BytesIO()
        wav_file = None
        try:
            for chunk in self.voice.synthesize(text):
                if wav_file is None:
                    wav_file = wave.open(buffer, "wb")
                    wav_file.setnchannels(chunk.sample_channels)
                    wav_file.setsampwidth(chunk.sample_width)
                    wav_file.setframerate(chunk.sample_rate)
                wav_file.writeframes(chunk.audio_int16_bytes)
        finally:
            if wav_file is not None:
                wav_file.close()
        
        buffer.seek(0)
        return buffer.read()
