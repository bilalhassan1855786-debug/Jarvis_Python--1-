import tkinter as tk
from tkinter import scrolledtext, messagebox
import speech_recognition as sr
import pyttsx3
import os
import webbrowser
import threading
import subprocess
import psutil
import json

# ── TTS engine ───────────────────────────────────────────────────────────────
engine = pyttsx3.init()
engine_lock = threading.Lock()


def speak(text):
    with engine_lock:
        engine.say(text)
        engine.runAndWait()


# ── Detect default browser ────────────────────────────────────────────────────
def get_default_browser_process():
    try:
        result = subprocess.check_output(
            ["xdg-settings", "get", "default-web-browser"], text=True
        ).strip().lower()
        if "firefox"  in result: return "firefox"
        if "chromium" in result: return "chromium"
        if "chrome"   in result: return "chrome"
        if "edge"     in result: return "msedge"
        if "opera"    in result: return "opera"
        return result.replace(".desktop", "").split("-")[0]
    except Exception:
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice",
            )
            browser, _ = winreg.QueryValueEx(key, "ProgId")
            browser = browser.lower()
            if "firefox" in browser: return "firefox"
            if "chrome"  in browser: return "chrome"
            if "edge"    in browser: return "msedge"
            if "opera"   in browser: return "opera"
            return "chrome"
        except Exception:
            return "chrome"


DEFAULT_BROWSER = get_default_browser_process()
print(f"[Jarvis] Detected default browser: {DEFAULT_BROWSER}")


# ── Speech recognition ────────────────────────────────────────────────────────
def take_command():
    r = sr.Recognizer()
    try:
        with sr.Microphone() as source:
            r.adjust_for_ambient_noise(source, duration=0.5)
            r.pause_threshold = 1
            audio = r.listen(source, timeout=10, phrase_time_limit=8)
        return r.recognize_google(audio).lower()
    except Exception:
        return "none"


# ── Process helpers ───────────────────────────────────────────────────────────
def close_app_by_name(name):
    """Kill all processes whose name contains `name` (case-insensitive)."""
    killed = 0
    for proc in psutil.process_iter(["name", "pid"]):
        try:
            if name.lower() in proc.info["name"].lower():
                proc.kill()
                killed += 1
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    return killed > 0


# ── Built-in close targets ────────────────────────────────────────────────────
# keyword that must appear after "close" → process name to kill
BUILTIN_CLOSE = {
    "notepad":    "notepad",
    "calculator": "calculator",
    "browser" : DEFAULT_BROWSER,
    "chrome":     "chrome",
    "firefox":    "firefox",
    "edge":       "msedge",
    "vlc":        "vlc",
    "spotify":    "spotify",
    "youtube":    DEFAULT_BROWSER,   # YouTube lives inside the browser
}

# ── Persistence ───────────────────────────────────────────────────────────────
COMMANDS_FILE = "jarvis_commands.json"


def load_commands():
    try:
        with open(COMMANDS_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return []


def save_commands(commands):
    with open(COMMANDS_FILE, "w") as f:
        json.dump(commands, f, indent=2)


# ── Main application ──────────────────────────────────────────────────────────
class JarvisApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Jarvis — Voice Assistant")
        self.geometry("780x620")
        self.resizable(True, True)
        self.configure(bg="#0d1117")
        self.listening = False
        self.custom_commands = []
        self._build_ui()
        self.custom_commands = load_commands()
        self._refresh_custom_list()

    # ── UI ────────────────────────────────────────────────────────────────────
    def _build_ui(self):
        BG       = "#0d1117"
        PANEL    = "#161b22"
        ACCENT   = "#58a6ff"
        ACCENT2  = "#3fb950"
        RED      = "#f85149"
        TEXT     = "#e6edf3"
        SUBTEXT  = "#8b949e"
        BORDER   = "#30363d"
        BTN_FONT = ("Consolas", 10, "bold")
        LBL_FONT = ("Consolas", 9)

        # Header
        header = tk.Frame(self, bg=BG)
        header.pack(fill="x", padx=20, pady=(18, 0))
        tk.Label(header, text="◈  JARVIS", font=("Consolas", 18, "bold"),
                 fg=ACCENT, bg=BG).pack(side="left")
        tk.Label(header, text="Voice Command Interface", font=("Consolas", 9),
                 fg=SUBTEXT, bg=BG).pack(side="left", padx=12, pady=4)
        self.status_dot = tk.Label(header, text="●", font=("Consolas", 14),
                                   fg=SUBTEXT, bg=BG)
        self.status_dot.pack(side="right")
        self.status_lbl = tk.Label(header, text="Idle", font=LBL_FONT,
                                   fg=SUBTEXT, bg=BG)
        self.status_lbl.pack(side="right", padx=6)

        tk.Frame(self, bg=BORDER, height=1).pack(fill="x", padx=20, pady=10)

        # Body
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=20)

        # Log panel
        log_frame = tk.Frame(body, bg=PANEL, bd=0,
                             highlightbackground=BORDER, highlightthickness=1)
        log_frame.pack(side="left", fill="both", expand=True)
        tk.Label(log_frame, text="ACTIVITY LOG", font=("Consolas", 8, "bold"),
                 fg=SUBTEXT, bg=PANEL, anchor="w").pack(fill="x", padx=10, pady=(8, 2))
        self.log = scrolledtext.ScrolledText(
            log_frame, bg=PANEL, fg=TEXT, font=("Consolas", 10),
            insertbackground=ACCENT, relief="flat", bd=0,
            selectbackground=ACCENT, wrap="word", state="disabled",
        )
        self.log.pack(fill="both", expand=True, padx=6, pady=(0, 8))
        self.log.tag_config("heard",  foreground="#79c0ff")
        self.log.tag_config("action", foreground=ACCENT2)
        self.log.tag_config("warn",   foreground="#f0883e")
        self.log.tag_config("error",  foreground=RED)
        self.log.tag_config("system", foreground=SUBTEXT)

        # Sidebar
        side = tk.Frame(body, bg=BG, width=210)
        side.pack(side="right", fill="y", padx=(14, 0))
        side.pack_propagate(False)

        self.listen_btn = tk.Button(
            side, text="⬤  START LISTENING",
            font=BTN_FONT, fg="#0d1117", bg=ACCENT2,
            activebackground="#2ea043", activeforeground="#0d1117",
            relief="flat", bd=0, cursor="hand2", pady=10,
            command=self._toggle_listen,
        )
        self.listen_btn.pack(fill="x", pady=(0, 8))

        tk.Button(
            side, text="⌫  CLEAR LOG",
            font=BTN_FONT, fg=TEXT, bg=PANEL,
            activebackground=BORDER, activeforeground=TEXT,
            relief="flat", bd=0, cursor="hand2", pady=8,
            highlightbackground=BORDER, highlightthickness=1,
            command=self._clear_log,
        ).pack(fill="x", pady=(0, 14))

        tk.Frame(side, bg=BORDER, height=1).pack(fill="x", pady=(0, 10))

        # Built-in commands reference
        tk.Label(side, text="BUILT-IN COMMANDS", font=("Consolas", 8, "bold"),
                 fg=SUBTEXT, bg=BG, anchor="w").pack(fill="x")
        builtins = [
            ("open notepad",    "App"),
            ("open calculator", "App"),
            ("open chrome",     "App"),
            ("open browser",     "App"),
            ("open youtube",    "URL"),
            ("close [app]",     "Kill"),
            ("stop / exit",     "Quit"),
        ]
        for cmd, kind in builtins:
            row = tk.Frame(side, bg=BG)
            row.pack(fill="x", pady=1)
            color = {"App": ACCENT, "URL": ACCENT2, "Kill": RED, "Quit": "#f0883e"}[kind]
            tk.Label(row, text=f"[{kind}]", font=("Consolas", 7, "bold"),
                     fg=color, bg=BG, width=6, anchor="w").pack(side="left")
            tk.Label(row, text=cmd, font=("Consolas", 8),
                     fg=TEXT, bg=BG, anchor="w").pack(side="left", padx=4)

        tk.Frame(side, bg=BORDER, height=1).pack(fill="x", pady=10)

        tk.Button(
            side, text="＋  ADD COMMAND",
            font=BTN_FONT, fg=TEXT, bg="#21262d",
            activebackground=BORDER, activeforeground=TEXT,
            relief="flat", bd=0, cursor="hand2", pady=8,
            highlightbackground=BORDER, highlightthickness=1,
            command=self._open_add_dialog,
        ).pack(fill="x")

        tk.Label(side, text="CUSTOM COMMANDS", font=("Consolas", 8, "bold"),
                 fg=SUBTEXT, bg=BG, anchor="w").pack(fill="x", pady=(10, 4))
        self.custom_frame = tk.Frame(side, bg=BG)
        self.custom_frame.pack(fill="both", expand=True)

        # Bottom bar
        tk.Frame(self, bg=BORDER, height=1).pack(fill="x", padx=20, pady=(10, 0))
        bottom = tk.Frame(self, bg=BG)
        bottom.pack(fill="x", padx=20, pady=8)
        tk.Label(
            bottom,
            text='Say "open/close [name]"  •  "stop" or "exit" to quit',
            font=("Consolas", 8), fg=SUBTEXT, bg=BG,
        ).pack(side="left")

        self._log("System ready. Press START LISTENING.", "system")

    # ── Logging ───────────────────────────────────────────────────────────────
    def _log(self, msg, tag="system"):
        self.log.configure(state="normal")
        self.log.insert("end", f"›  {msg}\n", tag)
        self.log.see("end")
        self.log.configure(state="disabled")

    def _clear_log(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    # ── Status ────────────────────────────────────────────────────────────────
    def _set_status(self, text, color):
        self.status_lbl.config(text=text, fg=color)
        self.status_dot.config(fg=color)

    # ── Listen toggle ─────────────────────────────────────────────────────────
    def _toggle_listen(self):
        if self.listening:
            self.listening = False
            self.listen_btn.config(text="⬤  START LISTENING", bg="#3fb950",
                                   activebackground="#2ea043")
            self._set_status("Idle", "#8b949e")
            self._log("Stopped listening.", "system")
        else:
            self.listening = True
            self.listen_btn.config(text="◼  STOP LISTENING", bg="#f85149",
                                   activebackground="#da3633")
            self._set_status("Listening…", "#3fb950")
            self._log("Listening started.", "system")
            threading.Thread(target=self._listen_loop, daemon=True).start()

    # ── Listen loop ───────────────────────────────────────────────────────────
    def _listen_loop(self):
        while self.listening:
            self.after(0, self._set_status, "Listening…", "#3fb950")
            command = take_command()
            if command == "none":
                continue
            self.after(0, self._log, f'Heard: "{command}"', "heard")
            self.after(0, self._process_command, command)

    # ── Command processing ────────────────────────────────────────────────────
    def _process_command(self, command):

        # ── Stop / exit ───────────────────────────────────────────────────────
        if "stop" in command or "exit" in command:
            self._log("Goodbye!", "warn")
            speak("Goodbye!")
            self.after(800, self.destroy)
            return

        wants_close = "close" in command

        # ── Built-in close commands ───────────────────────────────────────────
        if wants_close:
            for keyword, proc in BUILTIN_CLOSE.items():
                if keyword in command:
                    ok = close_app_by_name(proc)
                    if ok:
                        self._log(f"Closed: {keyword}", "action")
                        speak(f"Closed {keyword}")
                    else:
                        self._log(f"Not running: {keyword}", "warn")
                        speak(f"Could not find {keyword}")
                    return

        # ── Built-in open commands ────────────────────────────────────────────
        if not wants_close:
            if "open notepad" in command:
                self._log("Opening Notepad", "action")
                speak("Opening Notepad")
                os.system("notepad")
                return

            if "open calculator" in command:
                self._log("Opening Calculator", "action")
                speak("Opening Calculator")
                os.system("calc")
                return

            if "open chrome" in command:
                self._log("Opening Chrome", "action")
                speak("Opening Chrome")
                os.system("start chrome")
                return

            if "open browser" in command:
                self._log(f"Opening browser: {DEFAULT_BROWSER}", "action")
                speak("Opening browser")
                webbrowser.open("https://www.google.com")
                return

            if "open youtube" in command:
                self._log("Opening YouTube", "action")
                speak("Opening YouTube")
                webbrowser.open("https://www.youtube.com")
                return

        # ── Custom commands ───────────────────────────────────────────────────
        for entry in self.custom_commands:
            trigger = entry["trigger"]   # e.g. "whatsapp"

            if trigger not in command:
                continue

            cmd_type = entry["type"]     # "app" | "url" | "close"

            # CLOSE intent (said "close whatsapp" or entry is explicitly a close cmd)
            if wants_close or cmd_type == "close":
                if cmd_type == "url":
                    # URLs live inside the browser — close the browser
                    proc = DEFAULT_BROWSER
                else:
                    # For app/close type use process_name field, fall back to trigger
                    proc = entry.get("process_name") or trigger

                ok = close_app_by_name(proc)
                if ok:
                    self._log(f"Closed: {proc}", "action")
                    speak(f"Closed {trigger}")
                else:
                    self._log(f"Not running: {proc}", "warn")
                    speak(f"Could not find {trigger}")
                return

            # OPEN intent
            if cmd_type == "app":
                self._log(f"Running: {entry['action']}", "action")
                speak(f"Opening {trigger}")
                threading.Thread(
                    target=lambda a=entry["action"]: os.system(a), daemon=True
                ).start()
                return

            if cmd_type == "url":
                self._log(f"Opening URL: {entry['action']}", "action")
                speak(f"Opening {trigger}")
                webbrowser.open(entry["action"])
                return

        # ── Nothing matched ───────────────────────────────────────────────────
        self._log(f'Not recognized: "{command}"', "warn")
        speak("Command not recognized")

    # ── Add command dialog ────────────────────────────────────────────────────
    def _open_add_dialog(self):
        BG     = "#0d1117"
        PANEL  = "#161b22"
        ACCENT = "#58a6ff"
        TEXT   = "#e6edf3"
        BORDER = "#30363d"
        SUBTEXT= "#8b949e"

        dialog = tk.Toplevel(self)
        dialog.title("Add Command")
        dialog.geometry("460x340")
        dialog.configure(bg=BG)
        dialog.resizable(False, False)
        dialog.grab_set()

        def lbl(parent, text):
            return tk.Label(parent, text=text, font=("Consolas", 9),
                            fg=SUBTEXT, bg=BG, anchor="w")

        def entry_field(parent):
            return tk.Entry(
                parent, font=("Consolas", 10), bg=PANEL, fg=TEXT,
                insertbackground=ACCENT, relief="flat", bd=0,
                highlightbackground=BORDER, highlightthickness=1,
            )

        tk.Label(dialog, text="ADD NEW COMMAND", font=("Consolas", 11, "bold"),
                 fg=ACCENT, bg=BG).pack(pady=(16, 10))

        form = tk.Frame(dialog, bg=BG)
        form.pack(fill="x", padx=24)

        # Trigger
        lbl(form, 'Voice trigger  (e.g. "whatsapp", "maps")').pack(fill="x")
        e_trigger = entry_field(form)
        e_trigger.pack(fill="x", ipady=6, pady=(2, 10))

        # Type
        lbl(form, "Command type").pack(fill="x")
        type_var = tk.StringVar(value="url")
        type_frame = tk.Frame(form, bg=BG)
        type_frame.pack(fill="x", pady=(2, 10))

        # Process name (shown only for app type)
        proc_lbl  = lbl(form, "Process name  (e.g. whatsapp, spotify)  — for closing")
        e_proc    = entry_field(form)

        action_lbl = lbl(form, "Action  (URL or shell command)")
        e_action   = entry_field(form)

        def on_type_change(*_):
            t = type_var.get()
            proc_lbl.pack_forget()
            e_proc.pack_forget()
            action_lbl.pack_forget()
            e_action.pack_forget()

            if t == "app":
                action_lbl.config(text="Shell command  (e.g. whatsapp, spotify)")
                action_lbl.pack(fill="x")
                e_action.pack(fill="x", ipady=6, pady=(2, 6))
                proc_lbl.pack(fill="x")
                e_proc.pack(fill="x", ipady=6, pady=(2, 10))
            elif t == "url":
                action_lbl.config(text="URL  (e.g. https://web.whatsapp.com)")
                action_lbl.pack(fill="x")
                e_action.pack(fill="x", ipady=6, pady=(2, 10))
            # close type needs only a process name
            else:
                proc_lbl.config(text="Process name to kill  (e.g. whatsapp)")
                proc_lbl.pack(fill="x")
                e_proc.pack(fill="x", ipady=6, pady=(2, 10))

        for val, label in [("url", "Open URL"), ("app", "Run App"), ("close", "Close App")]:
            tk.Radiobutton(
                type_frame, text=label, variable=type_var, value=val,
                font=("Consolas", 9), fg=TEXT, bg=BG,
                selectcolor="#21262d", activebackground=BG, activeforeground=TEXT,
                relief="flat", bd=0, command=on_type_change,
            ).pack(side="left", padx=(0, 14))

        on_type_change()   # initialise visible fields

        # Buttons
        btn_row = tk.Frame(dialog, bg=BG)
        btn_row.pack(pady=(6, 16))

        def save():
            trigger  = e_trigger.get().strip().lower()
            action   = e_action.get().strip()
            proc     = e_proc.get().strip()
            cmd_type = type_var.get()

            if not trigger:
                messagebox.showwarning("Missing field", "Trigger phrase is required.", parent=dialog)
                return
            if cmd_type in ("url", "app") and not action:
                messagebox.showwarning("Missing field", "Action field is required.", parent=dialog)
                return
            if cmd_type == "close" and not proc:
                messagebox.showwarning("Missing field", "Process name is required.", parent=dialog)
                return

            entry = {
                "trigger":      trigger,
                "type":         cmd_type,
                "action":       action,
                "process_name": proc or trigger,  # fallback to trigger word for closing
            }
            self.custom_commands.append(entry)
            save_commands(self.custom_commands)
            self._refresh_custom_list()
            self._log(f'Added: "{trigger}" → {cmd_type}: {action or proc}', "system")
            dialog.destroy()

        tk.Button(btn_row, text="SAVE", font=("Consolas", 9, "bold"),
                  fg="#0d1117", bg=ACCENT, activebackground="#79c0ff",
                  relief="flat", bd=0, padx=20, pady=7, cursor="hand2",
                  command=save).pack(side="left", padx=6)

        tk.Button(btn_row, text="CANCEL", font=("Consolas", 9),
                  fg=TEXT, bg="#21262d", activebackground=BORDER,
                  relief="flat", bd=0, padx=20, pady=7, cursor="hand2",
                  command=dialog.destroy).pack(side="left", padx=6)

    # ── Custom commands list ──────────────────────────────────────────────────
    def _refresh_custom_list(self):
        for w in self.custom_frame.winfo_children():
            w.destroy()

        BG     = "#0d1117"
        TEXT   = "#e6edf3"
        SUBTEXT= "#8b949e"
        RED    = "#f85149"
        ACCENT = "#58a6ff"
        ACCENT2= "#3fb950"

        if not self.custom_commands:
            tk.Label(self.custom_frame, text="No custom commands yet.",
                     font=("Consolas", 8), fg=SUBTEXT, bg=BG).pack(anchor="w")
            return

        for i, entry in enumerate(self.custom_commands):
            row = tk.Frame(self.custom_frame, bg=BG)
            row.pack(fill="x", pady=1)
            color = {"url": ACCENT2, "app": ACCENT, "close": RED}.get(entry["type"], SUBTEXT)
            tag   = {"url": "URL",   "app": "APP",  "close": "KILL"}.get(entry["type"], "?")
            tk.Label(row, text=f"[{tag}]", font=("Consolas", 7, "bold"),
                     fg=color, bg=BG, width=6, anchor="w").pack(side="left")
            tk.Label(row, text=entry["trigger"], font=("Consolas", 8),
                     fg=TEXT, bg=BG, anchor="w").pack(side="left", padx=2)
            tk.Button(row, text="✕", font=("Consolas", 7), fg=SUBTEXT, bg=BG,
                      activeforeground=RED, activebackground=BG,
                      relief="flat", bd=0, cursor="hand2",
                      command=lambda idx=i: self._delete_command(idx),
                      ).pack(side="right")

    def _delete_command(self, index):
        if 0 <= index < len(self.custom_commands):
            removed = self.custom_commands.pop(index)
            save_commands(self.custom_commands)
            self._log(f'Removed: "{removed["trigger"]}"', "system")
            self._refresh_custom_list()


# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app = JarvisApp()
    app.mainloop()