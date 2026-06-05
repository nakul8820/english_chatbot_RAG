# core/factory.py
# ─────────────────────────────────────────────────────────────
# Factory method returning STT (Whisper-CPP) and TTS (Piper)
# providers for the English-Only Voicebot.
# ─────────────────────────────────────────────────────────────

import yaml
from core.base_stt import BaseSTTProvider
from core.base_tts import BaseTTSProvider


def _load_config() -> dict:
    """Read config.yaml from the project root and return it as a dict."""
    with open("config.yaml", "r") as f:
        return yaml.safe_load(f)


def get_stt_provider() -> BaseSTTProvider:
    """Read the stt.provider key from config.yaml and return WhisperCppProvider."""
    cfg = _load_config()
    stt_cfg = cfg["stt"]
    provider_name = stt_cfg.get("provider", "whisper_cpp")

    if provider_name == "whisper_cpp":
        from providers.stt.whisper_cpp import WhisperCppProvider
        return WhisperCppProvider(stt_cfg)
    else:
        raise ValueError(
            f"Unsupported STT provider: '{provider_name}'. This project is built specifically to use 'whisper_cpp'."
        )


def get_tts_provider() -> BaseTTSProvider:
    """Read the tts.provider key from config.yaml and return PiperProvider."""
    cfg = _load_config()
    tts_cfg = cfg["tts"]
    provider_name = tts_cfg.get("provider", "piper")

    if provider_name == "piper":
        from providers.tts.piper_provider import PiperProvider
        return PiperProvider(tts_cfg)
    elif provider_name == "glow_tts":
        from providers.tts.glow_tts_provider import GlowTTSProvider
        return GlowTTSProvider(tts_cfg)
    elif provider_name == "xtts_v2":
        from providers.tts.xtts_v2_provider import XTTSv2Provider
        return XTTSv2Provider(tts_cfg)
    elif provider_name == "chatterbox_turbo":
        from providers.tts.chatterbox_turbo_provider import ChatterboxTurboProvider
        return ChatterboxTurboProvider(tts_cfg)
    elif provider_name == "pocket_tts":
        from providers.tts.pocket_tts_provider import PocketTTSProvider
        return PocketTTSProvider(tts_cfg)
    else:
        raise ValueError(
            f"Unsupported TTS provider: '{provider_name}'. Supported providers: 'piper', 'glow_tts', 'xtts_v2', 'chatterbox_turbo'."
        )
