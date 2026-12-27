"""Interfaz gráfica local para yt-dlp y ffmpeg en Windows 11."""

from __future__ import annotations

import ctypes
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Callable

def get_app_dir() -> Path:
    """Devuelve la carpeta base de la app tanto en desarrollo (.py) como empaquetada (.exe)."""
    if getattr(sys, "frozen", False):
        return Path(os.path.dirname(os.path.abspath(sys.executable)))
    return Path(os.path.dirname(os.path.abspath(__file__)))


APP_TITLE = "YT-DLP Downloader · Windows 11"
APP_DIR = get_app_dir()
LOCAL_BIN_DIR = APP_DIR / "bin"

RESOLUTIONS = [
    ("Máxima", None),
    ("2160p (4K)", 2160),
    ("1440p (2K)", 1440),
    ("1080p (Full HD)", 1080),
    ("720p (HD)", 720),
    ("480p", 480),
    ("360p", 360),
]

# Patrones para parsear la salida estándar de yt-dlp (--newline)
RE_PROGRESS = re.compile(
    r"\[download\]\s+(?P<pct>\d{1,3}(?:\.\d+)?)%"
    r"(?:\s+of\s+(?:~?\s*)?(?P<size>[\d.]+[A-Za-z]+))?"
    r"(?:\s+at\s+(?P<speed>(?:Unknown|\S+)))?"
    r"(?:\s+ETA\s+(?P<eta>(?:Unknown|\S+)))?"
)
RE_PLAYLIST_ITEM = re.compile(
    r"\[download\]\s+Downloading\s+(?:item|video)\s+(?P<idx>\d+)\s+of\s+(?P<total>\d+)",
    re.IGNORECASE,
)
RE_ALREADY_DOWNLOADED = re.compile(r"\[download\]\s+.*\s+has already been downloaded", re.IGNORECASE)
RE_MERGER = re.compile(r"^\[Merger\]", re.IGNORECASE)
RE_EXTRACT_AUDIO = re.compile(r"^\[ExtractAudio\]", re.IGNORECASE)
RE_FFMPEG = re.compile(r"^\[(?:VideoConvertor|VideoRemuxer|Fixup|ModifyChapters)\]", re.IGNORECASE)
RE_DEST = re.compile(r"^\[(?:download|Merger|ExtractAudio)\]\s+(?:Destination|Merging formats into|Deleting original file)", re.IGNORECASE)
RE_ERROR = re.compile(r"^(?:ERROR:|error:)", re.IGNORECASE)
RE_WARNING = re.compile(r"^(?:WARNING:|warning:)", re.IGNORECASE)
RE_URL = re.compile(r"^https?://\S+", re.IGNORECASE)

TEMP_SUFFIXES = (".part", ".ytdl", ".temp")
TEMP_FRAGMENT_RE = re.compile(r"\.part-Frag\d+", re.IGNORECASE)
INTERMEDIATE_MEDIA_RE = re.compile(r"\.f\d+\.(?:mp4|webm|m4a|mkv|ts|opus|aac)$", re.IGNORECASE)

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _is_system32_path(path: Path) -> bool:
    """Devuelve True si la ruta apunta a Windows\\System32 o dentro de ella."""
    try:
        resolved = str(path.resolve()).lower()
    except OSError:
        resolved = str(path).lower()
    windir = os.environ.get("WINDIR", r"C:\Windows").rstrip("\\/").lower()
    sys32 = os.path.join(windir, "system32")
    syswow64 = os.path.join(windir, "syswow64")
    return (
        resolved == sys32
        or resolved.startswith(sys32 + os.sep)
        or resolved == syswow64
        or resolved.startswith(syswow64 + os.sep)
    )


def get_downloads_dir() -> Path:
    """Obtiene siempre la carpeta Descargas del usuario, evitando System32."""
    candidates: list[Path] = []
    home = Path.home()
    candidates.append(home / "Downloads")
    expanded = os.path.expandvars(r"%USERPROFILE%\Downloads")
    if expanded and "%USERPROFILE%" not in expanded:
        candidates.append(Path(expanded))

    for candidate in candidates:
        if not _is_system32_path(candidate):
            candidate.mkdir(parents=True, exist_ok=True)
            return candidate.resolve()

    raise RuntimeError("No se pudo determinar una carpeta Descargas segura para el usuario.")


def get_safe_cwd() -> Path:
    """Devuelve un directorio de trabajo seguro (nunca System32)."""
    if not _is_system32_path(APP_DIR) and APP_DIR.is_dir():
        return APP_DIR
    return get_downloads_dir()


def _winget_search_dirs() -> list[Path]:
    """Rutas típicas donde winget / scoop / choco instalan yt-dlp y ffmpeg."""
    dirs: list[Path] = []
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        winget_root = Path(local_app_data) / "Microsoft" / "WinGet"
        dirs.append(winget_root / "Links")
        packages_dir = winget_root / "Packages"
        if packages_dir.is_dir():
            for pkg in packages_dir.iterdir():
                name = pkg.name.lower()
                if "yt-dlp" in name or "ffmpeg" in name:
                    dirs.append(pkg)
                    # Buscar subcarpetas bin (p.ej. Gyan.FFmpeg / yt-dlp.FFmpeg)
                    try:
                        for sub in pkg.iterdir():
                            if sub.is_dir():
                                dirs.append(sub)
                                bin_sub = sub / "bin"
                                if bin_sub.is_dir():
                                    dirs.append(bin_sub)
                    except OSError:
                        pass

    user_profile = os.environ.get("USERPROFILE")
    if user_profile:
        dirs.append(Path(user_profile) / "scoop" / "shims")

    dirs.extend([
        Path(r"C:\ffmpeg\bin"),
        Path(r"C:\ProgramData\chocolatey\bin"),
    ])
    return dirs


def find_executable(name: str) -> str | None:
    """Busca primero en <carpeta_app>\\bin y luego en PATH / rutas típicas de winget."""
    exe_name = name if name.lower().endswith(".exe") else f"{name}.exe"

    # Prioridad 1: binarios portables junto al ejecutable / script
    local_candidate = LOCAL_BIN_DIR / exe_name
    if local_candidate.is_file():
        return str(local_candidate.resolve())

    # Prioridad 2: PATH del sistema
    found = shutil.which(name) or shutil.which(exe_name)
    if found:
        return found

    # Prioridad 3: rutas típicas de winget / scoop / choco
    for directory in _winget_search_dirs():
        candidate = directory / exe_name
        if candidate.is_file():
            return str(candidate.resolve())
    return None


def probe_version(executable: str, args: list[str]) -> str | None:
    """Obtiene la primera línea de versión de un ejecutable."""
    try:
        proc = subprocess.run(
            [executable, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            cwd=str(get_safe_cwd()),
            creationflags=CREATE_NO_WINDOW,
        )
        output = (proc.stdout or proc.stderr or "").strip()
        if not output:
            return None
        return output.splitlines()[0].strip()
    except (OSError, subprocess.SubprocessError):
        return None


@dataclass
class ToolStatus:
    yt_dlp_path: str | None = None
    yt_dlp_version: str | None = None
    ffmpeg_path: str | None = None
    ffmpeg_version: str | None = None


def check_dependencies() -> ToolStatus:
    """Comprueba la disponibilidad de yt-dlp y ffmpeg (priorizando bin\\ local)."""
    status = ToolStatus()
    status.yt_dlp_path = find_executable("yt-dlp")
    if status.yt_dlp_path:
        status.yt_dlp_version = probe_version(status.yt_dlp_path, ["--version"])

    status.ffmpeg_path = find_executable("ffmpeg")
    if status.ffmpeg_path:
        raw = probe_version(status.ffmpeg_path, ["-version"])
        if raw:
            m = re.search(r"ffmpeg version\s+(\S+)", raw, re.IGNORECASE)
            status.ffmpeg_version = m.group(1) if m else raw[:40]
    return status


def parse_urls(raw_text: str) -> list[str]:
    """Extrae URLs válidas sin duplicados manteniendo el orden."""
    seen: set[str] = set()
    urls: list[str] = []
    for line in raw_text.splitlines():
        for token in line.strip().split():
            cleaned = token.strip()
            if RE_URL.match(cleaned) and cleaned not in seen:
                seen.add(cleaned)
                urls.append(cleaned)
    return urls


def is_temp_file(path: Path) -> bool:
    """Determina si un archivo parece temporal o fragmento residual de yt-dlp."""
    name_lower = path.name.lower()
    if any(name_lower.endswith(suf) for suf in TEMP_SUFFIXES):
        return True
    if TEMP_FRAGMENT_RE.search(path.name):
        return True
    return False


def snapshot_temp_files(folder: Path) -> set[Path]:
    """Registra los temporales ya existentes antes de iniciar una descarga."""
    existing: set[Path] = set()
    try:
        for entry in folder.iterdir():
            if entry.is_file() and (is_temp_file(entry) or INTERMEDIATE_MEDIA_RE.search(entry.name)):
                existing.add(entry.resolve())
    except OSError:
        pass
    return existing


def cleanup_new_temp_files(folder: Path, pre_existing: set[Path], remove_intermediates: bool = False) -> list[str]:
    """Elimina archivos temporales nuevos creados durante la sesión actual."""
    removed: list[str] = []
    try:
        for entry in folder.iterdir():
            if not entry.is_file():
                continue
            resolved = entry.resolve()
            if resolved in pre_existing:
                continue
            should_remove = is_temp_file(entry) or (
                remove_intermediates and bool(INTERMEDIATE_MEDIA_RE.search(entry.name))
            )
            if should_remove:
                try:
                    entry.unlink()
                    removed.append(entry.name)
                except OSError:
                    pass
    except OSError:
        pass
    return removed


def terminate_process_tree(proc: subprocess.Popen[str]) -> None:
    """Termina de forma segura el proceso yt-dlp y sus hijos (p.ej. ffmpeg)."""
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True,
                timeout=10,
                creationflags=CREATE_NO_WINDOW,
                cwd=str(get_safe_cwd()),
            )
            return
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        proc.terminate()
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
    except OSError:
        pass


def enable_dpi_awareness() -> None:
    """Mejora la nitidez en pantallas HiDPI de Windows 11."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


def build_ytdlp_command(
    yt_dlp_path: str,
    ffmpeg_path: str | None,
    downloads_dir: Path,
    urls: list[str],
    mode: str,
    max_height: int | None,
    download_playlist: bool,
    allow_single_stream_fallback: bool = False,
) -> list[str]:
    """Construye la línea de comandos exacta para yt-dlp."""
    cmd: list[str] = [
        yt_dlp_path,
        "--newline",
        "--progress",
        "--no-color",
        "--encoding",
        "utf-8",
        "-P",
        str(downloads_dir),
        "-o",
        "%(title)s [%(id)s].%(ext)s",
    ]

    if ffmpeg_path:
        cmd.extend(["--ffmpeg-location", str(Path(ffmpeg_path).parent)])

    # Siempre pasar --no-playlist cuando el checkbox está desmarcado
    if download_playlist:
        cmd.append("--yes-playlist")
    else:
        cmd.append("--no-playlist")

    if mode == "audio":
        cmd.extend([
            "-f",
            "bestaudio/best",
            "-x",
            "--audio-format",
            "mp3",
            "--audio-quality",
            "0",
        ])
    else:
        if allow_single_stream_fallback and not ffmpeg_path:
            fmt = f"best[ext=mp4][height<={max_height}]/best[height<={max_height}]/best" if max_height else "best[ext=mp4]/best"
        elif max_height:
            fmt = f"bestvideo[height<={max_height}]+bestaudio/best[height<={max_height}]/best"
        else:
            fmt = "bestvideo+bestaudio/best"
        cmd.extend([
            "-f",
            fmt,
            "--merge-output-format",
            "mp4",
        ])

    cmd.extend(urls)
    return cmd


class YtDlpGuiApp:
    # Paleta moderna clara estilo Windows 11
    BG = "#F4F6F9"
    CARD = "#FFFFFF"
    BORDER = "#DCE1E8"
    TEXT = "#1B2430"
    MUTED = "#5C6675"
    ACCENT = "#0067C0"
    ACCENT_HOVER = "#005A9E"
    DANGER = "#C42B1C"
    SUCCESS = "#107C10"
    WARN = "#9D5D00"
    CONSOLE_BG = "#14181F"
    CONSOLE_FG = "#DCE3EC"

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("920x740")
        self.root.minsize(780, 620)
        self.root.configure(bg=self.BG)

        self.downloads_dir = get_downloads_dir()
        self.tool_status = ToolStatus()
        self.ui_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.current_proc: subprocess.Popen[str] | None = None
        self.proc_lock = threading.Lock()
        self.cancel_event = threading.Event()
        self.worker_thread: threading.Thread | None = None
        self.active_task: str | None = None  # "download" | "update" | None

        # Variables Tkinter
        self.mode_var = tk.StringVar(value="video")
        self.resolution_var = tk.StringVar(value="1080p (Full HD)")
        self.playlist_var = tk.BooleanVar(value=False)

        self.ytdlp_badge_var = tk.StringVar(value="yt-dlp: comprobando…")
        self.ffmpeg_badge_var = tk.StringVar(value="ffmpeg: comprobando…")
        self.status_var = tk.StringVar(value="Listo para descargar.")
        self.pct_var = tk.StringVar(value="0.0%")
        self.speed_var = tk.StringVar(value="—")
        self.eta_var = tk.StringVar(value="—")
        self.phase_var = tk.StringVar(value="En espera")

        self._configure_styles()
        self._build_ui()
        self._on_mode_change()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # Arrancar loop de eventos desde hilos y verificación inicial
        self.root.after(80, self._process_queue)
        self._run_dependency_check(log_result=True)

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        base_font = ("Segoe UI", 10)
        style.configure(".", font=base_font, background=self.BG, foreground=self.TEXT)
        style.configure("Card.TFrame", background=self.CARD)
        style.configure("Card.TLabel", background=self.CARD, foreground=self.TEXT)
        style.configure("Muted.TLabel", background=self.CARD, foreground=self.MUTED, font=("Segoe UI", 9))
        style.configure("HeaderTitle.TLabel", background=self.BG, foreground=self.TEXT, font=("Segoe UI", 16, "bold"))
        style.configure("HeaderSub.TLabel", background=self.BG, foreground=self.MUTED, font=("Segoe UI", 9))
        style.configure("Section.TLabel", background=self.CARD, foreground=self.TEXT, font=("Segoe UI", 10, "bold"))
        style.configure("MetricLabel.TLabel", background=self.CARD, foreground=self.MUTED, font=("Segoe UI", 8))
        style.configure("MetricValue.TLabel", background=self.CARD, foreground=self.TEXT, font=("Segoe UI", 10, "bold"))

        style.configure("Card.TRadiobutton", background=self.CARD, foreground=self.TEXT, font=("Segoe UI", 10))
        style.map("Card.TRadiobutton", background=[("active", self.CARD)])
        style.configure("Card.TCheckbutton", background=self.CARD, foreground=self.TEXT, font=("Segoe UI", 10))
        style.map("Card.TCheckbutton", background=[("active", self.CARD)])

        style.configure(
            "Primary.TButton",
            background=self.ACCENT,
            foreground="#FFFFFF",
            borderwidth=0,
            padding=(16, 8),
            font=("Segoe UI", 10, "bold"),
        )
        style.map(
            "Primary.TButton",
            background=[("disabled", "#9DB8D3"), ("active", self.ACCENT_HOVER)],
            foreground=[("disabled", "#F2F5F8")],
        )

        style.configure(
            "Danger.TButton",
            background="#FFFFFF",
            foreground=self.DANGER,
            borderwidth=1,
            bordercolor="#E6B8B3",
            padding=(14, 8),
            font=("Segoe UI", 10, "bold"),
        )
        style.map(
            "Danger.TButton",
            background=[("disabled", "#F5F6F8"), ("active", "#FDF2F1")],
            foreground=[("disabled", "#A8B0BA")],
        )

        style.configure(
            "Secondary.TButton",
            background="#FFFFFF",
            foreground=self.TEXT,
            borderwidth=1,
            bordercolor=self.BORDER,
            padding=(12, 8),
            font=("Segoe UI", 9),
        )
        style.map(
            "Secondary.TButton",
            background=[("disabled", "#F5F6F8"), ("active", "#EDF1F5")],
            foreground=[("disabled", "#A8B0BA")],
        )

        style.configure(
            "Accent.Horizontal.TProgressbar",
            troughcolor="#E5E9F0",
            background=self.ACCENT,
            bordercolor="#E5E9F0",
            lightcolor=self.ACCENT,
            darkcolor=self.ACCENT,
            thickness=14,
        )

    def _make_card(self, parent: tk.Widget, padx: int = 16, pady: int = 12) -> tk.Frame:
        outer = tk.Frame(parent, bg=self.CARD, highlightbackground=self.BORDER, highlightthickness=1)
        inner = tk.Frame(outer, bg=self.CARD)
        inner.pack(fill="both", expand=True, padx=padx, pady=pady)
        outer._inner = inner  # type: ignore[attr-defined]
        return outer

    def _build_ui(self) -> None:
        container = tk.Frame(self.root, bg=self.BG)
        container.pack(fill="both", expand=True, padx=18, pady=14)

        # Cabecera + estado de dependencias
        header = tk.Frame(container, bg=self.BG)
        header.pack(fill="x", pady=(0, 10))

        title_col = tk.Frame(header, bg=self.BG)
        title_col.pack(side="left", fill="x", expand=True)
        ttk.Label(title_col, text="Descargador yt-dlp", style="HeaderTitle.TLabel").pack(anchor="w")
        ttk.Label(
            title_col,
            text=f"Destino fijo: {self.downloads_dir}",
            style="HeaderSub.TLabel",
        ).pack(anchor="w", pady=(2, 0))

        badges_col = tk.Frame(header, bg=self.BG)
        badges_col.pack(side="right", anchor="n")

        self.ytdlp_badge = tk.Label(
            badges_col,
            textvariable=self.ytdlp_badge_var,
            bg="#E9EEF5",
            fg=self.TEXT,
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=4,
        )
        self.ytdlp_badge.pack(side="left", padx=(0, 6))

        self.ffmpeg_badge = tk.Label(
            badges_col,
            textvariable=self.ffmpeg_badge_var,
            bg="#E9EEF5",
            fg=self.TEXT,
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=4,
        )
        self.ffmpeg_badge.pack(side="left")

        # Tarjeta 1: URLs
        url_card = self._make_card(container)
        url_card.pack(fill="x", pady=(0, 10))
        url_inner: tk.Frame = url_card._inner  # type: ignore[attr-defined]

        url_head = tk.Frame(url_inner, bg=self.CARD)
        url_head.pack(fill="x", pady=(0, 6))
        ttk.Label(url_head, text="URLs de YouTube (una por línea)", style="Section.TLabel").pack(side="left")
        ttk.Button(url_head, text="Limpiar URLs", style="Secondary.TButton", command=self._clear_urls).pack(side="right")

        url_box_frame = tk.Frame(url_inner, bg=self.CARD, highlightbackground=self.BORDER, highlightthickness=1)
        url_box_frame.pack(fill="x")
        self.url_text = tk.Text(
            url_box_frame,
            height=4,
            font=("Segoe UI", 10),
            relief="flat",
            bg="#FAFBFC",
            fg=self.TEXT,
            insertbackground=self.TEXT,
            padx=8,
            pady=6,
            wrap="none",
        )
        url_scroll = ttk.Scrollbar(url_box_frame, orient="vertical", command=self.url_text.yview)
        self.url_text.configure(yscrollcommand=url_scroll.set)
        self.url_text.pack(side="left", fill="x", expand=True)
        url_scroll.pack(side="right", fill="y")

        # Tarjeta 2: Opciones + acciones
        opts_card = self._make_card(container)
        opts_card.pack(fill="x", pady=(0, 10))
        opts_inner: tk.Frame = opts_card._inner  # type: ignore[attr-defined]

        opts_row = tk.Frame(opts_inner, bg=self.CARD)
        opts_row.pack(fill="x")

        # Modo
        mode_col = tk.Frame(opts_row, bg=self.CARD)
        mode_col.pack(side="left", padx=(0, 26))
        ttk.Label(mode_col, text="Modo de descarga", style="Section.TLabel").pack(anchor="w", pady=(0, 4))
        radios = tk.Frame(mode_col, bg=self.CARD)
        radios.pack(anchor="w")
        ttk.Radiobutton(
            radios, text="Video (MP4)", value="video", variable=self.mode_var, style="Card.TRadiobutton", command=self._on_mode_change
        ).pack(side="left", padx=(0, 14))
        ttk.Radiobutton(
            radios, text="Audio (MP3)", value="audio", variable=self.mode_var, style="Card.TRadiobutton", command=self._on_mode_change
        ).pack(side="left")

        # Resolución
        res_col = tk.Frame(opts_row, bg=self.CARD)
        res_col.pack(side="left", padx=(0, 26))
        ttk.Label(res_col, text="Límite de resolución", style="Section.TLabel").pack(anchor="w", pady=(0, 4))
        self.res_combo = ttk.Combobox(
            res_col,
            textvariable=self.resolution_var,
            values=[label for label, _ in RESOLUTIONS],
            state="readonly",
            width=18,
        )
        self.res_combo.pack(anchor="w")

        # Playlist
        pl_col = tk.Frame(opts_row, bg=self.CARD)
        pl_col.pack(side="left", fill="x", expand=True)
        ttk.Label(pl_col, text="Listas de reproducción", style="Section.TLabel").pack(anchor="w", pady=(0, 4))
        ttk.Checkbutton(
            pl_col,
            text="Descargar playlist completa",
            variable=self.playlist_var,
            style="Card.TCheckbutton",
        ).pack(anchor="w")

        ttk.Separator(opts_inner, orient="horizontal").pack(fill="x", pady=(12, 10))

        # Botones principales
        btn_row = tk.Frame(opts_inner, bg=self.CARD)
        btn_row.pack(fill="x")

        self.start_btn = ttk.Button(btn_row, text="Iniciar descarga", style="Primary.TButton", command=self._start_download)
        self.start_btn.pack(side="left", padx=(0, 8))

        self.cancel_btn = ttk.Button(btn_row, text="Cancelar", style="Danger.TButton", command=self._cancel_current, state="disabled")
        self.cancel_btn.pack(side="left", padx=(0, 8))

        self.open_btn = ttk.Button(btn_row, text="Abrir carpeta Descargas", style="Secondary.TButton", command=self._open_downloads)
        self.open_btn.pack(side="right")

        self.update_btn = ttk.Button(btn_row, text="Actualizar yt-dlp", style="Secondary.TButton", command=self._start_update)
        self.update_btn.pack(side="right", padx=(0, 8))

        # Tarjeta 3: Progreso en vivo
        prog_card = self._make_card(container)
        prog_card.pack(fill="x", pady=(0, 10))
        prog_inner: tk.Frame = prog_card._inner  # type: ignore[attr-defined]

        status_line = tk.Frame(prog_inner, bg=self.CARD)
        status_line.pack(fill="x", pady=(0, 6))
        ttk.Label(status_line, textvariable=self.status_var, style="Section.TLabel").pack(side="left")
        ttk.Label(status_line, textvariable=self.pct_var, style="MetricValue.TLabel").pack(side="right")

        self.progressbar = ttk.Progressbar(
            prog_inner,
            orient="horizontal",
            mode="determinate",
            maximum=100,
            style="Accent.Horizontal.TProgressbar",
        )
        self.progressbar.pack(fill="x", pady=(0, 10))

        metrics = tk.Frame(prog_inner, bg=self.CARD)
        metrics.pack(fill="x")
        for col, (label, var) in enumerate([
            ("FASE", self.phase_var),
            ("VELOCIDAD", self.speed_var),
            ("ETA", self.eta_var),
        ]):
            cell = tk.Frame(metrics, bg=self.CARD)
            cell.pack(side="left", fill="x", expand=True, padx=(0 if col == 0 else 12, 0))
            ttk.Label(cell, text=label, style="MetricLabel.TLabel").pack(anchor="w")
            ttk.Label(cell, textvariable=var, style="MetricValue.TLabel").pack(anchor="w")

        # Tarjeta 4: Consola embebida
        log_card = self._make_card(container, padx=12, pady=10)
        log_card.pack(fill="both", expand=True)
        log_inner: tk.Frame = log_card._inner  # type: ignore[attr-defined]

        log_head = tk.Frame(log_inner, bg=self.CARD)
        log_head.pack(fill="x", pady=(0, 6))
        ttk.Label(log_head, text="Consola de salida", style="Section.TLabel").pack(side="left")
        ttk.Button(log_head, text="Limpiar consola", style="Secondary.TButton", command=self._clear_log).pack(side="right")

        console_frame = tk.Frame(log_inner, bg=self.CONSOLE_BG)
        console_frame.pack(fill="both", expand=True)

        self.log_text = tk.Text(
            console_frame,
            bg=self.CONSOLE_BG,
            fg=self.CONSOLE_FG,
            insertbackground=self.CONSOLE_FG,
            font=("Cascadia Mono", 9),
            relief="flat",
            wrap="word",
            state="disabled",
            padx=8,
            pady=6,
        )
        log_scroll = ttk.Scrollbar(console_frame, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=log_scroll.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        log_scroll.pack(side="right", fill="y")

        # Tags de color para la consola
        self.log_text.tag_configure("info", foreground="#DCE3EC")
        self.log_text.tag_configure("muted", foreground="#8A96A8")
        self.log_text.tag_configure("accent", foreground="#6CB6FF")
        self.log_text.tag_configure("success", foreground="#6FDD8B")
        self.log_text.tag_configure("warning", foreground="#F2CC60")
        self.log_text.tag_configure("error", foreground="#FF7B72")

    # ── Utilidades de UI ─────────────────────────────────────────────────────

    def _on_mode_change(self) -> None:
        if self.mode_var.get() == "audio":
            self.res_combo.configure(state="disabled")
        else:
            self.res_combo.configure(state="readonly")

    def _clear_urls(self) -> None:
        self.url_text.delete("1.0", "end")

    def _clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _append_log(self, message: str, tag: str = "info") -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert("end", message + "\n", tag)
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _set_busy(self, busy: bool, task: str | None = None) -> None:
        self.active_task = task if busy else None
        if busy:
            self.start_btn.configure(state="disabled")
            self.update_btn.configure(state="disabled")
            self.cancel_btn.configure(state="normal")
        else:
            self.start_btn.configure(state="normal")
            self.update_btn.configure(state="normal")
            self.cancel_btn.configure(state="disabled")

    def _set_badge(self, label: tk.Label, var: tk.StringVar, text: str, ok: bool) -> None:
        var.set(text)
        if ok:
            label.configure(bg="#E6F4EA", fg=self.SUCCESS)
        else:
            label.configure(bg="#FCE8E6", fg=self.DANGER)

    def _reset_metrics(self) -> None:
        self.progressbar.configure(mode="determinate")
        self.progressbar["value"] = 0
        self.pct_var.set("0.0%")
        self.speed_var.set("—")
        self.eta_var.set("—")
        self.phase_var.set("En espera")

    def _open_downloads(self) -> None:
        try:
            self.downloads_dir = get_downloads_dir()
            os.startfile(str(self.downloads_dir))  # type: ignore[attr-defined]
        except Exception as exc:
            messagebox.showerror("Error", f"No se pudo abrir la carpeta Descargas:\n{exc}")

    def _selected_max_height(self) -> int | None:
        selected = self.resolution_var.get()
        for label, height in RESOLUTIONS:
            if label == selected:
                return height
        return None

    # ── Verificación de dependencias ─────────────────────────────────────────

    def _run_dependency_check(self, log_result: bool = False) -> None:
        def worker() -> None:
            status = check_dependencies()
            self.ui_queue.put(("deps", (status, log_result)))

        threading.Thread(target=worker, daemon=True).start()

    def _apply_dependency_status(self, status: ToolStatus, log_result: bool) -> None:
        self.tool_status = status

        if status.yt_dlp_path:
            ver = status.yt_dlp_version or "OK"
            self._set_badge(self.ytdlp_badge, self.ytdlp_badge_var, f"yt-dlp: {ver}", True)
            if log_result:
                self._append_log(f"[OK] yt-dlp detectado ({ver}): {status.yt_dlp_path}", "success")
        else:
            self._set_badge(self.ytdlp_badge, self.ytdlp_badge_var, "yt-dlp: No encontrado", False)
            if log_result:
                self._append_log(
                    "[ERROR] yt-dlp no está en bin\\, PATH ni rutas típicas de winget. "
                    "Instálalo con: winget install yt-dlp.yt-dlp",
                    "error",
                )

        if status.ffmpeg_path:
            ver = status.ffmpeg_version or "OK"
            self._set_badge(self.ffmpeg_badge, self.ffmpeg_badge_var, f"ffmpeg: {ver}", True)
            if log_result:
                self._append_log(f"[OK] ffmpeg detectado ({ver}): {status.ffmpeg_path}", "success")
        else:
            self._set_badge(self.ffmpeg_badge, self.ffmpeg_badge_var, "ffmpeg: No encontrado", False)
            if log_result:
                self._append_log(
                    "[AVISO] ffmpeg no encontrado. Sin ffmpeg no se podrán fusionar MP4 en alta calidad ni convertir a MP3. "
                    "Instálalo con: winget install Gyan.FFmpeg",
                    "warning",
                )

        if log_result:
            self._append_log(f"[INFO] Carpeta de salida fija: {self.downloads_dir}", "muted")

    # ── Acciones: Descarga y Actualización ───────────────────────────────────

    def _start_download(self) -> None:
        if self.active_task is not None:
            return

        urls = parse_urls(self.url_text.get("1.0", "end"))
        if not urls:
            messagebox.showwarning("URLs requeridas", "Pega al menos una URL válida de YouTube (http:// o https://).")
            return

        # Re-verificar dependencias justo antes si falta alguna
        if not self.tool_status.yt_dlp_path or not self.tool_status.ffmpeg_path:
            self.tool_status = check_dependencies()
            self._apply_dependency_status(self.tool_status, log_result=False)

        if not self.tool_status.yt_dlp_path:
            messagebox.showerror(
                "Falta yt-dlp",
                "No se encontró yt-dlp en PATH ni en winget.\n\n"
                "Instálalo en PowerShell con:\nwinget install yt-dlp.yt-dlp",
            )
            return

        mode = self.mode_var.get()
        allow_fallback = False

        if not self.tool_status.ffmpeg_path:
            if mode == "audio":
                messagebox.showerror(
                    "Falta ffmpeg",
                    "Para extraer y convertir audio a MP3 se requiere ffmpeg.\n\n"
                    "Instálalo en PowerShell con:\nwinget install Gyan.FFmpeg",
                )
                return
            proceed = messagebox.askyesno(
                "ffmpeg no encontrado",
                "No se encontró ffmpeg, por lo que no se podrá realizar la fusión MP4 "
                "de video y audio de alta resolución (1080p/4K).\n\n"
                "¿Deseas continuar intentando descargar un flujo MP4 único sin fusión?\n"
                "(Recomendado instalar con: winget install Gyan.FFmpeg)",
            )
            if not proceed:
                return
            allow_fallback = True

        self.downloads_dir = get_downloads_dir()
        safe_cwd = get_safe_cwd()
        max_height = self._selected_max_height()
        download_playlist = self.playlist_var.get()

        cmd = build_ytdlp_command(
            yt_dlp_path=self.tool_status.yt_dlp_path,
            ffmpeg_path=self.tool_status.ffmpeg_path,
            downloads_dir=self.downloads_dir,
            urls=urls,
            mode=mode,
            max_height=max_height,
            download_playlist=download_playlist,
            allow_single_stream_fallback=allow_fallback,
        )

        self.cancel_event.clear()
        self._reset_metrics()
        self._set_busy(True, task="download")
        self.status_var.set(f"Iniciando descarga de {len(urls)} URL(s)…")
        self.phase_var.set("Preparando")

        self._append_log("─" * 70, "muted")
        self._append_log(f"Iniciando tarea ({mode.upper()}) · {len(urls)} URL(s) · cwd={safe_cwd}", "accent")
        self._append_log(f"> {' '.join(cmd)}", "muted")

        pre_existing_temps = snapshot_temp_files(self.downloads_dir)

        self.worker_thread = threading.Thread(
            target=self._run_download_worker,
            args=(cmd, safe_cwd, self.downloads_dir, pre_existing_temps),
            daemon=True,
        )
        self.worker_thread.start()

    def _run_download_worker(
        self,
        cmd: list[str],
        cwd: Path,
        downloads_dir: Path,
        pre_existing_temps: set[Path],
    ) -> None:
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"

        return_code = -1
        had_error_line = False
        cancelled = False

        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                cwd=str(cwd),
                env=env,
                creationflags=CREATE_NO_WINDOW,
            )
            with self.proc_lock:
                self.current_proc = proc

            assert proc.stdout is not None
            for raw_line in proc.stdout:
                line = raw_line.rstrip("\r\n")
                if not line:
                    continue
                if RE_ERROR.match(line):
                    had_error_line = True
                self.ui_queue.put(("download_line", line))

            return_code = proc.wait()
            cancelled = self.cancel_event.is_set()
        except Exception as exc:
            self.ui_queue.put(("log", (f"[ERROR] No se pudo ejecutar yt-dlp: {exc}", "error")))
        finally:
            with self.proc_lock:
                self.current_proc = None

        # Limpiar archivos temporales residuales creados por esta ejecución
        remove_interm = cancelled or return_code != 0
        removed = cleanup_new_temp_files(downloads_dir, pre_existing_temps, remove_intermediates=remove_interm)
        if removed:
            self.ui_queue.put(("log", (f"[Limpieza] Temporales eliminados: {', '.join(removed)}", "muted")))

        self.ui_queue.put(("download_done", (return_code, cancelled, had_error_line)))

    def _start_update(self) -> None:
        if self.active_task is not None:
            return

        if not self.tool_status.yt_dlp_path:
            self.tool_status = check_dependencies()
            self._apply_dependency_status(self.tool_status, log_result=False)

        if not self.tool_status.yt_dlp_path:
            messagebox.showerror(
                "Falta yt-dlp",
                "No se encontró yt-dlp para actualizar.\n\n"
                "Instálalo en PowerShell con:\nwinget install yt-dlp.yt-dlp",
            )
            return

        self.cancel_event.clear()
        self._reset_metrics()
        self.progressbar.configure(mode="indeterminate")
        self.progressbar.start(12)
        self._set_busy(True, task="update")
        self.status_var.set("Actualizando yt-dlp…")
        self.phase_var.set("Actualización")

        cmd = [self.tool_status.yt_dlp_path, "-U"]
        safe_cwd = get_safe_cwd()
        self._append_log("─" * 70, "muted")
        self._append_log(f"> {' '.join(cmd)}", "accent")

        self.worker_thread = threading.Thread(
            target=self._run_update_worker,
            args=(cmd, safe_cwd),
            daemon=True,
        )
        self.worker_thread.start()

    def _run_update_worker(self, cmd: list[str], cwd: Path) -> None:
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"

        lines: list[str] = []
        return_code = -1
        cancelled = False

        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                cwd=str(cwd),
                env=env,
                creationflags=CREATE_NO_WINDOW,
            )
            with self.proc_lock:
                self.current_proc = proc

            assert proc.stdout is not None
            for raw_line in proc.stdout:
                line = raw_line.rstrip("\r\n")
                if line:
                    lines.append(line)
                    tag = "error" if RE_ERROR.match(line) else "warning" if RE_WARNING.match(line) else "info"
                    self.ui_queue.put(("log", (line, tag)))

            return_code = proc.wait()
            cancelled = self.cancel_event.is_set()
        except Exception as exc:
            self.ui_queue.put(("log", (f"[ERROR] Falló yt-dlp -U: {exc}", "error")))
            lines.append(str(exc))
        finally:
            with self.proc_lock:
                self.current_proc = None

        self.ui_queue.put(("update_done", (return_code, cancelled, "\n".join(lines).strip())))

    def _cancel_current(self) -> None:
        if self.active_task is None:
            return
        self.cancel_event.set()
        self.status_var.set("Cancelando proceso…")
        self.phase_var.set("Cancelando")
        self._append_log("[INFO] Cancelación solicitada por el usuario…", "warning")
        with self.proc_lock:
            proc = self.current_proc
        if proc is not None:
            threading.Thread(target=terminate_process_tree, args=(proc,), daemon=True).start()

    # ── Procesamiento de eventos de hilos ────────────────────────────────────

    def _handle_download_line(self, line: str) -> None:
        pl_match = RE_PLAYLIST_ITEM.search(line)
        if pl_match:
            idx, total = pl_match.group("idx"), pl_match.group("total")
            self.phase_var.set(f"Playlist {idx}/{total}")
            self.status_var.set(f"Descargando elemento {idx} de {total}…")
            self._append_log(line, "accent")
            return

        prog_match = RE_PROGRESS.search(line)
        if prog_match:
            try:
                pct = float(prog_match.group("pct"))
            except ValueError:
                pct = 0.0
            pct_clamped = max(0.0, min(100.0, pct))
            self.progressbar.configure(mode="determinate")
            self.progressbar["value"] = pct_clamped
            self.pct_var.set(f"{pct_clamped:.1f}%")

            speed = prog_match.group("speed") or "—"
            eta = prog_match.group("eta") or "—"
            self.speed_var.set(speed)
            self.eta_var.set(eta)
            if not self.phase_var.get().startswith("Playlist"):
                self.phase_var.set("Descargando")
            self.status_var.set(f"Descargando… {pct_clamped:.1f}% ({speed}, ETA {eta})")
            self._append_log(line, "muted")
            return

        if RE_MERGER.match(line):
            self.phase_var.set("Fusionando [Merger]")
            self.status_var.set("Fusionando video y audio con ffmpeg…")
            self.speed_var.set("—")
            self.eta_var.set("—")
            self._append_log(line, "accent")
            return

        if RE_EXTRACT_AUDIO.match(line):
            self.phase_var.set("Extrayendo MP3")
            self.status_var.set("Convirtiendo audio a MP3 con ffmpeg…")
            self.speed_var.set("—")
            self.eta_var.set("—")
            self._append_log(line, "accent")
            return

        if RE_FFMPEG.match(line):
            self.phase_var.set("Procesando ffmpeg")
            self.status_var.set("Procesando archivo multimedia…")
            self._append_log(line, "accent")
            return

        if RE_ALREADY_DOWNLOADED.search(line):
            self.progressbar["value"] = 100
            self.pct_var.set("100.0%")
            self._append_log(line, "success")
            return

        if RE_ERROR.match(line):
            self._append_log(line, "error")
            return

        if RE_WARNING.match(line):
            self._append_log(line, "warning")
            return

        if RE_DEST.match(line):
            self._append_log(line, "info")
            return

        self._append_log(line, "info")

    def _process_queue(self) -> None:
        try:
            while True:
                event, payload = self.ui_queue.get_nowait()

                if event == "deps":
                    status, log_result = payload  # type: ignore[misc]
                    self._apply_dependency_status(status, log_result)

                elif event == "log":
                    msg, tag = payload  # type: ignore[misc]
                    self._append_log(str(msg), str(tag))

                elif event == "download_line":
                    self._handle_download_line(str(payload))

                elif event == "download_done":
                    rc, cancelled, had_error = payload  # type: ignore[misc]
                    self._set_busy(False)
                    self.speed_var.set("—")
                    self.eta_var.set("—")

                    if cancelled:
                        self.phase_var.set("Cancelado")
                        self.status_var.set("Descarga cancelada por el usuario.")
                        self._append_log("[CANCELADO] La descarga fue detenida.", "warning")
                    elif rc == 0 and not had_error:
                        self.progressbar["value"] = 100
                        self.pct_var.set("100.0%")
                        self.phase_var.set("Completado")
                        self.status_var.set("Descarga completada en Descargas.")
                        self._append_log("[OK] Descarga finalizada correctamente.", "success")
                    else:
                        self.phase_var.set("Error")
                        self.status_var.set(f"Finalizó con errores (código {rc}).")
                        self._append_log(f"[ERROR] yt-dlp terminó con código {rc}.", "error")
                        messagebox.showerror(
                            "Error en la descarga",
                            f"La descarga finalizó con errores (código {rc}).\n"
                            "Revisa los detalles en la consola embebida.",
                        )

                elif event == "update_done":
                    rc, cancelled, output = payload  # type: ignore[misc]
                    self.progressbar.stop()
                    self.progressbar.configure(mode="determinate")
                    self.progressbar["value"] = 100 if rc == 0 and not cancelled else 0
                    self._set_busy(False)

                    if cancelled:
                        self.phase_var.set("Cancelado")
                        self.status_var.set("Actualización cancelada.")
                    elif rc == 0:
                        self.phase_var.set("Actualizado")
                        self.status_var.set("Actualización de yt-dlp finalizada.")
                        summary = output if output else "yt-dlp se ejecutó correctamente."
                        messagebox.showinfo("Actualización de yt-dlp", summary)
                        self._run_dependency_check(log_result=False)
                    else:
                        self.phase_var.set("Error")
                        self.status_var.set(f"Error al actualizar yt-dlp (código {rc}).")
                        detail = output if output else f"Código de salida: {rc}"
                        messagebox.showwarning(
                            "Actualización de yt-dlp",
                            f"No se pudo completar la actualización automática:\n\n{detail}\n\n"
                            "Si lo instalaste con winget, puedes probar:\nwinget upgrade yt-dlp.yt-dlp",
                        )
        except queue.Empty:
            pass
        finally:
            self.root.after(80, self._process_queue)

    def _on_close(self) -> None:
        if self.active_task is not None:
            confirm = messagebox.askyesno(
                "Proceso en curso",
                "Hay una tarea de yt-dlp ejecutándose. ¿Deseas cancelarla y cerrar la aplicación?",
            )
            if not confirm:
                return
            self.cancel_event.set()
            with self.proc_lock:
                proc = self.current_proc
            if proc is not None:
                terminate_process_tree(proc)
        self.root.destroy()


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == "--self-test":
        import json

        status = check_dependencies()
        report = {
            "frozen": bool(getattr(sys, "frozen", False)),
            "app_dir": str(APP_DIR),
            "local_bin_dir": str(LOCAL_BIN_DIR),
            "downloads_dir": str(get_downloads_dir()),
            "yt_dlp_path": status.yt_dlp_path,
            "yt_dlp_version": status.yt_dlp_version,
            "ffmpeg_path": status.ffmpeg_path,
            "ffmpeg_version": status.ffmpeg_version,
        }
        Path(sys.argv[2]).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        return

    enable_dpi_awareness()
    root = tk.Tk()
    YtDlpGuiApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
