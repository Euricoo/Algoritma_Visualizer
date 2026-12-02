import atexit
import io
import math
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import tkinter as tk
import wave
from tkinter import ttk


class Rec:
    def __init__(self, a):
        self.a, self.q = a, []

    def cmp(self, i, j):
        self.q.append({"type": "compare", "indices": [i, j]})

    def rv(self, *idx):
        self.q.append({"type": "revert", "indices": list(idx)})

    def sw(self, i, j):
        a = self.a
        a[i], a[j] = a[j], a[i]
        self.q.append({"type": "swap", "indices": [i, j], "heights": [a[i], a[j]]})

    def ow(self, i, v):
        self.a[i] = v
        self.q.append({"type": "overwrite", "index": i, "height": v})

    def srt(self, i):
        self.q.append({"type": "sorted", "index": i})


def bubble(a):
    r, n = Rec(a), len(a)
    for i in range(n - 1):
        for j in range(n - i - 1):
            r.cmp(j, j + 1)
            if a[j] > a[j + 1]:
                r.sw(j, j + 1)
            r.rv(j, j + 1)
        r.srt(n - i - 1)
    r.srt(0)
    return r.q


def selection(a):
    r, n = Rec(a), len(a)
    for i in range(n - 1):
        m = i
        for j in range(i + 1, n):
            old = m
            r.cmp(j, old)
            if a[j] < a[old]:
                m = j
            r.rv(j, old)
        if m != i:
            r.sw(i, m)
        r.rv(i, m)
        r.srt(i)
    r.srt(n - 1)
    return r.q


def insertion(a):
    r, n = Rec(a), len(a)
    for i in range(1, n):
        j = i
        while j > 0:
            r.cmp(j - 1, j)
            if a[j - 1] > a[j]:
                r.sw(j - 1, j)
                r.rv(j - 1, j)
                j -= 1
            else:
                r.rv(j - 1, j)
                break
    for k in range(n):
        r.srt(k)
    return r.q


def quick(a):
    r = Rec(a)

    def qs(lo, hi):
        if lo > hi:
            return
        if lo == hi:
            r.srt(lo)
            return
        pivot, i = a[hi], lo
        for j in range(lo, hi):
            r.cmp(j, hi)
            if a[j] < pivot:
                if i != j:
                    r.sw(i, j)
                i += 1
            r.rv(j, hi, i - 1 if i - 1 >= lo else j)
        if i != hi:
            r.sw(i, hi)
        r.rv(i, hi)
        r.srt(i)
        qs(lo, i - 1)
        qs(i + 1, hi)

    qs(0, len(a) - 1)
    return r.q


def merge(a):
    r, n = Rec(a), len(a)

    def ms(lo, hi):
        if lo >= hi:
            return
        mid = (lo + hi) // 2
        ms(lo, mid)
        ms(mid + 1, hi)
        L, R = a[lo:mid + 1], a[mid + 1:hi + 1]
        final = lo == 0 and hi == n - 1
        i = j = 0
        k = lo

        def put(v):
            nonlocal k
            r.ow(k, v)
            if final:
                r.srt(k)
            else:
                r.rv(k)
            k += 1

        while i < len(L) and j < len(R):
            x, y = lo + i, mid + 1 + j
            r.cmp(x, y)
            r.rv(x, y)
            if L[i] <= R[j]:
                put(L[i])
                i += 1
            else:
                put(R[j])
                j += 1
        while i < len(L):
            put(L[i])
            i += 1
        while j < len(R):
            put(R[j])
            j += 1

    ms(0, n - 1)
    return r.q


def bogo(a):
    r, n = Rec(a), len(a)
    for _ in range(100000):
        ok = True
        for i in range(n - 1):
            r.cmp(i, i + 1)
            bad = a[i] > a[i + 1]
            r.rv(i, i + 1)
            if bad:
                ok = False
                break
        if ok:
            break
        for i in range(n - 1, 0, -1):
            j = random.randint(0, i)
            if i != j:
                r.sw(i, j)
                r.rv(i, j)

    for i in range(n - 1):
        for j in range(n - i - 1):
            if a[j] > a[j + 1]:
                r.sw(j, j + 1)
    for k in range(n):
        r.srt(k)
    return r.q


ALGORITHMS = {
    "Bubble Sort": bubble,
    "Selection Sort": selection,
    "Insertion Sort": insertion,
    "Quick Sort": quick,
    "Merge Sort": merge,
    "Bogo Sort": bogo,
}


COLORS = {"": "#2f6fdb", "cmp": "#f0b400", "swap": "#e5484d", "sorted": "#2aa56a"}


class Sound:
    RATE = 22050
    BUCKETS = 24

    def __init__(self):
        self.enabled = True
        self.files = {}
        self.last = 0.0
        self.dir = tempfile.mkdtemp(prefix="sortvis_")
        atexit.register(shutil.rmtree, self.dir, True)
        self.winsound = None
        self.player = None
        if sys.platform.startswith("win"):
            import winsound

            self.winsound = winsound
        elif sys.platform == "darwin":
            self.player = ["afplay"]
        elif shutil.which("paplay"):
            self.player = ["paplay"]
        elif shutil.which("aplay"):
            self.player = ["aplay", "-q"]

    def _make_file(self, bucket, ms=70):
        freq = 220 + bucket * 35
        n = int(self.RATE * ms / 1000)
        frames = bytearray()
        for i in range(n):
            env = min(1.0, i / 200, (n - i) / 400)
            v = int(9000 * env * math.sin(2 * math.pi * freq * i / self.RATE))
            frames += struct.pack("<h", v)
        path = os.path.join(self.dir, f"n{bucket}.wav")
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(self.RATE)
            w.writeframes(bytes(frames))
        return path

    def play(self, value, max_val):
        if not self.enabled:
            return
        now = time.monotonic()
        if now - self.last < 0.02:
            return
        self.last = now
        bucket = min(self.BUCKETS - 1, int(value / max_val * (self.BUCKETS - 1)))
        if bucket not in self.files:
            self.files[bucket] = self._make_file(bucket)
        path = self.files[bucket]
        if self.winsound:
            self.winsound.PlaySound(
                path, self.winsound.SND_FILENAME | self.winsound.SND_ASYNC
            )
        elif self.player:
            subprocess.Popen(
                self.player + [path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )


class App:
    def __init__(self, root):
        self.root = root
        root.title("Visualizer Algoritma Sorting")
        root.geometry("900x640")


        self.array = []
        self.original = []
        self.animations = []
        self.currentStep = 0
        self.isPlaying = False
        self.speed = 200
        self.timerId = None
        self.cmp = self.swp = 0
        self.last = None
        self.status = []

        self.sound = Sound()
        self._build_ui()
        self.random_data()


    def _build_ui(self):
        self.canvas = tk.Canvas(self.root, bg="#f6f8fa", highlightthickness=0, height=340)
        self.canvas.pack(fill="both", expand=True, padx=10, pady=(10, 4))
        self.canvas.bind("<Configure>", lambda e: self.draw())

        self.progress = ttk.Progressbar(self.root, maximum=1)
        self.progress.pack(fill="x", padx=10)

        bar = ttk.Frame(self.root)
        bar.pack(fill="x", padx=10, pady=6)
        self.b_play = ttk.Button(bar, text="Play", command=self.play)
        self.b_pause = ttk.Button(bar, text="Pause", command=self.pause)
        self.b_step = ttk.Button(bar, text="Step", command=self.step)
        self.b_reset = ttk.Button(bar, text="Reset", command=self.reset)
        for b in (self.b_play, self.b_pause, self.b_step, self.b_reset):
            b.pack(side="left", padx=3)
        ttk.Label(bar, text="  Jeda (ms):").pack(side="left")
        self.sp = tk.Scale(bar, from_=10, to=1000, resolution=10, orient="horizontal",
                           length=160, command=self._on_speed)
        self.sp.set(self.speed)
        self.sp.pack(side="left")
        self.snd_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            bar,
            text="Suara",
            variable=self.snd_var,
            command=lambda: setattr(self.sound, "enabled", self.snd_var.get()),
        ).pack(side="left", padx=10)

        cfg = ttk.Frame(self.root)
        cfg.pack(fill="x", padx=10)
        ttk.Label(cfg, text="Algoritma:").pack(side="left")
        self.algo = ttk.Combobox(cfg, values=list(ALGORITHMS), state="readonly", width=16)
        self.algo.current(0)
        self.algo.pack(side="left", padx=4)
        self.algo.bind("<<ComboboxSelected>>", self.on_algo)
        ttk.Label(cfg, text="  Jumlah:").pack(side="left")
        self.size = tk.Scale(cfg, from_=5, to=60, orient="horizontal", length=140,
                             command=lambda v: self._on_size())
        self.size.set(20)
        self.size.pack(side="left")
        self.b_gen = ttk.Button(cfg, text="Acak ulang", command=self.random_data)
        self.b_gen.pack(side="left", padx=6)

        man = ttk.Frame(self.root)
        man.pack(fill="x", padx=10, pady=6)
        ttk.Label(man, text="Data manual:").pack(side="left")
        self.manual = ttk.Entry(man, width=40)
        self.manual.pack(side="left", padx=4)
        self.manual.insert(0, "45, 12, 89, 30")
        self.b_manual = ttk.Button(man, text="Pakai data ini", command=self.use_manual)
        self.b_manual.pack(side="left")
        self.msg = ttk.Label(man, foreground="#e5484d")
        self.msg.pack(side="left", padx=8)

        self.counter = ttk.Label(self.root, font=("Consolas", 10, "bold"))
        self.counter.pack(anchor="w", padx=10)
        self.state_lbl = ttk.Label(self.root, font=("Consolas", 9), justify="left")
        self.state_lbl.pack(anchor="w", padx=10, pady=(2, 8))


    def draw(self):
        c = self.canvas
        c.delete("all")
        n = len(self.array)
        if not n:
            return
        w, h = c.winfo_width(), c.winfo_height()
        mx = max(self.original) or 1
        slot = w / n
        for i, v in enumerate(self.array):
            x0 = i * slot + 1
            y0 = h - 16 - (v / mx) * (h - 40)
            c.create_rectangle(x0, y0, x0 + slot - 2, h - 16, fill=COLORS[self.status[i]], width=0)
            if n <= 24:
                c.create_text(x0 + (slot - 2) / 2, y0 - 7, text=str(v), font=("Consolas", 8))

    def set_color(self, i, s):
        if self.status[i] == "sorted" and s != "sorted":
            return
        self.status[i] = s

    def apply_step(self, a):
        self.last = a
        t = a["type"]
        if t == "compare":
            for i in a["indices"]:
                self.set_color(i, "cmp")
            self.cmp += 1
            i, j = a["indices"]
            self.beep((self.array[i] + self.array[j]) / 2)
        elif t == "swap":
            for idx, hgt in zip(a["indices"], a["heights"]):
                self.array[idx] = hgt
                self.set_color(idx, "swap")
            self.swp += 1
            self.beep(max(a["heights"]))
        elif t == "overwrite":
            self.array[a["index"]] = a["height"]
            self.set_color(a["index"], "swap")
            self.swp += 1
            self.beep(a["height"])
        elif t == "revert":
            for i in a["indices"]:
                self.set_color(i, "")
        elif t == "sorted":
            self.set_color(a["index"], "sorted")
            self.beep(self.array[a["index"]])


    def finished(self):
        return len(self.animations) > 0 and self.currentStep >= len(self.animations)

    def locked(self):
        return len(self.animations) > 0 and not self.finished()

    def refresh(self):
        lk = "disabled" if self.locked() else "normal"
        self.algo.configure(state="disabled" if self.locked() else "readonly")
        for w in (self.size, self.b_gen, self.manual, self.b_manual):
            w.configure(state=lk)
        self.b_play.configure(state="disabled" if (self.isPlaying or self.finished()) else "normal")
        self.b_pause.configure(state="normal" if self.isPlaying else "disabled")
        self.b_step.configure(state="disabled" if self.finished() else "normal")
        total = len(self.animations)
        self.progress.configure(value=(self.currentStep / total) if total else 0)
        self.counter.configure(
            text=f"Perbandingan: {self.cmp}   Swap/tulis: {self.swp}   Langkah: {self.currentStep}/{total}")
        self.state_lbl.configure(
            text=(f"isPlaying={self.isPlaying}  speed={self.speed} ms  currentStep={self.currentStep}\n"
                  f"instruksi terakhir: {self.last}"))
        self.draw()


    def ensure_animations(self):
        if not self.animations:
            self.animations = ALGORITHMS[self.algo.get()](self.array[:])

    def tick(self):
        if not self.isPlaying:
            return
        self.apply_step(self.animations[self.currentStep])
        self.currentStep += 1
        if self.finished():
            self.finish()
            return
        self.refresh()

        self.timerId = self.root.after(self.speed, self.tick)

    def finish(self):
        self.isPlaying = False
        if self.timerId:
            self.root.after_cancel(self.timerId)
        self.status = ["sorted"] * len(self.array)
        self.sweep()
        self.refresh()

    def beep(self, value):
        self.sound.play(value, max(self.original) or 1)

    def sweep(self):
        n = len(self.array)
        stride = max(1, n // 30)
        for k, i in enumerate(range(0, n, stride)):
            self.root.after(k * 30, self.beep, self.array[i])

    def play(self):
        if self.finished() or self.isPlaying:
            return
        self.ensure_animations()
        self.isPlaying = True
        self.refresh()
        self.tick()

    def pause(self):
        if self.timerId:
            self.root.after_cancel(self.timerId)
            self.timerId = None
        self.isPlaying = False
        self.refresh()

    def step(self):
        self.pause()
        if self.finished():
            return
        self.ensure_animations()
        self.apply_step(self.animations[self.currentStep])
        self.currentStep += 1
        if self.finished():
            self.finish()
        else:
            self.refresh()

    def reset(self):
        if self.timerId:
            self.root.after_cancel(self.timerId)
            self.timerId = None
        self.isPlaying = False
        self.currentStep = 0
        self.animations = []
        self.array = self.original[:]
        self.status = [""] * len(self.array)
        self.cmp = self.swp = 0
        self.last = None
        self.refresh()

    def set_data(self, arr):
        self.original = arr[:]
        self.reset()

    def random_data(self):
        self.msg.configure(text="")
        self.set_data([random.randint(10, 99) for _ in range(int(self.size.get()))])

    def _on_size(self):
        if hasattr(self, "b_gen") and not self.locked():
            self.random_data()

    def _on_speed(self, v):
        self.speed = int(float(v))

    def on_algo(self, _event=None):
        bogo = self.algo.get() == "Bogo Sort"
        self.size.configure(from_=3 if bogo else 5, to=7 if bogo else 60)
        if bogo and self.size.get() > 7:
            self.size.set(5)
        if bogo and len(self.original) > 7:
            self.random_data()
        else:
            self.reset()
        if bogo:
            self.msg.configure(
                text="Bogo Sort mengacak sampai kebetulan terurut. "
                "Ukuran dibatasi 3 sampai 7 dan bisa lama."
            )

    def use_manual(self):
        max_len = 7 if self.algo.get() == "Bogo Sort" else 60
        try:
            vals = [int(x) for x in self.manual.get().replace(",", " ").split()]
            assert 2 <= len(vals) <= max_len and all(v > 0 for v in vals)
        except Exception:
            self.msg.configure(
                text=f"Masukkan 2 sampai {max_len} angka positif, dipisah koma."
            )
            return
        self.msg.configure(text="")
        self.set_data(vals)


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()