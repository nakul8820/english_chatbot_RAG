# providers/tts/xtts_v2_provider.py
# ─────────────────────────────────────────────────────────────
# TTS provider using Coqui XTTS-v2
# ─────────────────────────────────────────────────────────────

import os
from core.base_tts import BaseTTSProvider

class XTTSv2Provider(BaseTTSProvider):
    def __init__(self, cfg: dict):
        self.device = cfg.get("device", "mps")
        self.model_name = "tts_models/multilingual/multi-dataset/xtts_v2"
        # Reference audio file for voice cloning
        self.ref_wav = cfg.get("ref_wav", "default.wav")
        self.language = cfg.get("language", "en")
        self.tts = None

    def load(self) -> None:
        """Load XTTS-v2 model."""
        # XTTS requires agreeing to the terms of service (CPML)
        os.environ["COQUI_TOS_AGREED"] = "1"
        
        try:
            from TTS.api import TTS
            import torch
            
            # --- FIX FOR PYTORCH 2.6+ WEIGHTS_ONLY UNPICKLING ERROR ---
            try:
                from TTS.config.shared_configs import BaseDatasetConfig
                from TTS.tts.configs.xtts_config import XttsConfig
                from TTS.tts.models.xtts import XttsArgs, XttsAudioConfig
                
                torch.serialization.add_safe_globals([
                    XttsConfig, 
                    XttsAudioConfig, 
                    XttsArgs, 
                    BaseDatasetConfig
                ])
            except AttributeError:
                # Fallback if using an older PyTorch version that doesn't have add_safe_globals
                pass
            # ─────────────────────────────────────────────────────────
            
        except ImportError:
            print("[XTTS-v2] Error: TTS not installed. Run 'pip install TTS'")
            return

        if not os.path.exists(self.ref_wav):
            print(f"[XTTS-v2] Warning: Reference WAV '{self.ref_wav}' not found.")
            print("[XTTS-v2] Voice cloning requires a valid reference audio file.")

        print(f"[XTTS-v2] Loading model {self.model_name} on {self.device}...")
        self.tts = TTS(model_name=self.model_name, progress_bar=True).to(self.device)
        print("[XTTS-v2] Model loaded successfully.")

    def synthesize(self, text: str, voice_id: str = "default") -> bytes:
        """Synthesize text using XTTS-v2."""
        if self.tts is None:
            return b""

        import tempfile
        
        if not os.path.exists(self.ref_wav):
            print(f"[XTTS-v2] Error: Reference WAV '{self.ref_wav}' not found. Cannot synthesize.")
            return b""

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp_wav:
            temp_path = temp_wav.name

        try:
            self.tts.tts_to_file(
                text=text, 
                file_path=temp_path, 
                speaker_wav=self.ref_wav, 
                language=self.language
            )
            with open(temp_path, "rb") as f:
                wav_bytes = f.read()
            return wav_bytes
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)
