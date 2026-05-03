import os
import subprocess
import psutil
import shutil
import glob
import socket
import ctypes
import urllib.parse
import winreg
import platform
from datetime import datetime
from pathlib import Path


# ── Dynamic Path Resolution ────────────────────────────────

def get_user_folders() -> dict:
    """Automatically discover all user folders on any Windows machine."""
    home = Path.home()
    folders = {
        "home": str(home),
        "desktop": str(home / "Desktop"),
        "documents": str(home / "Documents"),
        "downloads": str(home / "Downloads"),
        "pictures": str(home / "Pictures"),
        "music": str(home / "Music"),
        "videos": str(home / "Videos"),
        "appdata": os.getenv("APPDATA", str(home / "AppData" / "Roaming")),
        "temp": os.getenv("TEMP", str(home / "AppData" / "Local" / "Temp")),
        "system": os.getenv("SystemRoot", "C:\\Windows"),
        "program_files": os.getenv("ProgramFiles", "C:\\Program Files"),
        "program_files_x86": os.getenv("ProgramFiles(x86)", "C:\\Program Files (x86)"),
        "onedrive": str(home / "OneDrive") if (home / "OneDrive").exists() else None,
        "c_drive": "C:\\",
        "d_drive": "D:\\" if Path("D:\\").exists() else None,
    }
    return {k: v for k, v in folders.items() if v}


def resolve_path(path: str) -> str:
    """Resolve any folder name or path to a real absolute path."""
    if not path:
        return str(Path.home())

    if os.path.isabs(path) and os.path.exists(path):
        return path

    expanded = os.path.expandvars(os.path.expanduser(path))
    if os.path.exists(expanded):
        return expanded

    folders = get_user_folders()
    path_lower = path.lower().strip()
    for key, val in folders.items():
        if key in path_lower or path_lower in key:
            return val

    home = str(Path.home())
    matches = glob.glob(os.path.join(home, "**", path), recursive=True)
    if matches:
        return matches[0]

    return expanded


# ── Installed Apps Discovery ───────────────────────────────

_installed_apps_cache = None


def get_installed_apps() -> dict:
    """Dynamically discover all installed apps from Windows registry."""
    apps = {}
    registry_paths = [
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths",
        r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths",
    ]

    for reg_path in registry_paths:
        try:
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, reg_path)
            for i in range(winreg.QueryInfoKey(key)[0]):
                try:
                    app_name = winreg.EnumKey(key, i)
                    sub_key = winreg.OpenKey(key, app_name)
                    exe_path, _ = winreg.QueryValueEx(sub_key, "")
                    clean_name = app_name.replace(".exe", "").lower()
                    apps[clean_name] = exe_path
                except:
                    continue
        except:
            continue

    scan_dirs = [
        os.getenv("ProgramFiles", "C:\\Program Files"),
        os.getenv("ProgramFiles(x86)", "C:\\Program Files (x86)"),
        str(Path.home() / "AppData" / "Local"),
        str(Path.home() / "AppData" / "Roaming"),
    ]

    for scan_dir in scan_dirs:
        if not os.path.exists(scan_dir):
            continue
        for exe in glob.glob(os.path.join(scan_dir, "**", "*.exe"), recursive=True):
            name = Path(exe).stem.lower()
            if name not in apps:
                apps[name] = exe

    return apps


def find_app_path(app_name: str) -> str | None:
    """Find the executable path for any app by name."""
    global _installed_apps_cache
    if _installed_apps_cache is None:
        print("[os_controller] Scanning installed apps...")
        _installed_apps_cache = get_installed_apps()
        print(f"[os_controller] Found {len(_installed_apps_cache)} apps")

    name_lower = app_name.lower().strip()

    if name_lower in _installed_apps_cache:
        return _installed_apps_cache[name_lower]

    for key, path in _installed_apps_cache.items():
        if name_lower in key or key in name_lower:
            return path

    builtins = {
        "notepad": "notepad",
        "calculator": "calc",
        "calc": "calc",
        "explorer": "explorer",
        "file explorer": "explorer",
        "task manager": "taskmgr",
        "taskmgr": "taskmgr",
        "paint": "mspaint",
        "cmd": "cmd",
        "command prompt": "cmd",
        "terminal": "wt",
        "windows terminal": "wt",
        "settings": "ms-settings:",
        "control panel": "control",
        "registry": "regedit",
        "disk management": "diskmgmt.msc",
        "device manager": "devmgmt.msc",
        "task scheduler": "taskschd.msc",
        "snipping tool": "snippingtool",
        "wordpad": "wordpad",
        "powershell": "powershell",
        "notepad++": "notepad++",
        "vlc": "vlc",
        "zoom": "zoom",
        "teams": "teams",
        "slack": "slack",
        "discord": "discord",
        "steam": "steam",
        "obs": "obs64",
    }

    for key, cmd in builtins.items():
        if name_lower in key or key in name_lower:
            return cmd

    return None


# ── File Operations ────────────────────────────────────────

def read_file(path: str) -> dict:
    path = resolve_path(path)
    try:
        with open(path, "r", encoding="utf-8") as f:
            return {"success": True, "path": path, "content": f.read()}
    except Exception as e:
        return {"success": False, "error": str(e)}


def write_file(path: str, content: str) -> dict:
    path = resolve_path(path)
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return {"success": True, "message": f"File written to {path}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def delete_file(path: str) -> dict:
    path = resolve_path(path)
    try:
        if os.path.isfile(path):
            os.remove(path)
            return {"success": True, "message": f"File deleted: {path}"}
        elif os.path.isdir(path):
            shutil.rmtree(path)
            return {"success": True, "message": f"Directory deleted: {path}"}
        return {"success": False, "error": "Path not found."}
    except Exception as e:
        return {"success": False, "error": str(e)}


def list_files(path: str = ".") -> dict:
    path = resolve_path(path)
    try:
        entries = []
        for entry in os.scandir(path):
            entries.append({
                "name": entry.name,
                "type": "folder" if entry.is_dir() else "file",
                "size_kb": round(entry.stat().st_size / 1024, 2) if entry.is_file() else None
            })
        return {"success": True, "path": path, "entries": entries}
    except Exception as e:
        return {"success": False, "error": str(e)}


def find_file(pattern: str, search_path: str = None) -> dict:
    if not search_path:
        search_path = str(Path.home())
    else:
        search_path = resolve_path(search_path)
    try:
        matches = glob.glob(os.path.join(search_path, "**", pattern), recursive=True)
        return {"success": True, "matches": matches[:10]}
    except Exception as e:
        return {"success": False, "error": str(e)}


def create_folder(path: str) -> dict:
    path = resolve_path(path)
    try:
        os.makedirs(path, exist_ok=True)
        return {"success": True, "message": f"Folder created: {path}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def rename_file(old_path: str, new_name: str) -> dict:
    old_path = resolve_path(old_path)
    try:
        new_path = os.path.join(os.path.dirname(old_path), new_name)
        os.rename(old_path, new_path)
        return {"success": True, "message": f"Renamed to {new_path}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def copy_file(src: str, dst: str) -> dict:
    src = resolve_path(src)
    dst = resolve_path(dst)
    try:
        shutil.copy2(src, dst)
        return {"success": True, "message": f"Copied {src} to {dst}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def move_file(src: str, dst: str) -> dict:
    src = resolve_path(src)
    dst = resolve_path(dst)
    try:
        shutil.move(src, dst)
        return {"success": True, "message": f"Moved {src} to {dst}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def zip_files(source: str, destination: str) -> dict:
    source = resolve_path(source)
    destination = resolve_path(destination)
    try:
        shutil.make_archive(destination.replace('.zip', ''), 'zip', source)
        return {"success": True, "message": f"Zipped {source} to {destination}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def unzip_file(zip_path: str, destination: str) -> dict:
    zip_path = resolve_path(zip_path)
    destination = resolve_path(destination)
    try:
        shutil.unpack_archive(zip_path, destination)
        return {"success": True, "message": f"Unzipped to {destination}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ── App & Window Operations ────────────────────────────────

def open_app(app_name: str) -> dict:
    try:
        folders = get_user_folders()
        for key, path in folders.items():
            if key in app_name.lower():
                subprocess.Popen(f'explorer "{path}"', shell=True)
                return {"success": True, "message": f"Opened {app_name} folder"}

        app_path = find_app_path(app_name)
        if app_path:
            subprocess.Popen(app_path, shell=True)
            return {"success": True, "message": f"Opened {app_name}"}

        subprocess.Popen(app_name, shell=True)
        return {"success": True, "message": f"Attempted to open {app_name}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def close_app(app_name: str) -> dict:
    try:
        killed = False
        for proc in psutil.process_iter(['name', 'pid']):
            if app_name.lower() in proc.info['name'].lower():
                proc.kill()
                killed = True
        if killed:
            return {"success": True, "message": f"Closed {app_name}"}
        return {"success": False, "error": f"No process found for {app_name}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def close_window(app_name: str) -> dict:
    try:
        subprocess.run(['powershell', '-command',
            f'Get-Process | Where-Object {{$_.MainWindowTitle -like "*{app_name}*"}} | Stop-Process -Force'],
            capture_output=True)
        return {"success": True, "message": f"Closed window: {app_name}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def minimize_window(app_name: str) -> dict:
    try:
        subprocess.run(['powershell', '-command',
            f'$sig = \'[DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);\'; '
            f'$type = Add-Type -MemberDefinition $sig -Name "Win32Min" -Namespace "Win32Functions" -PassThru; '
            f'$proc = Get-Process | Where-Object {{$_.MainWindowTitle -like "*{app_name}*"}} | Select-Object -First 1; '
            f'if($proc){{ $type::ShowWindow($proc.MainWindowHandle, 2) }}'],
            capture_output=True)
        return {"success": True, "message": f"Minimized {app_name}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def maximize_window(app_name: str) -> dict:
    try:
        subprocess.run(['powershell', '-command',
            f'$sig = \'[DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);\'; '
            f'$type = Add-Type -MemberDefinition $sig -Name "Win32Max" -Namespace "Win32Functions" -PassThru; '
            f'$proc = Get-Process | Where-Object {{$_.MainWindowTitle -like "*{app_name}*"}} | Select-Object -First 1; '
            f'if($proc){{ $type::ShowWindow($proc.MainWindowHandle, 3) }}'],
            capture_output=True)
        return {"success": True, "message": f"Maximized {app_name}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def switch_window(app_name: str) -> dict:
    try:
        subprocess.run(['powershell', '-command',
            f'$wsh = New-Object -ComObject WScript.Shell; $wsh.AppActivate("{app_name}")'],
            capture_output=True)
        return {"success": True, "message": f"Switched to {app_name}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def list_running_apps() -> dict:
    try:
        apps = list(set([
            p.info['name'] for p in psutil.process_iter(['name'])
            if p.info['name']
        ]))
        return {"success": True, "apps": sorted(apps)}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ── Keyboard & Mouse Control ───────────────────────────────

def type_text(text: str) -> dict:
    try:
        import pyautogui
        pyautogui.typewrite(text, interval=0.03)
        return {"success": True, "message": f"Typed: {text}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def press_key(key: str) -> dict:
    try:
        import pyautogui
        pyautogui.press(key)
        return {"success": True, "message": f"Pressed key: {key}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def hotkey(*keys) -> dict:
    try:
        import pyautogui
        pyautogui.hotkey(*keys)
        return {"success": True, "message": f"Hotkey: {'+'.join(keys)}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def click_mouse(x: int = None, y: int = None, button: str = "left") -> dict:
    try:
        import pyautogui
        if x is not None and y is not None:
            pyautogui.click(x, y, button=button)
        else:
            pyautogui.click(button=button)
        return {"success": True, "message": f"Clicked {button} at ({x},{y})"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def move_mouse(x: int, y: int) -> dict:
    try:
        import pyautogui
        pyautogui.moveTo(x, y, duration=0.3)
        return {"success": True, "message": f"Mouse moved to ({x},{y})"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def scroll(direction: str = "down", amount: int = 3) -> dict:
    try:
        import pyautogui
        clicks = -amount if direction == "down" else amount
        pyautogui.scroll(clicks)
        return {"success": True, "message": f"Scrolled {direction}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def get_clipboard() -> dict:
    try:
        result = subprocess.run(
            ['powershell', '-command', 'Get-Clipboard'],
            capture_output=True, text=True)
        return {"success": True, "clipboard": result.stdout.strip()}
    except Exception as e:
        return {"success": False, "error": str(e)}


def set_clipboard(text: str) -> dict:
    try:
        subprocess.run(['powershell', '-command', f'Set-Clipboard -Value "{text}"'],
            capture_output=True)
        return {"success": True, "message": "Clipboard updated"}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ── System Controls ────────────────────────────────────────

def get_system_info() -> dict:
    try:
        battery = psutil.sensors_battery()
        disks = {}
        for disk in psutil.disk_partitions():
            try:
                usage = psutil.disk_usage(disk.mountpoint)
                disks[disk.mountpoint] = {
                    "total_gb": round(usage.total / (1024**3), 2),
                    "used_gb": round(usage.used / (1024**3), 2),
                    "free_gb": round(usage.free / (1024**3), 2),
                    "percent": usage.percent
                }
            except:
                continue
        return {
            "success": True,
            "cpu_percent": psutil.cpu_percent(interval=1),
            "cpu_cores": psutil.cpu_count(),
            "ram_total_gb": round(psutil.virtual_memory().total / (1024**3), 2),
            "ram_used_gb": round(psutil.virtual_memory().used / (1024**3), 2),
            "ram_percent": psutil.virtual_memory().percent,
            "disks": disks,
            "battery_percent": battery.percent if battery else "N/A",
            "plugged_in": battery.power_plugged if battery else "N/A",
            "current_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "username": os.getenv("USERNAME"),
            "computer_name": os.getenv("COMPUTERNAME"),
            "os": platform.platform(),
            "user_folders": get_user_folders()
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


def take_screenshot(save_path: str = None) -> dict:
    try:
        import pyautogui
        if not save_path:
            save_path = str(Path.home() / "Desktop" /
                f"aegis_screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png")
        screenshot = pyautogui.screenshot()
        screenshot.save(save_path)
        return {"success": True, "message": f"Screenshot saved to {save_path}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def set_volume(level: int) -> dict:
    try:
        script = f"""
        $obj = New-Object -ComObject WScript.Shell
        $obj.SendKeys([char]174 * 50)
        $steps = [math]::Round({level} / 2)
        $obj.SendKeys([char]175 * $steps)
        """
        subprocess.run(['powershell', '-command', script], capture_output=True)
        return {"success": True, "message": f"Volume set to {level}%"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def mute_system() -> dict:
    try:
        import pyautogui
        pyautogui.press('volumemute')
        return {"success": True, "message": "System muted/unmuted"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def set_brightness(level: int) -> dict:
    try:
        subprocess.run(['powershell', '-command',
            f'(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,{level})'],
            capture_output=True)
        return {"success": True, "message": f"Brightness set to {level}%"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def shutdown_system(action: str = "shutdown") -> dict:
    try:
        commands = {
            "shutdown": "shutdown /s /t 5",
            "restart": "shutdown /r /t 5",
            "sleep": "rundll32.exe powrprof.dll,SetSuspendState 0,1,0",
            "lock": "rundll32.exe user32.dll,LockWorkStation",
            "hibernate": "shutdown /h",
            "cancel": "shutdown /a"
        }
        cmd = commands.get(action.lower(), commands["shutdown"])
        subprocess.run(cmd, shell=True)
        return {"success": True, "message": f"System {action} initiated"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def get_system_logs(lines: int = 20) -> dict:
    try:
        result = subprocess.run(['powershell', '-command',
            f'Get-EventLog -LogName System -Newest {lines} | '
            f'Select-Object TimeGenerated, EntryType, Message | ConvertTo-Json'],
            capture_output=True, text=True)
        return {"success": True, "logs": result.stdout}
    except Exception as e:
        return {"success": False, "error": str(e)}


def get_startup_programs() -> dict:
    try:
        result = subprocess.run(['powershell', '-command',
            'Get-CimInstance Win32_StartupCommand | '
            'Select-Object Name, Command, Location | ConvertTo-Json'],
            capture_output=True, text=True)
        return {"success": True, "programs": result.stdout}
    except Exception as e:
        return {"success": False, "error": str(e)}


def empty_recycle_bin() -> dict:
    try:
        subprocess.run(['powershell', '-command', 'Clear-RecycleBin -Force'],
            capture_output=True)
        return {"success": True, "message": "Recycle bin emptied"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def get_disk_cleanup() -> dict:
    try:
        result = subprocess.run(['powershell', '-command',
            'Get-PSDrive -PSProvider FileSystem | '
            'Select-Object Name, Used, Free | ConvertTo-Json'],
            capture_output=True, text=True)
        return {"success": True, "drives": result.stdout}
    except Exception as e:
        return {"success": False, "error": str(e)}


def get_installed_apps_list() -> dict:
    try:
        result = subprocess.run(['powershell', '-command',
            'Get-ItemProperty HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\* | '
            'Select-Object DisplayName, DisplayVersion | '
            'Where-Object {$_.DisplayName} | ConvertTo-Json'],
            capture_output=True, text=True)
        return {"success": True, "apps": result.stdout}
    except Exception as e:
        return {"success": False, "error": str(e)}


def set_wallpaper(image_path: str) -> dict:
    try:
        image_path = resolve_path(image_path)
        ctypes.windll.user32.SystemParametersInfoW(20, 0, image_path, 3)
        return {"success": True, "message": f"Wallpaper set to {image_path}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def create_shortcut(target: str, shortcut_name: str, location: str = "Desktop") -> dict:
    try:
        folders = get_user_folders()
        loc_path = folders.get(location.lower(), folders["desktop"])
        shortcut_path = os.path.join(loc_path, f"{shortcut_name}.lnk")
        script = f'''
        $ws = New-Object -ComObject WScript.Shell
        $sc = $ws.CreateShortcut("{shortcut_path}")
        $sc.TargetPath = "{target}"
        $sc.Save()
        '''
        subprocess.run(['powershell', '-command', script], capture_output=True)
        return {"success": True, "message": f"Shortcut created at {shortcut_path}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ── Network Operations ─────────────────────────────────────

def get_wifi_networks() -> dict:
    try:
        result = subprocess.run(['netsh', 'wlan', 'show', 'networks'],
            capture_output=True, text=True)
        return {"success": True, "networks": result.stdout}
    except Exception as e:
        return {"success": False, "error": str(e)}


def get_ip_address() -> dict:
    try:
        hostname = socket.gethostname()
        ip = socket.gethostbyname(hostname)
        result = subprocess.run(['ipconfig'], capture_output=True, text=True)
        return {"success": True, "hostname": hostname, "ip": ip, "details": result.stdout}
    except Exception as e:
        return {"success": False, "error": str(e)}


def toggle_wifi(state: str = "toggle") -> dict:
    try:
        if state == "off":
            subprocess.run(['netsh', 'interface', 'set', 'interface', 'Wi-Fi', 'disabled'],
                capture_output=True)
        else:
            subprocess.run(['netsh', 'interface', 'set', 'interface', 'Wi-Fi', 'enabled'],
                capture_output=True)
        return {"success": True, "message": f"WiFi {state}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def get_running_services() -> dict:
    try:
        result = subprocess.run(['powershell', '-command',
            'Get-Service | Where-Object {$_.Status -eq "Running"} | '
            'Select-Object Name, DisplayName | ConvertTo-Json'],
            capture_output=True, text=True)
        return {"success": True, "services": result.stdout}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ── Web & Communication ────────────────────────────────────

def search_web(query: str) -> dict:
    try:
        url = f"https://www.google.com/search?q={urllib.parse.quote(query)}"
        subprocess.Popen(f'start "" "{url}"', shell=True)
        return {"success": True, "message": f"Searching for: {query}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def open_url(url: str) -> dict:
    try:
        if not url.startswith("http"):
            url = "https://" + url
        subprocess.Popen(f'start "" "{url}"', shell=True)
        return {"success": True, "message": f"Opened {url}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def get_weather(city: str = None) -> dict:
    try:
        query = f"weather {city}" if city else "weather today"
        return search_web(query)
    except Exception as e:
        return {"success": False, "error": str(e)}


def send_email(to: str, subject: str, body: str) -> dict:
    try:
        mailto = f"mailto:{to}?subject={urllib.parse.quote(subject)}&body={urllib.parse.quote(body)}"
        subprocess.Popen(f'start "" "{mailto}"', shell=True)
        return {"success": True, "message": f"Email composer opened for {to}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ── Process Control ────────────────────────────────────────

def kill_process_by_name(name: str) -> dict:
    try:
        subprocess.run(['taskkill', '/F', '/IM', f'{name}.exe'], capture_output=True)
        return {"success": True, "message": f"Killed {name}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def kill_process_by_pid(pid: int) -> dict:
    try:
        p = psutil.Process(pid)
        p.kill()
        return {"success": True, "message": f"Killed process {pid}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def run_command(command: str) -> dict:
    """Run any raw shell command."""
    try:
        result = subprocess.run(command, shell=True,
            capture_output=True, text=True, timeout=30)
        return {
            "success": True,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "returncode": result.returncode
        }
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "Command timed out after 30 seconds"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def run_powershell(script: str) -> dict:
    """Run any PowerShell script."""
    try:
        result = subprocess.run(
            ['powershell', '-ExecutionPolicy', 'Bypass', '-command', script],
            capture_output=True, text=True, timeout=30)
        return {"success": True, "stdout": result.stdout, "stderr": result.stderr}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ── Command Router ─────────────────────────────────────────

def execute_command(intent: str, parameters: dict) -> dict:
    p = parameters
    routes = {
        # Apps & Windows
        "open_app":          lambda: open_app(p.get("app_name", "")),
        "close_app":         lambda: close_app(p.get("app_name", "")),
        "close_window":      lambda: close_window(p.get("app_name", "")),
        "minimize_window":   lambda: minimize_window(p.get("app_name", "")),
        "maximize_window":   lambda: maximize_window(p.get("app_name", "")),
        "switch_window":     lambda: switch_window(p.get("app_name", "")),
        "list_running_apps": lambda: list_running_apps(),
        # Files
        "read_file":         lambda: read_file(p.get("path", "")),
        "write_file":        lambda: write_file(p.get("path", ""), p.get("content", "")),
        "delete_file":       lambda: delete_file(p.get("path", "")),
        "list_files":        lambda: list_files(p.get("path", ".")),
        "find_file":         lambda: find_file(p.get("pattern", ""), p.get("search_path", "")),
        "create_folder":     lambda: create_folder(p.get("path", "")),
        "rename_file":       lambda: rename_file(p.get("path", ""), p.get("new_name", "")),
        "copy_file":         lambda: copy_file(p.get("src", ""), p.get("dst", "")),
        "move_file":         lambda: move_file(p.get("src", ""), p.get("dst", "")),
        "zip_files":         lambda: zip_files(p.get("source", ""), p.get("destination", "")),
        "unzip_file":        lambda: unzip_file(p.get("zip_path", ""), p.get("destination", "")),
        # System
        "system_info":       lambda: get_system_info(),
        "screenshot":        lambda: take_screenshot(p.get("path", None)),
        "set_volume":        lambda: set_volume(p.get("level", 50)),
        "mute":              lambda: mute_system(),
        "set_brightness":    lambda: set_brightness(p.get("level", 50)),
        "shutdown":          lambda: shutdown_system(p.get("action", "shutdown")),
        "get_logs":          lambda: get_system_logs(p.get("lines", 20)),
        "get_startup":       lambda: get_startup_programs(),
        "empty_recycle_bin": lambda: empty_recycle_bin(),
        "disk_info":         lambda: get_disk_cleanup(),
        "installed_apps":    lambda: get_installed_apps_list(),
        "set_wallpaper":     lambda: set_wallpaper(p.get("path", "")),
        "create_shortcut":   lambda: create_shortcut(p.get("target", ""), p.get("name", ""), p.get("location", "Desktop")),
        # Network
        "wifi_networks":     lambda: get_wifi_networks(),
        "get_ip":            lambda: get_ip_address(),
        "toggle_wifi":       lambda: toggle_wifi(p.get("state", "toggle")),
        "run_services":      lambda: get_running_services(),
        # Web
        "search_web":        lambda: search_web(p.get("query", "")),
        "open_url":          lambda: open_url(p.get("url", "")),
        "weather":           lambda: get_weather(p.get("city", None)),
        "send_email":        lambda: send_email(p.get("to", ""), p.get("subject", ""), p.get("body", "")),
        # Input
        "type_text":         lambda: type_text(p.get("text", "")),
        "press_key":         lambda: press_key(p.get("key", "")),
        "hotkey":            lambda: hotkey(*p.get("keys", [])),
        "click":             lambda: click_mouse(p.get("x"), p.get("y"), p.get("button", "left")),
        "move_mouse":        lambda: move_mouse(p.get("x", 0), p.get("y", 0)),
        "scroll":            lambda: scroll(p.get("direction", "down"), p.get("amount", 3)),
        "get_clipboard":     lambda: get_clipboard(),
        "set_clipboard":     lambda: set_clipboard(p.get("text", "")),
        # Processes
        "kill_process":      lambda: kill_process_by_name(p.get("name", "")),
        "kill_pid":          lambda: kill_process_by_pid(p.get("pid", 0)),
        "run_command":       lambda: run_command(p.get("command", "")),
        "run_powershell":    lambda: run_powershell(p.get("script", "")),
    }

    handler = routes.get(intent)
    if handler:
        return handler()
    return {"success": False, "error": f"Unknown intent: {intent}"}