# providers/tts/chatterbox_turbo_provider.py
# ─────────────────────────────────────────────────────────────
# TTS provider using Chatterbox-Turbo model from Resemble AI
# https://github.com/resemble-ai/chatterbox
# ─────────────────────────────────────────────────────────────

import io
from core.base_tts import BaseTTSProvider


class ChatterboxTurboProvider(BaseTTSProvider):
    def __init__(self, cfg: dict):
        self.device = cfg.get("device", "cpu")
        self.ref_audio = cfg.get("ref_audio", None)  # Optional reference clip for voice cloning
        self.model = None
        self.using_turbo = False

    def load(self) -> None:
        """Load Chatterbox model (uses cached checkpoint if available)."""
        try:
            from chatterbox.tts_turbo import ChatterboxTurboTTS
            model_cls = ChatterboxTurboTTS
            self.using_turbo = True
        except ImportError:
            try:
                from chatterbox import ChatterboxTTS
                model_cls = ChatterboxTTS
            except ImportError:
                print("[Chatterbox-Turbo] Error: chatterbox-tts not installed. Run 'pip install chatterbox-tts'")
                return
            print(
                "[Chatterbox-Turbo] Warning: installed chatterbox-tts does not include "
                "ChatterboxTurboTTS. Falling back to ChatterboxTTS. "
                "Install chatterbox-tts>=0.1.7 on Python >=3.10 for the 350M Turbo model."
            )

        model_name = "ChatterboxTurboTTS" if self.using_turbo else "ChatterboxTTS"
        print(f"[Chatterbox-Turbo] Loading {model_name} on {self.device}...")
        try:
            # Map device names to what torch expects
            device_map = self.device
            if device_map == "mps":
                # Let pytorch decide if MPS is available, otherwise falls back to CPU
                pass
            
            self.model = model_cls.from_pretrained(device=device_map)
            print(f"[Chatterbox-Turbo] Model loaded successfully. Sample rate: {self.model.sr}")
        except Exception as e:
            print(f"[Chatterbox-Turbo] Failed to load model: {e}")

    def synthesize(self, text: str, voice_id: str = "default") -> bytes:
        """Synthesize text using Chatterbox-Turbo model."""
        if self.model is None:
            return b""

        try:
            import torchaudio
            
            # Generate audio waveform
            # If voice_id points to a specific reference clip, use it for voice cloning
            audio_prompt_path = None
            if voice_id != "default" and voice_id:
                audio_prompt_path = voice_id
            elif self.ref_audio:
                audio_prompt_path = self.ref_audio
            
            wav = self.model.generate(text, audio_prompt_path=audio_prompt_path)
            
            # Convert torch tensor to WAV bytes
            buf = io.BytesIO()
            torchaudio.save(buf, wav.unsqueeze(0) if wav.dim() == 1 else wav, self.model.sr, format="wav")
            return buf.getvalue()

        except Exception as e:
            print(f"[Chatterbox-Turbo] synthesize error: {e}")
            return b""
