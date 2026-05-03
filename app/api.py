from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from dotenv import load_dotenv
import uuid

from app.chat import chat, clear_history, execute_confirmed_command
from app.auth import register_user, login_user, verify_security_answer, get_security_question
from app.tokens import create_access_token, verify_access_token
from app.voice import speak, listen, list_voices, set_voice_properties
from app.guardian import get_audit_log, verify_audit_integrity

load_dotenv()

app = FastAPI(title="Aegis API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

bearer_scheme = HTTPBearer()


# ── Auth Guard ─────────────────────────────────────────────

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme)
):
    token = credentials.credentials
    payload = verify_access_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token.")
    return payload


# ── Request Models ─────────────────────────────────────────

class RegisterRequest(BaseModel):
    first_name: str
    last_name: str
    pin: str
    security_question: str
    security_answer: str
    agent_name: str

class LoginRequest(BaseModel):
    first_name: str
    last_name: str
    pin: str

class SecurityAnswerRequest(BaseModel):
    first_name: str
    last_name: str
    answer: str

class SecurityQuestionRequest(BaseModel):
    first_name: str
    last_name: str

class MessageRequest(BaseModel):
    user_input: str
    session_id: str = ""

class ConfirmCommandRequest(BaseModel):
    confirmation_token: str
    pin: str

class SpeakRequest(BaseModel):
    text: str

class VoiceSettingsRequest(BaseModel):
    rate: int = 175
    volume: float = 1.0
    voice_index: int = 0


# ── Public Routes ──────────────────────────────────────────

@app.get("/")
def root():
    return {"status": "Aegis is online", "version": "1.0.0"}

@app.post("/register")
def register(request: RegisterRequest):
    return register_user(
        request.first_name, request.last_name, request.pin,
        request.security_question, request.security_answer, request.agent_name
    )

@app.post("/login")
def login(request: LoginRequest):
    result = login_user(request.first_name, request.last_name, request.pin)
    if not result["success"]:
        raise HTTPException(status_code=401, detail=result["message"])
    token = create_access_token(data={
        "username": result["username"],
        "first_name": result["first_name"],
        "agent_name": result["agent_name"]
    })
    return {
        "success": True,
        "access_token": token,
        "token_type": "bearer",
        "first_name": result["first_name"],
        "agent_name": result["agent_name"]
    }

@app.post("/security-question")
def security_question(request: SecurityQuestionRequest):
    return get_security_question(request.first_name, request.last_name)

@app.post("/verify-security-answer")
def verify_answer(request: SecurityAnswerRequest):
    return verify_security_answer(request.first_name, request.last_name, request.answer)


# ── Protected Chat Routes ──────────────────────────────────

@app.get("/me")
def get_me(current_user: dict = Depends(get_current_user)):
    return {
        "username": current_user.get("username"),
        "first_name": current_user.get("first_name"),
        "agent_name": current_user.get("agent_name")
    }

@app.post("/chat")
def chat_endpoint(
    request: MessageRequest,
    current_user: dict = Depends(get_current_user)
):
    session_id = request.session_id or str(uuid.uuid4())
    agent_name = current_user.get("agent_name", "Aegis")
    username = current_user.get("username", "user")
    result = chat(request.user_input, agent_name, session_id, username)
    result["session_id"] = session_id
    return result

@app.post("/confirm-command")
def confirm_command(
    request: ConfirmCommandRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Execute a CRITICAL command after PIN re-verification.
    Called when user confirms a blocked Tier 3 command.
    """
    from app.auth import login_user

    # Re-verify PIN
    username = current_user.get("username", "")
    first_name = current_user.get("first_name", "")
    parts = username.split("_")
    last_name = parts[1] if len(parts) > 1 else ""

    pin_check = login_user(first_name, last_name, request.pin)
    if not pin_check["success"]:
        raise HTTPException(status_code=401, detail="PIN verification failed. Command blocked.")

    agent_name = current_user.get("agent_name", "Aegis")
    session_id = str(uuid.uuid4())

    result = execute_confirmed_command(
        request.confirmation_token,
        agent_name,
        session_id,
        username
    )
    return result

@app.post("/reset")
def reset_session(
    session_id: str,
    current_user: dict = Depends(get_current_user)
):
    clear_history(session_id)
    return {"status": "Session cleared", "session_id": session_id}


# ── Voice Routes ───────────────────────────────────────────

@app.post("/speak")
def speak_endpoint(
    request: SpeakRequest,
    current_user: dict = Depends(get_current_user)
):
    speak(request.text)
    return {"status": "speaking", "text": request.text}

@app.post("/listen")
def listen_endpoint(current_user: dict = Depends(get_current_user)):
    return listen()

@app.get("/voices")
def get_voices(current_user: dict = Depends(get_current_user)):
    return {"voices": list_voices()}

@app.post("/voice-settings")
def update_voice_settings(
    request: VoiceSettingsRequest,
    current_user: dict = Depends(get_current_user)
):
    set_voice_properties(request.rate, request.volume, request.voice_index)
    return {"status": "Voice settings updated"}

@app.post("/voice-chat")
def voice_chat_endpoint(current_user: dict = Depends(get_current_user)):
    """Full voice loop — listen, think, act, speak."""
    listen_result = listen()
    if not listen_result["success"]:
        return {"success": False, "error": listen_result["error"]}

    user_input = listen_result["text"]
    session_id = current_user.get("username", "default")
    agent_name = current_user.get("agent_name", "Aegis")
    username = current_user.get("username", "user")

    result = chat(user_input, agent_name, session_id, username)
    speak(result["reply"])

    return {
        "success": True,
        "you_said": user_input,
        "aegis_replied": result["reply"],
        "intent": result.get("intent"),
        "risk_tier": result.get("risk_tier"),
        "requires_confirmation": result.get("requires_confirmation", False),
        "confirmation_token": result.get("confirmation_token")
    }


# ── Security / Audit Routes ────────────────────────────────

@app.get("/audit-log")
def get_audit(
    limit: int = 50,
    current_user: dict = Depends(get_current_user)
):
    """Get the audit log for the current user."""
    username = current_user.get("username")
    entries = get_audit_log(username, limit)
    return {"entries": entries, "count": len(entries)}

@app.get("/audit-log/verify")
def verify_audit(current_user: dict = Depends(get_current_user)):
    """Verify integrity of all audit log entries."""
    username = current_user.get("username")
    entries = get_audit_log(username, limit=1000)
    results = []
    for entry in entries:
        results.append({
            "id": entry["id"],
            "timestamp": entry["timestamp"],
            "intent": entry["intent"],
            "risk_tier": entry["tier_label"],
            "integrity": "✅ VALID" if verify_audit_integrity(entry) else "❌ TAMPERED"
        })
    return {"verification_results": results}