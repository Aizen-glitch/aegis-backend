from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.fernet import Fernet
from app.storage import save_profile, load_profile, profile_exists
import base64
import os
import re

ph = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=2
)

def generate_aes_key() -> str:
    """Generate a Fernet (AES-128 CBC) key and return as string."""
    return Fernet.generate_key().decode()

def encrypt_answer(answer: str, key: str) -> str:
    """Encrypt security question answer using AES."""
    f = Fernet(key.encode())
    return f.encrypt(answer.lower().strip().encode()).decode()

def decrypt_answer(encrypted: str, key: str) -> str:
    """Decrypt security question answer."""
    f = Fernet(key.encode())
    return f.decrypt(encrypted.encode()).decode()

def validate_pin(pin: str) -> bool:
    """PIN must be exactly 6 alphanumeric characters."""
    return bool(re.match(r'^[a-zA-Z0-9]{6}$', pin))

def register_user(
    first_name: str,
    last_name: str,
    pin: str,
    security_question: str,
    security_answer: str,
    agent_name: str
) -> dict:
    username = f"{first_name.lower()}_{last_name.lower()}"

    if profile_exists(username):
        return {"success": False, "message": "User already exists."}

    if not validate_pin(pin):
        return {"success": False, "message": "PIN must be exactly 6 alphanumeric characters."}

    # Hash the PIN with Argon2
    pin_hash = ph.hash(pin)

    # Generate AES key and encrypt security answer
    aes_key = generate_aes_key()
    encrypted_answer = encrypt_answer(security_answer, aes_key)

    profile = {
        "first_name": first_name,
        "last_name": last_name,
        "username": username,
        "pin_hash": pin_hash,
        "security_question": security_question,
        "security_answer_encrypted": encrypted_answer,
        "aes_key": aes_key,
        "agent_name": agent_name
    }

    save_profile(username, profile)
    return {"success": True, "message": "User registered successfully.", "username": username}

def login_user(first_name: str, last_name: str, pin: str) -> dict:
    username = f"{first_name.lower()}_{last_name.lower()}"
    profile = load_profile(username)

    if not profile:
        return {"success": False, "message": "User not found."}

    try:
        ph.verify(profile["pin_hash"], pin)
    except VerifyMismatchError:
        return {"success": False, "message": "Incorrect PIN."}

    return {
        "success": True,
        "message": "Login successful.",
        "username": username,
        "first_name": profile["first_name"],
        "agent_name": profile["agent_name"]
    }

def verify_security_answer(first_name: str, last_name: str, answer: str) -> dict:
    username = f"{first_name.lower()}_{last_name.lower()}"
    profile = load_profile(username)

    if not profile:
        return {"success": False, "message": "User not found."}

    decrypted = decrypt_answer(profile["security_answer_encrypted"], profile["aes_key"])

    if answer.lower().strip() != decrypted:
        return {"success": False, "message": "Incorrect answer."}

    return {"success": True, "message": "Answer verified."}

def get_security_question(first_name: str, last_name: str) -> dict:
    username = f"{first_name.lower()}_{last_name.lower()}"
    profile = load_profile(username)

    if not profile:
        return {"success": False, "message": "User not found."}

    return {"success": True, "question": profile["security_question"]}