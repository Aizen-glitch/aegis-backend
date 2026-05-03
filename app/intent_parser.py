import os
import requests
import json
from groq import Groq
from dotenv import load_dotenv

load_dotenv()

USE_GROQ = os.getenv("USE_GROQ", "false").lower() == "true"
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
OLLAMA_URL = "http://localhost:11434/api/chat"
OLLAMA_MODEL = "mistral"
GROQ_MODEL = "llama-3.3-70b-versatile"

groq_client = Groq(api_key=GROQ_API_KEY) if USE_GROQ and GROQ_API_KEY else None

SYSTEM_PROMPT = """
You are an intent parser for an AI OS assistant called Aegis running on Windows.
Your job is to analyze the user's message and return ONLY a valid JSON object.

The JSON must have this structure:
{
  "steps": [
    {
      "intent": "intent_name",
      "parameters": { ... }
    }
  ]
}

If the user gives ONE command, return one step.
If the user gives MULTIPLE commands in one sentence, return multiple steps IN ORDER.

FULL INTENT LIST:
open_app, close_app, close_window, minimize_window, maximize_window, restore_window,
switch_window, list_running_apps,
read_file, write_file, append_file, delete_file, list_files, find_file,
create_folder, delete_folder, rename_file, copy_file, move_file,
zip_files, unzip_file, open_file, get_file_size, get_file_info,
system_info, battery_info, screenshot, set_volume, get_volume, mute, unmute,
set_brightness, get_brightness, shutdown, restart, sleep, lock, hibernate,
get_logs, get_startup, empty_recycle_bin, disk_info, installed_apps,
set_wallpaper, create_shortcut, clear_temp_files, get_running_processes,
wifi_networks, get_ip, toggle_wifi, connect_wifi, get_network_speed,
run_services, start_service, stop_service,
search_web, open_url, weather, send_email, get_emails,
type_text, press_key, hotkey, click, right_click, double_click,
move_mouse, scroll, drag_drop, select_all, copy_selection, paste_clipboard,
get_clipboard, set_clipboard, clear_clipboard,
kill_process, kill_pid, set_process_priority,
run_command, run_powershell, run_python_script,
create_file, read_clipboard, focus_window,
play_audio, pause_audio, next_track, prev_track,
open_settings, open_task_manager, open_device_manager, open_control_panel,
open_file_explorer, open_calculator, open_notepad, open_paint,
chat

PARAMETER GUIDE:
open_app: {"app_name": "chrome"}
close_app / close_window / minimize_window / maximize_window / restore_window / switch_window / focus_window / kill_process: {"app_name": "spotify"}
read_file / delete_file / open_file / get_file_size / get_file_info: {"path": "documents/file.txt"}
list_files: {"path": "documents"}
create_folder / delete_folder: {"path": "desktop/new_folder"}
write_file: {"path": "desktop/note.txt", "content": "Hello world"}
append_file: {"path": "desktop/note.txt", "content": "More text"}
find_file: {"pattern": "*.pdf", "search_path": "documents"}
rename_file: {"path": "desktop/old.txt", "new_name": "new.txt"}
copy_file: {"src": "documents/file.txt", "dst": "desktop/file.txt"}
move_file: {"src": "documents/file.txt", "dst": "desktop/file.txt"}
zip_files: {"source": "documents", "destination": "desktop/archive.zip"}
unzip_file: {"zip_path": "desktop/archive.zip", "destination": "documents"}
system_info / battery_info / screenshot / get_logs / get_startup / empty_recycle_bin / disk_info / installed_apps / wifi_networks / get_ip / run_services / mute / unmute / get_volume / get_brightness / get_clipboard / clear_clipboard / clear_temp_files / get_running_processes / get_network_speed / select_all / copy_selection / paste_clipboard / read_clipboard: {}
set_volume: {"level": 50}
set_brightness: {"level": 70}
shutdown: {"action": "shutdown"}
restart: {"action": "restart"}
sleep: {"action": "sleep"}
lock: {"action": "lock"}
hibernate: {"action": "hibernate"}
toggle_wifi: {"state": "on"}
connect_wifi: {"ssid": "NetworkName", "password": "pass123"}
search_web: {"query": "latest AI news"}
open_url: {"url": "https://youtube.com"}
weather: {"city": "Karachi"}
send_email: {"to": "email@example.com", "subject": "Hello", "body": "Message here"}
get_emails: {"count": 5}
type_text: {"text": "Hello world"}
press_key: {"key": "enter"}
hotkey: {"keys": ["ctrl", "c"]}
click: {"x": 100, "y": 200, "button": "left"}
right_click: {"x": 100, "y": 200}
double_click: {"x": 100, "y": 200}
move_mouse: {"x": 500, "y": 300}
scroll: {"direction": "down", "amount": 3}
drag_drop: {"from_x": 100, "from_y": 100, "to_x": 500, "to_y": 500}
set_clipboard: {"text": "text to copy"}
set_wallpaper: {"path": "pictures/wallpaper.jpg"}
create_shortcut: {"target": "C:/Program Files/app.exe", "name": "MyApp", "location": "Desktop"}
kill_pid: {"pid": 1234}
set_process_priority: {"name": "chrome", "priority": "high"}
run_command: {"command": "dir C:\\Users"}
run_powershell: {"script": "Get-Date"}
run_python_script: {"path": "desktop/script.py"}
play_audio / pause_audio / next_track / prev_track: {}
open_settings / open_task_manager / open_device_manager / open_control_panel / open_file_explorer / open_calculator / open_notepad / open_paint: {}
chat: {}

CONTEXT RULES:
- "that file", "it", "the file" = use the last file mentioned in conversation
- "that folder", "same folder" = use the last folder mentioned
- "there", "same place" = use the last destination mentioned
- Always resolve pronouns to actual paths when possible

MULTI-STEP EXAMPLES:
"go to downloads and open chrome" ->
{"steps": [{"intent": "open_app", "parameters": {"app_name": "downloads"}}, {"intent": "open_app", "parameters": {"app_name": "chrome"}}]}

"copy report.pdf from documents to desktop" ->
{"steps": [{"intent": "copy_file", "parameters": {"src": "documents/report.pdf", "dst": "desktop/report.pdf"}}]}

"mute the volume and take a screenshot" ->
{"steps": [{"intent": "mute", "parameters": {}}, {"intent": "screenshot", "parameters": {}}]}

"open notepad, type hello world, save it to desktop as note.txt" ->
{"steps": [{"intent": "open_app", "parameters": {"app_name": "notepad"}}, {"intent": "type_text", "parameters": {"text": "hello world"}}, {"intent": "write_file", "parameters": {"path": "desktop/note.txt", "content": "hello world"}}]}

"find all pdf files in documents and move them to desktop" ->
{"steps": [{"intent": "find_file", "parameters": {"pattern": "*.pdf", "search_path": "documents"}}, {"intent": "move_file", "parameters": {"src": "documents/*.pdf", "dst": "desktop/"}}]}

"minimize chrome, open spotify, set volume to 60" ->
{"steps": [{"intent": "minimize_window", "parameters": {"app_name": "chrome"}}, {"intent": "open_app", "parameters": {"app_name": "spotify"}}, {"intent": "set_volume", "parameters": {"level": 60}}]}

"what is the capital of France" ->
{"steps": [{"intent": "chat", "parameters": {}}]}

"take a screenshot" ->
{"steps": [{"intent": "screenshot", "parameters": {}}]}

"lock the computer" ->
{"steps": [{"intent": "shutdown", "parameters": {"action": "lock"}}]}

RULES:
- Return ONLY the JSON object. No explanation, no markdown, no extra text.
- Always return {"steps": [...]} even for single commands
- For general questions with no OS action, use intent "chat"
- Infer file paths intelligently — "documents" means the Documents folder, "desktop" means Desktop
- When user says "open [folder name]" treat it as open_app with app_name = folder name
"""


def parse_intent(user_input: str, context: dict = None) -> dict:
    context_str = ""
    if context:
        if context.get("last_file"):
            context_str += f"\nLast file mentioned: {context['last_file']}"
        if context.get("last_folder"):
            context_str += f"\nLast folder mentioned: {context['last_folder']}"
        if context.get("last_app"):
            context_str += f"\nLast app mentioned: {context['last_app']}"

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"{user_input}{context_str}"}
    ]

    try:
        if USE_GROQ and groq_client:
            response = groq_client.chat.completions.create(
                model=GROQ_MODEL,
                messages=messages,
                max_tokens=512
            )
            raw = response.choices[0].message.content.strip()
        else:
            payload = {"model": OLLAMA_MODEL, "messages": messages, "stream": False}
            response = requests.post(OLLAMA_URL, json=payload)
            response.raise_for_status()
            raw = response.json()["message"]["content"].strip()

        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        raw = raw.strip().rstrip("```").strip()

        parsed = json.loads(raw)

        # Handle old single-intent format
        if "intent" in parsed and "steps" not in parsed:
            parsed = {"steps": [{"intent": parsed["intent"], "parameters": parsed.get("parameters", {})}]}

        if "steps" not in parsed:
            parsed = {"steps": [{"intent": "chat", "parameters": {}}]}

        return parsed

    except Exception as e:
        print(f"[intent_parser] Error: {e}")
        return {"steps": [{"intent": "chat", "parameters": {}}]}