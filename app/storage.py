import json
import os

PROFILES_DIR = "profiles"

def ensure_profiles_dir():
    if not os.path.exists(PROFILES_DIR):
        os.makedirs(PROFILES_DIR)

def save_profile(username: str, profile_data: dict):
    ensure_profiles_dir()
    path = os.path.join(PROFILES_DIR, f"{username}.json")
    with open(path, "w") as f:
        json.dump(profile_data, f, indent=2)

def load_profile(username: str) -> dict | None:
    path = os.path.join(PROFILES_DIR, f"{username}.json")
    if not os.path.exists(path):
        return None
    with open(path, "r") as f:
        return json.load(f)

def profile_exists(username: str) -> bool:
    path = os.path.join(PROFILES_DIR, f"{username}.json")
    return os.path.exists(path)

def list_profiles() -> list:
    ensure_profiles_dir()
    return [f.replace(".json", "") for f in os.listdir(PROFILES_DIR) if f.endswith(".json")]