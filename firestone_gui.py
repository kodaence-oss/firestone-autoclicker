# Part of the firestone_autoclicker fork by kodaence-oss (GPL-3.0, based on Marco Sulla's firestone_autoclicker).
"""Firestone Autoclicker: one window with every choice.

Start it with:  python firestone.py        (no arguments)
or double-click  Start Firestone.bat

Every button simply runs firestone.py with the right options and shows what it 
prints, so everything here also works from the command line.
"""

import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

BASE = Path(__file__).resolve().parent
SCRIPT = BASE / "firestone.py"
INI = BASE / "firestone.ini"
IMAGE_DIR = BASE / "image"
LOG_CSV = BASE / "firestone_log.csv"
XLSX = BASE / "firestone_stats.xlsx"

VERBOSITY = {"Quiet (errors only)": "quiet", "Normal": "info", "Everything (debug)": "debug"}


# --------------------------------------------------------------------------
# pure helpers (tested without any window)
# --------------------------------------------------------------------------

def bot_args(mode="normal", prestige=True, dust=False, tavern=True, 
             events=False, verbosity="quiet", switch=True):
    args = ["fire"] if mode == "fire" else []
    args.append("--no-gui")
    
    if not prestige:
        args.append("--no-prestige")
    
    if dust:
        args.append("--spend-dust")
    
    if not tavern:
        args.append("--no-tavern")
    
    if events:
        args.append("--events")
    
    if verbosity == "info":
        args.append("--verbose")
    elif verbosity == "debug":
        args.append("--debug")
    
    if not switch:
        args.append("--no-switch")
    
    return args


def image_names(image_dir=IMAGE_DIR):
    return sorted(
        p.stem for p in Path(image_dir).glob("*.png") 
        if not p.stem.endswith("_original")
    )


def python_exe():
    """python.exe even when this window was started with pythonw.exe."""
    exe = Path(sys.executable)
    
    if exe.name.lower() == "pythonw.exe":
        console = exe.with_name("python.exe")
        
        if console.exists():
            return str(console)
    
    return str(exe)


def open_path(path):
    path = str(path)
    
    if hasattr(os, "startfile"):
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


class Runner:
    """Runs firestone.py with some arguments and reports its output lines."""
    
    def __init__(self, on_line, on_exit, script=SCRIPT, cwd=BASE):
        self.on_line, self.on_exit = on_line, on_exit
        self.script, self.cwd = script, cwd
        self.proc = None
    
    @property
    def running(self):
        return self.proc is not None and self.proc.poll() is None
    
    def start(self, args):
        if self.running:
            raise RuntimeError("something is already running")
        
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        self.proc = subprocess.Popen(
            [python_exe(), "-u", str(self.script), *args],
            cwd=str(self.cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, text=True, encoding="utf-8", 
            errors="replace", bufsize=1, env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()
    
    def _read(self, proc):
        for line in proc.stdout:
            self.on_line(line.rstrip("\r\n"))
        
        self.on_exit(proc.wait())
    
    def stop(self):
        if self.running:
            self.proc.terminate()
            
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()


# --------------------------------------------------------------------------
# the window
# --------------------------------------------------------------------------

class App:
    def __init__(self, tk, ttk, filedialog, messagebox, scrolledtext, runner_cls=Runner):
        self.tk, self.ttk = tk, ttk
        self.filedialog, self.messagebox = filedialog, messagebox
        self.lines = queue.Queue()
        self.exited = queue.Queue()
        self.runner = runner_cls(self.lines.put, self.exited.put)
        self.title = ""
        
        self.root = tk.Tk()
        self.root.title("Firestone Autoclicker")
        self.root.geometry("860x740")
        self.root.minsize(760, 600)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        
        self.mode = tk.StringVar(value="normal")
        self.prestige = tk.BooleanVar(value=True)
        self.dust = tk.BooleanVar(value=False)
        self.tavern = tk.BooleanVar(value=True)
        self.events = tk.BooleanVar(value=False)
        self.switch = tk.BooleanVar(value=True)
        self.verbosity = tk.StringVar(value="Quiet (errors only)")
        self.image = tk.StringVar(value="guild")
        self.status = tk.StringVar(value="Ready")
        self.buttons = []
        
        self._build(scrolledtext)
        self._build_compact()
        self.root.after(150, self.poll)
    
    # ---- layout ----
    
    def _button(self, parent, text, command, **grid):
        b = self.ttk.Button(parent, text=text, command=command)
        b.grid(sticky="ew", padx=4, pady=3, **grid)
        self.buttons.append(b)
        return b
    
    def _build(self, scrolledtext):
        ttk, tk = self.ttk, self.tk
        outer = ttk.Frame(self.root, padding=10)
        outer.pack(fill="both", expand=True)
        
        # --- bot ---
        bot = ttk.LabelFrame(outer, text=" The bot ", padding=8)
        bot.pack(fill="x")
        
        ttk.Radiobutton(bot, text="Normal", variable=self.mode, 
                        value="normal").grid(row=0, column=0, sticky="w")
        ttk.Radiobutton(bot, text="Fire (the guardian also attacks: faster restart after prestige)", 
                        variable=self.mode, value="fire").grid(row=0, column=1, columnspan=3, sticky="w")
        
        for i, (text, var) in enumerate((
            ("Auto-upgrade heroes and prestige", self.prestige),
            ("Alchemist dust researches", self.dust),
            ("Use the Tavern", self.tavern),
            ("Event: Decorated Heroes stars", self.events),
            ("Switch to the game window first", self.switch),
        )):
            ttk.Checkbutton(bot, text=text, variable=var).grid(
                row=1 + i // 3, column=i % 3, sticky="w", padx=4, pady=2)
        
        ttk.Label(bot, text="Log detail:").grid(row=3, column=0, sticky="e", pady=4)
        ttk.Combobox(bot, textvariable=self.verbosity, values=list(VERBOSITY), 
                     state="readonly", width=22).grid(row=3, column=1, sticky="w")
        self.start_button = ttk.Button(bot, text="\u25b6  Start the bot", command=self.start_bot)
        self.start_button.grid(row=3, column=2, sticky="ew", padx=4)
        self.buttons.append(self.start_button)
        ttk.Button(bot, text="\u25a0  Stop", command=self.stop).grid(row=3, column=3, sticky="ew", padx=4)
        for c in range(4):
            bot.columnconfigure(c, weight=1)
        
        # --- setup ---
        setup = ttk.LabelFrame(outer, text=" First-time setup / repair (open the game on its MAIN screen first) ", padding=8)
        setup.pack(fill="x", pady=(8, 0))
        self._button(setup, "1. Detect game size and fix the guild icon", self.auto_setup, row=0, column=0, columnspan=2)
        self._button(setup, "Check which images match", self.check_images, row=0, column=2)
        ttk.Label(setup, text="Image:").grid(row=1, column=0, sticky="e")
        self.image_box = ttk.Combobox(setup, textvariable=self.image, values=image_names(), width=26)
        self.image_box.grid(row=1, column=1, sticky="ew", padx=4)
        self._button(setup, "Re-crop with the mouse", self.recrop, row=1, column=2)
        self._button(setup, "Refresh from the screen", self.refresh, row=2, column=2)
        self._button(setup, "Edit settings (firestone.ini)", lambda: self.open(INI), row=2, column=0, columnspan=2)
        for c in range(3):
            setup.columnconfigure(c, weight=1)
        
        # --- stats ---
        stats = ttk.LabelFrame(outer, text=" Stats and logs ", padding=8)
        stats.pack(fill="x", pady=(8, 0))
        self._button(stats, "Watch and save hero / war machine stats", self.stats_watch, row=0, column=0)
        self._button(stats, "Read stats from screenshots...", self.stats_files, row=0, column=1)
        self._button(stats, "Open the stats spreadsheet", lambda: self.open(XLSX), row=0, column=2)
        self._button(stats, "Report: what the bot did", self.summary, row=1, column=0)
        self._button(stats, "Open the activity log", lambda: self.open(LOG_CSV), row=1, column=1)
        for c in range(3):
            stats.columnconfigure(c, weight=1)
        
        # --- output ---
        out = ttk.LabelFrame(outer, text=" Output ", padding=6)
        out.pack(fill="both", expand=True, pady=(8, 0))
        self.output = scrolledtext.ScrolledText(out, height=12, wrap="word", state="disabled")
        self.output.pack(fill="both", expand=True)
        bar = ttk.Frame(out)
        bar.pack(fill="x", pady=(4, 0))
        ttk.Label(bar, textvariable=self.status).pack(side="left")
        ttk.Button(bar, text="Clear", command=self.clear).pack(side="right")
    
    def _build_compact(self):
        """Small always-on-top bar shown while something runs, so it can be 
        stopped even when the game covers the screen."""
        tk, ttk = self.tk, self.ttk
        self.compact = tk.Toplevel(self.root)
        self.compact.withdraw()
        self.compact.overrideredirect(True)
        self.compact.attributes("-topmost", True)
        self.compact_text = tk.StringVar(value="")
        ttk.Label(self.compact, textvariable=self.compact_text, width=44).pack(side="left", padx=4)
        ttk.Button(self.compact, text="Stop", width=6, command=self.stop).pack(side="left", padx=2)
        ttk.Button(self.compact, text="Window", width=8, command=self.show_window).pack(side="left", padx=2)
    
    # ---- running things ----
    
    def run(self, args, title):
        if self.runner.running:
            self.messagebox.showinfo("Busy", "Something is already running. Press Stop first.")
            return
        
        self.title = title
        self.append(f"\n=== {title} ===  (firestone.py {' '.join(args)})")
        self.status.set(f"Running: {title}")
        self.compact_text.set(f"{title} ...")
        
        for b in self.buttons:
            b.state(["disabled"])
        
        try:
            self.runner.start(args)
        except Exception as e:
            self.append(f"Could not start: {e}")
            self.finish(-1)
            return
        
        # get out of the way: the script looks at the screen and clicks it
        self.root.iconify()
        width = self.root.winfo_screenwidth()
        self.compact.geometry(f"420x28+{max(0, width - 700)}+0")
        self.compact.deiconify()
    
    def finish(self, code):
        self.compact.withdraw()
        self.root.deiconify()
        self.status.set(f"Finished: {self.title} (exit code {code})")
        
        for b in self.buttons:
            b.state(["!disabled"])
    
    def poll(self):
        try:
            while True:
                line = self.lines.get_nowait()
                self.append(line)
                
                if line.strip():
                    self.compact_text.set(line.strip()[:60])
        except queue.Empty:
            pass
        
        try:
            self.finish(self.exited.get_nowait())
        except queue.Empty:
            pass
        
        self.root.after(150, self.poll)
    
    def append(self, text):
        self.output.configure(state="normal")
        self.output.insert("end", text + "\n")
        self.output.see("end")
        self.output.configure(state="disabled")
    
    def clear(self):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.configure(state="disabled")
    
    def stop(self):
        if self.runner.running:
            self.runner.stop()
            self.append("--- stopped ---")
    
    def show_window(self):
        self.root.deiconify()
        self.root.lift()
    
    def open(self, path):
        if not Path(path).exists():
            self.messagebox.showinfo("Not there yet", f"{Path(path).name} does not exist yet.")
            return
        
        open_path(path)
    
    def on_close(self):
        if self.runner.running and not self.messagebox.askyesno("Quit", "Something is running. Stop it and quit?"):
            return
        
        self.runner.stop()
        self.root.destroy()
    
    # ---- the buttons ----
    
    def start_bot(self):
        level = VERBOSITY.get(self.verbosity.get(), "quiet")
        self.run(bot_args(self.mode.get(), self.prestige.get(), self.dust.get(), 
                          self.tavern.get(), self.events.get(), level, self.switch.get()),
                 "The bot")
    
    def auto_setup(self):
        self.run(["--no-gui", "--auto-scale"], "Detect game size and fix the guild icon")
    
    def check_images(self):
        self.run(["--no-gui", "--check-images"], "Check images")
    
    def recrop(self):
        self.run(["--no-gui", "--recrop", self.image.get()], f"Re-crop {self.image.get()}")
    
    def refresh(self):
        self.run(["--no-gui", "--refresh-image", self.image.get()], f"Refresh {self.image.get()}")
    
    def stats_watch(self):
        self.run(["--no-gui", "--stats"], "Watching stats")
    
    def stats_files(self):
        files = self.filedialog.askopenfilenames(
            title="Hero / war machine screenshots", 
            filetypes=[("Images", "*.png *.jpg *.jpeg"), ("All files", "*.*")])
        
        if files:
            self.run(["--no-gui", "--stats-file", *files], "Reading screenshots")
    
    def summary(self):
        self.run(["--no-gui", "--summary"], "Report")


# --------------------------------------------------------------------------
# no window available: numbered menu in the console
# --------------------------------------------------------------------------

MENU = [
    ("Start the bot", ["--no-gui"]),
    ("Start the bot, fire mode", ["fire", "--no-gui"]),
    ("Start the bot without auto-prestige", ["--no-gui", "--no-prestige"]),
    ("1st setup: detect game size and fix the guild icon (game on main screen)", ["--no-gui", "--auto-scale"]),
    ("Check which images match", ["--no-gui", "--check-images"]),
    ("Watch and save hero / war machine stats", ["--no-gui", "--stats"]),
    ("Report: what the bot did", ["--no-gui", "--summary"]),
]


def console_menu(input_fn=input, call=subprocess.call):
    while True:
        print("\nFirestone Autoclicker")
        
        for i, (text, _) in enumerate(MENU, 1):
            print(f"  {i}. {text}")
        
        print("  r. Re-crop an image with the mouse")
        print("  q. Quit")
        choice = input_fn("> ").strip().lower()
        
        if choice in ("q", "quit", ""):
            return
        
        if choice == "r":
            name = input_fn("Image name (e.g. guild): ").strip()
            args = ["--no-gui", "--recrop", name] if name else None
        elif choice.isdigit() and 1 <= int(choice) <= len(MENU):
            args = MENU[int(choice) - 1][1]
        else:
            print("Not a choice.")
            continue
        
        if args:
            call([python_exe(), str(SCRIPT), *args], cwd=str(BASE))


def run():
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, scrolledtext, ttk
        app = App(tk, ttk, filedialog, messagebox, scrolledtext)
    except Exception as e:   # no tkinter / no display
        print(f"(No window available: {e}. Using the text menu.)")
        console_menu()
        return
    
    app.root.mainloop()


if __name__ == "__main__":
    run()
