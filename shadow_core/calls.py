class CallAdapter:
    """Call control requires a native Android app/default-dialer integration."""
    def status(self):
        return {
            "normal_calls": "Android Telecom integration required",
            "whatsapp_instagram_snapchat": "No universal public call-control API",
            "note": "This Python dashboard cannot answer third-party calls by itself."
        }
