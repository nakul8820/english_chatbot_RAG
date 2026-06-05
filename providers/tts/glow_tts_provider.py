# providers/tts/glow_tts_provider.py
# ─────────────────────────────────────────────────────────────
# TTS provider using Coqui Glow-TTS
# ─────────────────────────────────────────────────────────────

import io
import wave
from core.base_tts import BaseTTSProvider

class GlowTTSProvider(BaseTTSProvider):
    def __init__(self, cfg: dict):
        self.device = cfg.get("device", "cpu")
        self.model_name = cfg.get("model_name", "tts_models/en/ljspeech/glow-tts")
        glow_cfg = cfg.get("glow_tts", {}) or {}
        self.add_blank = glow_cfg.get("add_blank", True)
        self.length_scale = glow_cfg.get("length_scale", 1.0)
        self.noise_scale = glow_cfg.get("noise_scale", 0.33)
        self.noise_scale_w = glow_cfg.get("noise_scale_w", 0.33)
        self.tts = None

    def load(self) -> None:
        """Load Glow-TTS model."""
        try:
            from TTS.api import TTS
        except ImportError:
            print("[Glow-TTS] Error: TTS not installed. Run 'pip install TTS'")
            return

        print(f"[Glow-TTS] Loading model {self.model_name} on {self.device}...")
        self.tts = TTS(model_name=self.model_name, progress_bar=True).to(self.device)
        
        # Adding empty token after every token increases naturalness for Glow-TTS
        if hasattr(self.tts, "synthesizer") and hasattr(self.tts.synthesizer, "tts_model"):
            if hasattr(self.tts.synthesizer.tts_model, "tokenizer"):
                self.tts.synthesizer.tts_model.tokenizer.add_blank = bool(self.add_blank)
        
        print("[Glow-TTS] Model loaded successfully.")

    def synthesize(self, text: str, voice_id: str = "default") -> bytes:
        """Synthesize text using Glow-TTS."""
        if self.tts is None:
            return b""

        # Coqui TTS synthesizes to a wav file or returns a list of floats.
        # We can synthesize directly to a temporary buffer if supported, 
        # or grab the audio array and encode it as WAV.
        import tempfile
        import os
        
        # It's easiest to let TTS write to a temporary file and read it back
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp_wav:
            temp_path = temp_wav.name

        try:
            # Pad extremely short text to prevent convolution kernel size crash (requires length >= 5)
            # Even with add_blank=True, very short inputs (e.g., 'ok', '.') can cause an error.
            if len(text.strip()) < 5:
                text = text.strip() + " . . ."

            tts_kwargs = {
                "length_scale": self.length_scale,
                "noise_scale": self.noise_scale,
                "noise_scale_w": self.noise_scale_w,
            }

            try:
                self.tts.tts_to_file(text=text, file_path=temp_path, **tts_kwargs)
            except TypeError:
                # Older TTS versions may not support these keyword args.
                self.tts.tts_to_file(text=text, file_path=temp_path)

            with open(temp_path, "rb") as f:
                wav_bytes = f.read()
            return wav_bytes
        except RuntimeError as e:
            if "Kernel size can't be greater than actual input size" in str(e):
                print(f"[Glow-TTS] Warning: Input text '{text}' was too short to synthesize. Returning empty audio.")
                return b""
            raise
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
