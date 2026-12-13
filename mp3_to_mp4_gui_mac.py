#!/usr/bin/env python3

import errno
import math
import os
import queue
import shutil
import subprocess
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


IMAGE_TYPES = [
    ("Images", ("*.png", "*.jpg", "*.jpeg", "*.webp", "*.heic", "*.bmp", "*.tif", "*.tiff", "*.gif")),
    ("All files", "*"),
]


def run_media_tool(command: list[str]) -> str:
    result = subprocess.run(command, capture_output=True, text=True, errors="replace")
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"Conversion tool exited with code {result.returncode}.")
    return result.stdout.strip()


def save_video(temporary: Path, destination: Path):
    try:
        os.link(temporary, destination)
    except OSError as error:
        if error.errno not in {errno.ENOTSUP, errno.EOPNOTSUPP, errno.EPERM, errno.ENOSYS}:
            raise
        # Filesystems such as exFAT need an exclusive reservation before the rename.
        with destination.open("xb"):
            pass
        try:
            temporary.replace(destination)
        except OSError:
            destination.unlink(missing_ok=True)
            raise


def convert_track(ffmpeg: str, ffprobe: str, audio: Path, image: Path | None) -> Path:
    ffmpeg_command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin"]
    background = "color=c=black:s=1920x1080:r=2:d=0.5"
    if image is not None:
        background += (
            "[black];[1:v:0]trim=end_frame=1,setpts=PTS-STARTPTS,"
            "scale=1920:1080:force_original_aspect_ratio=decrease:force_divisible_by=2,"
            "format=rgba[image];[black][image]overlay=(W-w)/2:(H-h)/2"
        )

    with tempfile.TemporaryDirectory(prefix=".mp3-to-mp4-", dir=audio.parent) as directory:
        encoded_audio = Path(directory) / "audio.m4a"
        temporary = Path(directory) / "video.mp4"
        run_media_tool(ffmpeg_command + [
            "-i", str(audio), "-map", "0:a:0", "-c:a", "aac", "-b:a", "192k", str(encoded_audio),
        ])
        duration_text = run_media_tool([
            ffprobe, "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=duration",
            "-of", "csv=p=0", str(encoded_audio),
        ])
        try:
            frames = math.ceil(float(duration_text) * 2)
        except (ValueError, OverflowError):
            frames = 0
        if frames <= 0:
            raise RuntimeError("The MP3 has no playable audio.")

        # Composite once and emit enough frames to cover the full audio, including short clips.
        video = (
            background + ",setsar=1,format=yuv420p,loop=-1:1:0,"
            f"settb=1/2,setpts=N,trim=end_frame={frames}[video]"
        )
        inputs = ["-i", str(encoded_audio)]
        if image is not None:
            inputs += ["-i", str(image)]
        run_media_tool(ffmpeg_command + inputs + [
            "-filter_complex", video, "-map", "[video]", "-map", "0:a:0",
            "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage",
            "-r", "2", "-g", "20", "-c:a", "copy", "-movflags", "+faststart", str(temporary),
        ])

        destination = audio.with_suffix(".mp4")
        number = 2
        while True:
            try:
                save_video(temporary, destination)
                return destination
            except FileExistsError:
                destination = audio.with_name(f"{audio.stem} ({number}).mp4")
                number += 1


class Converter:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.folder: Path | None = None
        self.tracks: dict[str, tuple[Path, Path | None]] = {}
        self.events = queue.Queue()
        self.busy = False
        self.completed = 0
        self.failures: list[str] = []

        root.title("MP3 to MP4 Converter")
        root.geometry("820x460")
        root.minsize(640, 320)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)

        content = ttk.Frame(root, padding=16)
        content.grid(sticky="nsew")
        content.columnconfigure(0, weight=1)
        content.rowconfigure(1, weight=1)

        folder_bar = ttk.Frame(content)
        folder_bar.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        self.folder_button = ttk.Button(folder_bar, text="Choose Folder…", command=self.choose_folder)
        self.folder_button.pack(side="left", padx=(0, 10))
        self.folder_label = ttk.Label(folder_bar, text="No folder selected")
        self.folder_label.pack(side="left", fill="x", expand=True)

        table = ttk.Frame(content)
        table.grid(row=1, column=0, sticky="nsew")
        table.columnconfigure(0, weight=1)
        table.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(table, columns=("audio", "background", "output"), show="headings")
        self.tree.heading("audio", text="MP3 File")
        self.tree.heading("background", text="Background")
        self.tree.heading("output", text="Output")
        self.tree.column("audio", width=335, minwidth=180)
        self.tree.column("background", width=170, minwidth=90)
        self.tree.column("output", width=200, minwidth=110)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.bind("<<TreeviewSelect>>", lambda event: self.update_buttons())

        actions = ttk.Frame(content)
        actions.grid(row=2, column=0, sticky="ew", pady=10)
        self.select_button = ttk.Button(actions, text="Select All", command=self.select_all)
        self.select_button.pack(side="left", padx=(0, 6))
        self.image_button = ttk.Button(actions, text="Choose Image…", command=self.choose_image)
        self.image_button.pack(side="left", padx=(0, 6))
        self.black_button = ttk.Button(actions, text="Use Black", command=lambda: self.set_image(None))
        self.black_button.pack(side="left")
        self.convert_button = ttk.Button(actions, text="Convert Selected", command=self.start_conversion)
        self.convert_button.pack(side="right")

        self.status = tk.StringVar(value="Choose a folder containing MP3 files.")
        ttk.Label(content, textvariable=self.status).grid(row=3, column=0, sticky="w")
        self.update_buttons()

    def update_buttons(self):
        selected = self.tree.selection()
        self.folder_button.configure(state="disabled" if self.busy else "normal")
        self.select_button.configure(state="normal" if self.tracks and not self.busy else "disabled")
        for button in (self.image_button, self.black_button, self.convert_button):
            button.configure(state="normal" if selected and not self.busy else "disabled")

    def choose_folder(self):
        folder = filedialog.askdirectory(parent=self.root, initialdir=self.folder or Path.home())
        if not folder:
            return

        path = Path(folder)
        try:
            tracks = sorted(
                (file for file in path.iterdir() if file.suffix.lower() == ".mp3" and file.is_file()),
                key=lambda file: file.name.casefold(),
            )
        except OSError as error:
            messagebox.showerror("Could not read folder", str(error), parent=self.root)
            return

        if path != self.folder:
            self.tracks.clear()
        backgrounds = {audio: image for audio, image in self.tracks.values()}
        self.folder = path
        self.folder_label.configure(text=str(path))
        self.tree.delete(*self.tree.get_children())
        self.tracks.clear()
        for audio in tracks:
            image = backgrounds.get(audio)
            row = self.tree.insert("", "end", values=(audio.name, image.name if image else "Black", ""))
            self.tracks[row] = (audio, image)
        self.status.set(
            "Select tracks to assign images or convert. MP4s save in this folder."
            if tracks else "No MP3 files found in this folder."
        )
        self.update_buttons()

    def select_all(self):
        self.tree.selection_set(*self.tracks)

    def choose_image(self):
        file = filedialog.askopenfilename(
            parent=self.root, title="Choose a background image", initialdir=self.folder, filetypes=IMAGE_TYPES,
        )
        if file:
            self.set_image(Path(file))

    def set_image(self, image: Path | None):
        for row in self.tree.selection():
            audio, _ = self.tracks[row]
            self.tracks[row] = (audio, image)
            self.tree.set(row, "background", image.name if image else "Black")

    def start_conversion(self):
        ffmpeg = shutil.which("ffmpeg")
        ffprobe = shutil.which("ffprobe")
        if not ffmpeg or not ffprobe:
            messagebox.showerror("FFmpeg is required", "Install it with brew install ffmpeg.", parent=self.root)
            return

        selected = set(self.tree.selection())
        jobs = [(row, audio, image) for row, (audio, image) in self.tracks.items() if row in selected]
        self.busy = True
        self.completed = 0
        self.failures.clear()
        for row, _, _ in jobs:
            self.tree.set(row, "output", "Waiting")
        self.update_buttons()
        threading.Thread(target=self.run_batch, args=(ffmpeg, ffprobe, jobs), daemon=True).start()
        self.root.after(100, self.poll_batch, len(jobs))

    def run_batch(self, ffmpeg, ffprobe, jobs):
        for row, audio, image in jobs:
            self.events.put((row, "Converting…", None))
            try:
                output = convert_track(ffmpeg, ffprobe, audio, image)
            except (OSError, RuntimeError) as error:
                self.events.put((row, "Failed", f"{audio.name}\n{error}"))
            else:
                self.events.put((row, output.name, None))

    def poll_batch(self, total: int):
        while not self.events.empty():
            row, output, error = self.events.get_nowait()
            self.tree.set(row, "output", output)
            if output == "Converting…":
                self.status.set(f"Converting {self.completed + 1} of {total}…")
                continue
            self.completed += 1
            if error:
                self.failures.append(error)

        if self.completed < total:
            self.root.after(100, self.poll_batch, total)
            return

        self.busy = False
        failed = len(self.failures)
        summary = f"Created {total - failed} of {total} MP4 files."
        self.status.set(summary)
        self.update_buttons()
        if failed:
            errors = "\n\n".join(self.failures[:3])
            if failed > 3:
                errors += f"\n\n{failed - 3} more files failed."
            messagebox.showerror("Conversion errors", f"{summary}\n\n{errors}", parent=self.root)

    def close(self):
        if self.busy:
            messagebox.showinfo("Conversion in progress", "The window can close once conversion finishes.", parent=self.root)
        else:
            self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    Converter(window)
    window.mainloop()
