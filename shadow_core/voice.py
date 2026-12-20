class VoiceAdapter:
    """Platform adapter placeholder. Android microphone/TTS permissions are not bypassed."""
    def status(self):
        return {
            "speech_recognition": "not configured",
            "text_to_speech": "not configured",
            "wake_word": "not configured",
            "note": "Install and configure a compatible Android voice adapter first."
        }
