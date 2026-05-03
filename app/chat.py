import os
import requests
from groq import Groq
from dotenv import load_dotenv
from app.intent_parser import parse_intent
from app.os_controller import execute_command
from app.guardian import assess_command, log_action, queue_critical_command

load_dotenv()

USE_GROQ = os.getenv("USE_GROQ", "false").lower() == "true"
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
OLLAMA_URL = "http://localhost:11434/api/chat"
OLLAMA_MODEL = "mistral"
GROQ_MODEL = "llama-3.3-70b-versatile"

groq_client = Groq(api_key=GROQ_API_KEY) if USE_GROQ and GROQ_API_KEY else None

# Session storage — conversation history + context per user
sessions: dict = {}


def get_session(session_id: str) -> dict:
    if session_id not in sessions:
        sessions[session_id] = {
            "history": [],
            "context": {
                "last_file": None,
                "last_folder": None,
                "last_app": None,
                "last_url": None,
            }
        }
    return sessions[session_id]


def clear_history(session_id: str):
    if session_id in sessions:
        sessions[session_id] = {
            "history": [],
            "context": {
                "last_file": None,
                "last_folder": None,
                "last_app": None,
                "last_url": None,
            }
        }


def _update_context(session_id: str, intent: str, parameters: dict):
    """Track last used file/folder/app for context-aware follow-up commands."""
    ctx = get_session(session_id)["context"]
    if "path" in parameters:
        p = parameters["path"]
        if "." in p.split("/")[-1]:
            ctx["last_file"] = p
        else:
            ctx["last_folder"] = p
    if "src" in parameters:
        ctx["last_file"] = parameters["src"]
    if "dst" in parameters:
        ctx["last_folder"] = parameters["dst"]
    if "app_name" in parameters:
        ctx["last_app"] = parameters["app_name"]
    if "url" in parameters:
        ctx["last_url"] = parameters["url"]
    if "search_path" in parameters:
        ctx["last_folder"] = parameters["search_path"]


def _call_llm(messages: list) -> str:
    if USE_GROQ and groq_client:
        response = groq_client.chat.completions.create(
            model=GROQ_MODEL,
            messages=messages,
            max_tokens=1024
        )
        return response.choices[0].message.content
    else:
        payload = {"model": OLLAMA_MODEL, "messages": messages, "stream": False}
        response = requests.post(OLLAMA_URL, json=payload)
        response.raise_for_status()
        return response.json()["message"]["content"]


def _narrate(results: list, agent_name: str, session_id: str) -> str:
    """Ask the LLM to narrate the results of one or more executed steps."""
    summary = "\n".join(
        [f"Step {i+1}: intent='{r['intent']}', result={r['result']}" for i, r in enumerate(results)]
    )
    prompt = (
        f"You are {agent_name}, a powerful AI OS assistant. "
        f"You just executed the following actions:\n{summary}\n"
        f"Summarize what happened in 1-3 natural sentences. "
        f"Be concise and confident. Do not use technical jargon. "
        f"If something failed, explain it briefly and suggest a fix."
    )
    return _call_llm([{"role": "user", "content": prompt}])


def chat(
    user_input: str,
    agent_name: str = "Aegis",
    session_id: str = "default",
    username: str = "user"
) -> dict:
    """
    Main chat function. Handles single and multi-step commands.
    Returns a dict with:
    - reply: str
    - intent: str (primary intent)
    - risk_tier: int
    - requires_confirmation: bool
    - confirmation_token: str (only if requires_confirmation)
    """
    session = get_session(session_id)
    context = session["context"]
    history = session["history"]

    # Parse intent — may return multiple steps
    parsed = parse_intent(user_input, context)
    steps = parsed.get("steps", [{"intent": "chat", "parameters": {}}])

    # ── SINGLE CHAT STEP ──────────────────────────────────────────────────────
    if len(steps) == 1 and steps[0]["intent"] == "chat":
        history.append({"role": "user", "content": user_input})
        system_message = {
            "role": "system",
            "content": (
                f"You are {agent_name}, a highly intelligent personal AI assistant "
                f"and OS controller running on Windows. You are helpful, concise, and precise. "
                f"You have full control over the user's computer. "
                f"Keep responses short and conversational unless asked for detail."
            )
        }
        messages = [system_message] + history
        reply = _call_llm(messages)
        history.append({"role": "assistant", "content": reply})

        return {
            "reply": reply,
            "intent": "chat",
            "risk_tier": 1,
            "requires_confirmation": False
        }

    # ── CHECK ALL STEPS FOR CRITICAL RISK FIRST ───────────────────────────────
    for step in steps:
        intent = step["intent"]
        parameters = step.get("parameters", {})

        if intent == "chat":
            continue

        assessment = assess_command(intent, parameters, username)

        if assessment["requires_confirmation"]:
            # Block the entire sequence until PIN confirmed
            token = queue_critical_command(session_id, intent, parameters)
            reply = (
                f"⚠️ CRITICAL COMMAND DETECTED: '{intent}'\n"
                f"This action requires PIN re-verification before I can execute it.\n"
                f"Please confirm your PIN to proceed."
            )
            return {
                "reply": reply,
                "intent": intent,
                "risk_tier": assessment["risk_tier"],
                "requires_confirmation": True,
                "confirmation_token": token
            }

    # ── EXECUTE ALL STEPS SEQUENTIALLY ───────────────────────────────────────
    executed_results = []
    primary_intent = steps[0]["intent"]
    highest_tier = 1

    for step in steps:
        intent = step["intent"]
        parameters = step.get("parameters", {})

        if intent == "chat":
            continue

        assessment = assess_command(intent, parameters, username)
        risk_tier = assessment["risk_tier"]
        if risk_tier > highest_tier:
            highest_tier = risk_tier

        result = execute_command(intent, parameters)
        log_action(username, intent, parameters, risk_tier, result)
        _update_context(session_id, intent, parameters)

        executed_results.append({
            "intent": intent,
            "parameters": parameters,
            "result": result
        })

        print(f"[chat] Executed: {intent} -> {'OK' if result.get('success') else 'FAIL'}")

    # ── NARRATE RESULTS ───────────────────────────────────────────────────────
    reply = _narrate(executed_results, agent_name, session_id)

    # Add to history for context
    history.append({"role": "user", "content": user_input})
    history.append({"role": "assistant", "content": reply})

    # Keep history to last 20 messages to avoid token overflow
    if len(history) > 20:
        session["history"] = history[-20:]

    return {
        "reply": reply,
        "intent": primary_intent,
        "risk_tier": highest_tier,
        "requires_confirmation": False
    }


def execute_confirmed_command(
    token: str,
    agent_name: str,
    session_id: str,
    username: str
) -> dict:
    """Execute a previously blocked CRITICAL command after PIN verification."""
    from app.guardian import get_pending_command, clear_pending_command

    pending = get_pending_command(token)
    if not pending:
        return {
            "reply": "Confirmation token not found or expired.",
            "intent": "unknown",
            "risk_tier": 3,
            "requires_confirmation": False
        }

    intent = pending["intent"]
    parameters = pending["parameters"]

    result = execute_command(intent, parameters)
    log_action(username, intent, parameters, 3, result)
    clear_pending_command(token)

    executed_results = [{"intent": intent, "parameters": parameters, "result": result}]
    reply = _narrate(executed_results, agent_name, session_id)

    return {
        "reply": reply,
        "intent": intent,
        "risk_tier": 3,
        "requires_confirmation": False
    }