import speech_recognition as sr
import pyttsx3
import threading

# ── Voice Settings (global config only) ───────────────────
_voice_settings = {
    "rate": 175,
    "volume": 1.0,
    "voice_index": 0
}

def set_voice_properties(rate: int = 175, volume: float = 1.0, voice_index: int = 0):
    _voice_settings["rate"] = rate
    _voice_settings["volume"] = volume
    _voice_settings["voice_index"] = voice_index

def list_voices() -> list:
    engine = pyttsx3.init()
    voices = engine.getProperty('voices')
    result = [{"index": i, "name": v.name, "id": v.id} for i, v in enumerate(voices)]
    engine.stop()
    return result

def speak(text: str):
    """Create a fresh engine each call to avoid run loop conflicts."""
    def _speak():
        try:
            engine = pyttsx3.init()
            voices = engine.getProperty('voices')
            if _voice_settings["voice_index"] < len(voices):
                engine.setProperty('voice', voices[_voice_settings["voice_index"]].id)
            engine.setProperty('rate', _voice_settings["rate"])
            engine.setProperty('volume', _voice_settings["volume"])
            engine.say(text)
            engine.runAndWait()
            engine.stop()
        except Exception as e:
            print(f"TTS Error: {e}")
    thread = threading.Thread(target=_speak, daemon=True)
    thread.start()
    thread.join()  # wait for speech to finish before returning

# ── Speech to Text ─────────────────────────────────────────

recognizer = sr.Recognizer()
recognizer.pause_threshold = 1.5
recognizer.dynamic_energy_threshold = False
recognizer.energy_threshold = 400

def listen(timeout: int = 8, phrase_limit: int = 15) -> dict:
    with sr.Microphone() as source:
        print("Calibrating for ambient noise...")
        recognizer.adjust_for_ambient_noise(source, duration=1)
        print(f"Energy threshold set to: {recognizer.energy_threshold}")
        print("Listening...")
        try:
            audio = recognizer.listen(
                source,
                timeout=10,
                phrase_time_limit=20
            )
            print("Processing speech...")
            text = recognizer.recognize_google(audio)
            return {"success": True, "text": text}
        except sr.WaitTimeoutError:
            return {"success": False, "error": "No speech detected — try speaking louder or closer to mic."}
        except sr.UnknownValueError:
            return {"success": False, "error": "Could not understand audio."}
        except sr.RequestError as e:
            return {"success": False, "error": f"Speech recognition service error: {str(e)}"}