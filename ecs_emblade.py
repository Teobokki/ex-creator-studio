"""Emblade Starheart Studio\u2122 - a scene-based image board (like PDF pages). No lip sync, no TTS.
Scenes each keep their own images; FREE placement, AUTO COLLAGE, or ARCHIVE pick. (c)2026 EX Inc./HYPERION DIGITAL (c)2026"""
import copy, io, json, math, os, threading, time, zipfile
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import ecs_emblade_media as media
from PIL import Image, ImageOps, ImageTk, ImageDraw

BOARD_NAME = "Emblade Starheart Studio\u2122"
BW, BH = 1920, 1080          # a scene is 1920x1080 (16:9), like a slide / PDF page
MAXN = 24
MARGIN, GAP = 16, 12
PROJ_EXT = ".emblade"
LAYOUTS = (("free", "FREE"), ("auto", "AUTO COLLAGE"), ("pick", "ARCHIVE"))


def new_scene():
    return {"layout": "free", "slots": [None] * 4, "items": [], "text": "", "voice": media.DEFAULT_VOICE}


def grid_cells(n):
    """n cells (x0, y0, x1, y1 in board units) that fill the scene: even rows, each row stretched to full width."""
    if n <= 0:
        return []
    best = None
    for r in range(1, n + 1):
        k = int(math.ceil(n / float(r)))
        sc = abs(math.log(((BW - 2 * MARGIN) / float(k)) / ((BH - 2 * MARGIN) / float(r)) / 1.4)) + 0.02 * (r * k - n)
        if best is None or sc < best[0]:
            best = (sc, r)
    rows = best[1]
    counts = [n // rows + (1 if i < n % rows else 0) for i in range(rows)]
    ch = (BH - 2 * MARGIN - (rows - 1) * GAP) / float(rows)
    out = []
    for ri, k in enumerate(counts):
        cw = (BW - 2 * MARGIN - (k - 1) * GAP) / float(k); y0 = MARGIN + ri * (ch + GAP)
        for ci in range(k):
            x0 = MARGIN + ci * (cw + GAP); out.append((x0, y0, x0 + cw, y0 + ch))
    return out


class EmbladePanel(tk.Frame):
    TAB = "emblade"                 # tab key in the main window; subclasses (AGE OF CHICS™) use their own
    NAME = BOARD_NAME               # shown in headers, export file names and project dialogs
    EXT = PROJ_EXT                  # project file extension (each board has its own, so projects never mix)
    LOGO = "emblade_logo.png"       # header wordmark; None = plain text header with NAME

    def __init__(self, master, app, ui):
        super().__init__(master, bg=ui.BG)
        self.app, self.ui = app, ui
        self.archive = []                 # every image added in this project: {"name","path","full","prev"}
        self.scenes = [new_scene()]; self.cur = 0
        self.sel = None; self.drag = None; self.pen = None
        self._tiles = {}; self._thumbs = {}; self._photo = None; self._refs = []; self._geom = (0, 0, 1, 1)
        self._job = None; self._dirty = False; self._loaded = None; self.busy = False
        self.player = ui.Player(); self.vlabels = {}
        self._build()
        self.after(400, self._init_pen)
        threading.Thread(target=self._load_voices, daemon=True).start()
        self.after(200, self._drop_poll)
        app.bind("<Delete>", lambda e: self.app.tab == self.TAB and self.app.focus_get() is not self.txt and self.delete_sel(), add="+")
        app.bind("<Control-v>", self._ctrl_v, add="+")
        app.bind("<Control-V>", self._ctrl_v, add="+")
        app.bind_all("<MouseWheel>", self._wheel_any, add="+")

    # ------------------------------------------------------------------ UI
    def _build(self):
        u = self.ui; Btn = u.Btn; F = u.FONT
        head = tk.Frame(self, bg=u.BG); head.pack(fill="x", padx=16, pady=(8, 0))
        if not self.LOGO:
            tk.Label(head, text=self.NAME, bg=u.BG, fg=u.TXT, font=(F, 20, "bold"), anchor="w").pack(side="left")
        else:
          try:   # the user's wordmark (kept in its own aspect ratio) + "Studio\u2122" so the full name still reads
              lg = Image.open(u.res_path("assets", self.LOGO)).convert("RGBA"); h = 36
              self._logo = ImageTk.PhotoImage(lg.resize((int(round(lg.width * h / float(lg.height))), h), Image.LANCZOS))
              tk.Label(head, image=self._logo, bg=u.BG).pack(side="left")
              tk.Label(head, text="Studio\u2122", bg=u.BG, fg=u.TXT, font=(F, 20, "bold")).pack(side="left", padx=(10, 0), pady=(2, 0))
          except Exception:
            tk.Label(head, text=self.NAME, bg=u.BG, fg=u.TXT, font=(F, 13, "bold"), anchor="w").pack(side="left")
        bar = tk.Frame(self, bg=u.BG); bar.pack(fill="x", padx=16, pady=(6, 4))
        Btn(bar, "\u2b06  Add image", self.add_images, fill=u.RED, fg="white", hover=u.RED2).pack(side="left")
        Btn(bar, "+  ADD SCENE", self.add_scene, fill=u.CARD2).pack(side="left", padx=(8, 0))
        Btn(bar, "\u25c0", lambda: self.go(-1), padx=10).pack(side="left", padx=(16, 0))
        self.lbl_scene = tk.Label(bar, text="", bg=u.BG, fg=u.TXT, font=(F, 10, "bold"), width=14); self.lbl_scene.pack(side="left")
        Btn(bar, "\u25b6", lambda: self.go(1), padx=10).pack(side="left")
        self.b_vid = Btn(bar, "\u25b6  DOWNLOAD VIDEO", self.download_video, fill=u.RED, fg="white", hover=u.RED2); self.b_vid.pack(side="right")
        self.b_down = Btn(bar, "\u2b07  PNG", self.download, fill=u.CARD2); self.b_down.pack(side="right", padx=(0, 8))
        Btn(bar, "\u2b07  All scenes", self.download_all, fill=u.CARD2).pack(side="right", padx=(0, 8))
        self._trash = u.trash_icon()
        Btn(bar, " Bin", self.bin, fill=u.CARD2, hover="#5a1f1f", image=self._trash, compound="left").pack(side="right", padx=(0, 8))

        bar2 = tk.Frame(self, bg=u.BG); bar2.pack(fill="x", padx=16, pady=(0, 6))
        tk.Label(bar2, text="LAYOUT", bg=u.BG, fg=u.MUT, font=(F, 8, "bold")).pack(side="left", padx=(0, 6))
        self.seg = {}
        for key, label in LAYOUTS:
            b = Btn(bar2, label, lambda k=key: self.set_layout(k), padx=10, pady=5, font=(F, 9, "bold")); b.pack(side="left", padx=(0, 4)); self.seg[key] = b
        tk.Label(bar2, text="IMAGES", bg=u.BG, fg=u.MUT, font=(F, 8, "bold")).pack(side="left", padx=(14, 6))
        self.b_minus = Btn(bar2, "\u2212", lambda: self.set_count(-1), padx=9, pady=4); self.b_minus.pack(side="left")
        self.lbl_n = tk.Label(bar2, text="4", bg=u.BG, fg=u.TXT, font=(F, 11, "bold"), width=3); self.lbl_n.pack(side="left")
        self.b_plus = Btn(bar2, "+", lambda: self.set_count(1), padx=9, pady=4); self.b_plus.pack(side="left")
        Btn(bar2, "Open\u2026", self.open_project, padx=10, pady=5, font=(F, 9, "bold")).pack(side="right")
        Btn(bar2, "Save\u2026", self.save_project, padx=10, pady=5, font=(F, 9, "bold")).pack(side="right", padx=(0, 4))
        self.b_del = Btn(bar2, "Delete image", self.delete_sel, padx=10, pady=5, font=(F, 9, "bold")); self.b_del.pack(side="right", padx=(0, 12))
        self.b_front = Btn(bar2, "Bring to front", self.to_front, padx=10, pady=5, font=(F, 9, "bold")); self.b_front.pack(side="right", padx=(0, 4))

        srow = tk.Frame(self, bg=u.BG); srow.pack(side="bottom", fill="x", padx=16, pady=(0, 6))
        self.status = tk.Label(srow, text="", bg=u.BG, fg=u.MUT, font=(F, 9), anchor="w"); self.status.pack(side="left", fill="x", expand=True)
        nar = tk.Frame(self, bg=u.PANEL, highlightbackground=u.BORDER, highlightthickness=1); nar.pack(side="bottom", fill="x", padx=16, pady=(0, 6))
        hd = tk.Frame(nar, bg=u.PANEL); hd.pack(fill="x", padx=12, pady=(6, 2))
        self.lbl_nar = tk.Label(hd, text="NARRATION FOR THIS SCENE", bg=u.PANEL, fg=u.MUT, font=(F, 8, "bold")); self.lbl_nar.pack(side="left")
        self.lbl_dur = tk.Label(hd, text="", bg=u.PANEL, fg=u.DIM, font=(F, 8)); self.lbl_dur.pack(side="right")
        self.txt = tk.Text(nar, height=2, bg=u.CARD, fg=u.TXT, insertbackground=u.RED, relief="flat", wrap="word", font=(F, 11), padx=8, pady=5,
                           highlightthickness=1, highlightbackground=u.BORDER, highlightcolor=u.RED, selectbackground=u.RED, undo=True)
        self.txt.pack(fill="x", padx=12)
        self.txt.bind("<KeyRelease>", self._text_changed); self.txt.bind("<FocusOut>", lambda e: self._draw_scenes())
        self.txt.bind("<Control-Return>", lambda e: (self.play(), "break")[1])
        vr = tk.Frame(nar, bg=u.PANEL); vr.pack(fill="x", padx=12, pady=(5, 7))
        tk.Label(vr, text="Voice", bg=u.PANEL, fg=u.MUT, font=(F, 9)).pack(side="left")
        self.vlabels = {k: l for l, k, _ in media.VOICES}; self.vkeys = {l: k for l, k, _ in media.VOICES}
        self.voice_var = tk.StringVar(value=media.VOICES[0][0])
        self.cb = ttk.Combobox(vr, textvariable=self.voice_var, state="readonly", width=36, font=(F, 9), values=[l for l, _, _ in media.VOICES])
        self.cb.pack(side="left", padx=(6, 6)); self.cb.bind("<<ComboboxSelected>>", self._voice_changed)
        Btn(vr, "Use for all scenes", self._voice_all, padx=8, pady=4, font=(F, 8, "bold")).pack(side="left")
        self.b_stop = Btn(vr, "\u25a0  Stop", self.stop_voice, padx=10, pady=5, font=(F, 9, "bold")); self.b_stop.pack(side="right")
        Btn(vr, "\u25b6  Play narration", self.play, fill=u.RED, fg="white", hover=u.RED2, padx=10, pady=5, font=(F, 9, "bold")).pack(side="right", padx=(0, 8))
        tk.Label(vr, text="Ctrl+Enter", bg=u.PANEL, fg=u.DIM, font=(F, 8)).pack(side="right", padx=8)
        self.lbl_note = tk.Label(nar, text="", bg=u.PANEL, fg=u.AMBER, font=(F, 8), anchor="w", justify="left", wraplength=900)
        self.prog = ttk.Progressbar(srow, style="red.Horizontal.TProgressbar", length=180, mode="determinate", maximum=1.0)
        mid = tk.Frame(self, bg=u.BG); mid.pack(fill="both", expand=True, padx=16, pady=(0, 6))
        left = tk.Frame(mid, bg=u.PANEL, width=176, highlightbackground=u.BORDER, highlightthickness=1); left.pack(side="left", fill="y"); left.pack_propagate(False)
        tk.Label(left, text="SCENES", bg=u.PANEL, fg=u.MUT, font=(F, 8, "bold"), anchor="w").pack(fill="x", padx=10, pady=(8, 4))
        Btn(left, "+  ADD SCENE", self.add_scene, fill=u.RED, fg="white", hover=u.RED2, pady=5, font=(F, 9, "bold")).pack(fill="x", padx=8)
        r = tk.Frame(left, bg=u.PANEL); r.pack(fill="x", padx=8, pady=(4, 6))
        for t, c in (("Copy", self.dup_scene), ("Delete", self.del_scene), ("\u25b2", lambda: self.move_scene(-1)), ("\u25bc", lambda: self.move_scene(1))):
            Btn(r, t, c, padx=5, pady=3, font=(F, 8, "bold")).pack(side="left", expand=True, fill="x", padx=1)
        self.sc = tk.Canvas(left, bg=u.PANEL, highlightthickness=0); self.sc.pack(fill="both", expand=True)
        self.sc.bind("<Button-1>", self._scene_click); self.sc.bind("<Configure>", lambda e: self._draw_scenes())
        right = tk.Frame(mid, bg=u.PANEL, width=176, highlightbackground=u.BORDER, highlightthickness=1); right.pack(side="right", fill="y"); right.pack_propagate(False)
        self.lbl_arch = tk.Label(right, text="ARCHIVE", bg=u.PANEL, fg=u.MUT, font=(F, 8, "bold"), anchor="w"); self.lbl_arch.pack(fill="x", padx=10, pady=(8, 2))
        tk.Label(right, text="Every image you've added. Click one to use it in this scene.", bg=u.PANEL, fg=u.DIM, font=(F, 8), wraplength=150, justify="left", anchor="w").pack(fill="x", padx=10, pady=(0, 4))
        self.ac = tk.Canvas(right, bg=u.PANEL, highlightthickness=0); self.ac.pack(fill="both", expand=True)
        self.ac.bind("<Button-1>", self._arch_click); self.ac.bind("<Button-3>", self._arch_right); self.ac.bind("<Configure>", lambda e: self._draw_archive())
        self.cv = tk.Canvas(mid, bg=u.CARD, highlightthickness=1, highlightbackground=u.BORDER, cursor="arrow")
        self.cv.pack(side="left", fill="both", expand=True, padx=8)
        self.cv.bind("<Configure>", lambda e: self._sched())
        self.cv.bind("<ButtonPress-1>", self._press); self.cv.bind("<B1-Motion>", self._motion)
        self.cv.bind("<ButtonRelease-1>", self._release); self.cv.bind("<Button-3>", self._right)
        self.cv.bind("<Motion>", self._hover)
        self.sync()

    def _dur_hint(self):
        t = media.clean(self.scene.get("text", ""))
        self.lbl_dur.configure(text=("about %.0f s of speech" % max(1.0, len(t.split()) / 2.6)) if t else "no narration: this scene lasts %d s in the video" % media.SCENE_SECS)

    def _ctrl_v(self, e):
        if self.app.tab == self.TAB and self.app.focus_get() is not self.txt:
            self.paste()

    def _text_changed(self, e=None):
        self.scene["text"] = self.txt.get("1.0", "end").strip("\n"); self._dur_hint()

    def _voice_changed(self, e=None):
        self.scene["voice"] = self.vkeys.get(self.voice_var.get(), media.DEFAULT_VOICE)

    def _voice_all(self):
        self._voice_changed()
        for sc in self.scenes: sc["voice"] = self.scene["voice"]
        self.say("This voice is now used for every scene.", self.ui.GREEN)

    def _load_voices(self):
        names = media.installed_voices()
        def add():
            for n in names:
                lab = "Windows voice (offline) \u2013 " + n
                if lab not in self.vkeys:
                    self.vkeys[lab] = "win:" + n; self.vlabels["win:" + n] = lab
            self.cb.configure(values=[l for l, _, _ in media.VOICES] + [l for l in self.vkeys if l.startswith("Windows voice")])
        self.after(0, add)

    def play(self):
        """Preview this scene's narration (no lip sync)."""
        self._text_changed(); sc = self.scene; text = media.clean(sc.get("text", ""))
        if not text:
            self.say("Type the narration for this scene first.", self.ui.AMBER); return
        self.stop_voice(); self.say("Making the voice\u2026")
        key = sc.get("voice", media.DEFAULT_VOICE)
        def work():
            try:
                wav, sec, eng = media.synth(text, key); err = None; note = media.info.get("note", "")
            except Exception as ex:
                wav = sec = eng = None; err = str(ex); note = ""
            self.after(0, lambda: self._played(wav, sec, eng, err, note))
        threading.Thread(target=work, daemon=True).start()

    def _played(self, wav, sec, eng, err, note=""):
        self.set_note(note)
        if err:
            self.say("Couldn't make the voice: %s" % err[:200], self.ui.RED2); return
        self.player.play(wav)
        if str(eng).startswith("windows"):
            self.say("Playing narration \u00b7 %.1f s \u00b7 offline Windows voice" % sec, self.ui.AMBER)
        else:
            self.say("Playing narration \u00b7 %.1f s \u00b7 %s" % (sec, "natural online voice (saved)" if eng == "cache" else "natural online voice"), self.ui.GREEN)

    def set_note(self, text):
        """Small amber notice under the voice row; shown only while the offline Windows voice is in use."""
        if text:
            self.lbl_note.configure(text=text); self.lbl_note.pack(fill="x", padx=12, pady=(0, 6))
        else:
            self.lbl_note.pack_forget()

    def stop_voice(self):
        try: self.player.stop()
        except Exception: pass

    def download_video(self):
        if self.busy: return
        self._text_changed(); items = []
        for sc in self.scenes:
            if self._count_images(sc) or media.clean(sc.get("text", "")):
                items.append((self.render(sc, media.OUT_W, media.OUT_H, final=True), sc.get("text", ""), sc.get("voice", media.DEFAULT_VOICE)))
        if not items:
            messagebox.showinfo(self.ui.APP, "Add images (and narration) to your scenes first.", parent=self.app); return
        out = filedialog.asksaveasfilename(parent=self.app, title="Save video", initialdir=self.ui.downloads_dir(), defaultextension=".mp4",
                                           initialfile="%s %s.mp4" % (self.NAME, self._stamp()), filetypes=[("MP4 video", "*.mp4")])
        if not out: return
        self.stop_voice(); self.busy = True; self.b_vid.set_enabled(False)
        self.prog.configure(value=0); self.prog.pack(side="right")
        def prog(f): self.after(0, lambda: self.prog.configure(value=f))
        def stat(t): self.after(0, lambda: self.say(t))
        def work():
            try:
                warns = media.export_video(items, out, prog, stat); err = None
            except Exception as ex:
                warns = []; err = str(ex)
            self.after(0, lambda: self._video_done(out, warns, err))
        threading.Thread(target=work, daemon=True).start()

    def _video_done(self, out, warns, err):
        self.busy = False; self.b_vid.set_enabled(True); self.prog.pack_forget()
        if err:
            self.say("Video export failed: %s" % err[:200], self.ui.RED2); messagebox.showerror(self.ui.APP, "Couldn't save the video:\n" + err, parent=self.app); return
        self.say("Saved: " + out + ("  (%s)" % " ".join(warns) if warns else ""), self.ui.AMBER if warns else self.ui.GREEN)
        if warns:
            messagebox.showwarning(self.ui.APP, "The video was saved, but:\n\n" + "\n".join(warns), parent=self.app)
        self._offer(out)

    def say(self, t, color=None):
        self.status.configure(text=t, fg=color or self.ui.MUT)

    # ------------------------------------------------------------------ state helpers
    @property
    def scene(self):
        return self.scenes[self.cur]

    def _usage(self, k, skip=None):
        n = 0
        for sc in self.scenes:
            if sc is skip: continue
            n += sum(1 for a in sc["slots"] if a == k) + sum(1 for it in sc["items"] if it["aid"] == k)
        return n

    def _autofill(self, sc):
        if sc["layout"] != "auto":
            return
        empty = [i for i, a in enumerate(sc["slots"]) if a is None]
        if not empty:
            return
        here = set(a for a in sc["slots"] if a is not None)
        mine = set(it["aid"] for it in sc["items"])   # images already placed in this scene (free mode) come first, then ones used least elsewhere
        cands = sorted([k for k in range(len(self.archive)) if k not in here], key=lambda k: (0 if k in mine else 1, self._usage(k, sc), k))
        for i, k in zip(empty, cands):
            sc["slots"][i] = k

    def _count_images(self, sc):
        return len(sc["items"]) if sc["layout"] == "free" else sum(1 for a in sc["slots"] if a is not None)

    def changed(self, thumbs=True):
        self._autofill(self.scene)
        self._thumbs.pop(id(self.scene), None)
        self.sync(); self.redraw()
        if thumbs:
            self._draw_scenes(); self._draw_archive()

    def sync(self):
        u = self.ui; sc = self.scene
        self.lbl_scene.configure(text="Scene %d / %d" % (self.cur + 1, len(self.scenes)))
        for k, b in self.seg.items():
            b.set_fill(u.RED if sc["layout"] == k else u.CARD2, u.RED2 if sc["layout"] == k else u.BORDER)
        grid = sc["layout"] != "free"
        self.lbl_n.configure(text=str(len(sc["slots"])) if grid else "\u2013", fg=u.TXT if grid else u.DIM)
        for b in (self.b_minus, self.b_plus):
            b.set_enabled(grid)
        self.b_front.set_enabled(not grid); self.b_del.configure(text="Delete image" if sc["layout"] != "auto" else "Remove slot")
        self.b_del.set_enabled(self.sel is not None)
        if self._loaded is not sc:
            self._loaded = sc; self.txt.delete("1.0", "end"); self.txt.insert("1.0", sc.get("text", ""))
            self.voice_var.set(self.vlabels.get(sc.get("voice", media.DEFAULT_VOICE), media.VOICES[0][0]))
        self.lbl_nar.configure(text="NARRATION FOR SCENE %d  (spoken in the video \u00b7 no lip sync)" % (self.cur + 1))
        self._dur_hint()

    # ------------------------------------------------------------------ images in / out
    def _load(self, path):
        im = Image.open(path)
        try: im.seek(0)
        except Exception: pass
        im = ImageOps.exif_transpose(im).convert("RGBA")
        if max(im.size) > 2048:
            im.thumbnail((2048, 2048), Image.LANCZOS)
        return im

    def _arch_add(self, im, name, path=None):
        if path:
            for i, a in enumerate(self.archive):
                if a["path"] == path:
                    return i
        prev = im.copy(); prev.thumbnail((1000, 1000), Image.BILINEAR)
        self.archive.append({"name": name, "path": path, "full": im, "prev": prev}); return len(self.archive) - 1

    def add_images(self):
        ps = filedialog.askopenfilenames(parent=self.app, title="Add images", initialdir=self.ui.downloads_dir(), filetypes=self.ui.IMG_TYPES)
        if ps:
            self.add_paths(list(ps))

    IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff")

    def add_paths(self, paths):
        ok = [p for p in paths if p.lower().endswith(self.IMG_EXT)]
        if not ok:
            self.say("Drop PNG, JPG or WEBP images here.", self.ui.AMBER); return
        n = 0
        for p in ok:
            try:
                im = self._load(p)
            except Exception as e:
                messagebox.showerror(self.ui.APP, "Couldn't open %s:\n%s" % (os.path.basename(p), e), parent=self.app); continue
            self._place(self._arch_add(im, os.path.basename(p), p), new=True); n += 1
        self.changed(); self.say("%d image%s added. They're in the ARCHIVE for every scene." % (n, "" if n == 1 else "s"), self.ui.GREEN)

    def paste(self):
        try:
            from PIL import ImageGrab
            im = ImageGrab.grabclipboard() if os.name == "nt" else None
        except Exception:
            im = None
        if isinstance(im, Image.Image):
            im = im.convert("RGBA")
            if max(im.size) > 2048: im.thumbnail((2048, 2048), Image.LANCZOS)
            self._place(self._arch_add(im, "Pasted screenshot %d" % (len(self.archive) + 1)), new=True); self.changed()
            self.say("Pasted image added to scene %d and to the ARCHIVE." % (self.cur + 1), self.ui.GREEN)
        elif isinstance(im, list) and im:
            self.add_paths(im)
        else:
            self.say("Nothing to paste (copy an image or a screenshot first).", self.ui.AMBER)

    def _place(self, aid, new=False, replace_sel=False):
        """Put archive image `aid` on the current scene: a free item, or a collage slot."""
        sc = self.scene
        if sc["layout"] == "free":
            iw, ih = self.archive[aid]["full"].size
            w = min(iw, BW * 0.5, BH * 0.55 * iw / float(ih)); n = len(sc["items"])
            sc["items"].append({"aid": aid, "x": BW / 2.0 + 40 * (n % 6) - 100, "y": BH / 2.0 + 30 * (n % 6) - 70, "w": float(w)})
            self.sel = len(sc["items"]) - 1; return True
        sl = sc["slots"]
        if aid in sl and not replace_sel:
            return False
        if replace_sel and self.sel is not None and self.sel < len(sl):
            sl[self.sel] = aid; return True
        if None in sl:
            i = sl.index(None); sl[i] = aid; self.sel = i; return True
        if len(sl) < MAXN:
            sl.append(aid); self.sel = len(sl) - 1; return True
        self.say("This scene is full (%d images). Remove one first." % MAXN, self.ui.AMBER); return False

    def _drop_poll(self):
        try:
            while self.pen is not None and self.pen.dropped:
                files, _, _ = self.pen.dropped.pop(0); self.add_paths(files)
        except Exception as ex:
            self.say("Drop failed: %s" % ex, self.ui.RED2)
        self.after(150, self._drop_poll)

    def _init_pen(self):
        try:
            import ecs_art
            self.pen = ecs_art.PenPressure(self.cv)
        except Exception:
            self.pen = None

    # ------------------------------------------------------------------ scenes
    def add_scene(self):
        self.scenes.append(new_scene()); self.cur = len(self.scenes) - 1; self.sel = None
        self.changed(); self.say("Scene %d added. Add images, or pick them from the ARCHIVE." % (self.cur + 1), self.ui.GREEN)

    def dup_scene(self):
        self.scenes.insert(self.cur + 1, copy.deepcopy(self.scene)); self.cur += 1; self.sel = None; self.changed()
        self.say("Scene duplicated.", self.ui.GREEN)

    def del_scene(self):
        if self._count_images(self.scene) and not messagebox.askyesno(self.ui.APP, "Delete scene %d? Its images stay in the ARCHIVE." % (self.cur + 1), parent=self.app):
            return
        if len(self.scenes) == 1:
            self.scenes[0] = new_scene()
        else:
            del self.scenes[self.cur]; self.cur = min(self.cur, len(self.scenes) - 1)
        self.sel = None; self.changed()

    def move_scene(self, d):
        j = self.cur + d
        if 0 <= j < len(self.scenes):
            self.scenes[self.cur], self.scenes[j] = self.scenes[j], self.scenes[self.cur]; self.cur = j; self.changed()

    def go(self, d):
        j = self.cur + d
        if 0 <= j < len(self.scenes):
            self.cur = j; self.sel = None; self.changed()

    def set_layout(self, k):
        self.scene["layout"] = k; self.sel = None; self.changed()
        self.say({"free": "FREE: drag images, resize from a corner.", "auto": "AUTO COLLAGE: the chosen number of images fill the scene. Use \u2212 / + to change it.",
                  "pick": "ARCHIVE: click a slot, then click an image in the ARCHIVE to put it there."}[k])

    def set_count(self, d):
        sl = self.scene["slots"]; n = max(1, min(MAXN, len(sl) + d))
        if n < len(sl): del sl[n:]
        else: sl.extend([None] * (n - len(sl)))
        if self.sel is not None and self.sel >= n: self.sel = None
        self.changed()

    def bin(self):
        if (self.archive or any(self._count_images(s) for s in self.scenes)) and not messagebox.askyesno(self.ui.APP, "Clear the whole board (all scenes and the ARCHIVE)?", parent=self.app):
            return
        self.archive = []; self.scenes = [new_scene()]; self.cur = 0; self.sel = None; self._tiles.clear(); self._thumbs.clear()
        self.changed(); self.say("Board cleared.")

    def delete_sel(self):
        sc = self.scene
        if self.sel is None: return
        if sc["layout"] == "free":
            if self.sel < len(sc["items"]): del sc["items"][self.sel]
        elif sc["layout"] == "auto":
            if self.sel < len(sc["slots"]) and len(sc["slots"]) > 1: del sc["slots"][self.sel]
        elif self.sel < len(sc["slots"]):
            sc["slots"][self.sel] = None
        self.sel = None; self.changed()

    def to_front(self):
        sc = self.scene
        if sc["layout"] == "free" and self.sel is not None and self.sel < len(sc["items"]):
            sc["items"].append(sc["items"].pop(self.sel)); self.sel = len(sc["items"]) - 1; self.changed()

    # ------------------------------------------------------------------ rendering
    def _src(self, aid, final):
        return self.archive[aid]["full" if final else "prev"]

    def _resized(self, aid, size, final, fit=False):
        key = (aid, size, final, fit)
        if final:
            c = None
        else:
            c = self._tiles.get(key)
        if c is None:
            src = self._src(aid, final); m = Image.LANCZOS if final else Image.BILINEAR
            c = ImageOps.fit(src, size, m) if fit else src.resize(size, m)
            if not final:
                if len(self._tiles) > 80: self._tiles.clear()
                self._tiles[key] = c
        return c

    def render(self, sc, W, H, final=False):
        out = Image.new("RGB", (W, H), self.ui.BOARD_RGB); s = W / float(BW)
        if sc["layout"] == "free":
            for it in sc["items"]:
                iw, ih = self.archive[it["aid"]]["full"].size
                w = max(2, int(round(it["w"] * s))); h = max(2, int(round(w * ih / float(iw))))
                t = self._resized(it["aid"], (w, h), final)
                out.paste(t, (int(round(it["x"] * s - w / 2.0)), int(round(it["y"] * s - h / 2.0))), t)
        else:
            for a, c in zip(sc["slots"], grid_cells(len(sc["slots"]))):
                if a is None: continue
                x0, y0, x1, y1 = [int(round(v * s)) for v in c]
                t = self._resized(a, (max(2, x1 - x0), max(2, y1 - y0)), final, fit=True)
                out.paste(t, (x0, y0), t)
        return out

    def _sched(self):
        if self._job is None:
            self._job = self.after(40, self._do_sched)

    def _do_sched(self):
        self._job = None; self.redraw()

    def redraw(self):
        u = self.ui; cv = self.cv; cw, ch = cv.winfo_width(), cv.winfo_height()
        if cw < 60 or ch < 60: return
        W = int(min(cw - 20, (ch - 20) * 16 / 9.0)); H = int(W * 9 / 16.0)
        ox, oy = (cw - W) // 2, (ch - H) // 2; s = W / float(BW); self._geom = (ox, oy, s, W, H)
        self._photo = ImageTk.PhotoImage(self.render(self.scene, W, H))
        cv.delete("all"); cv.create_image(ox, oy, image=self._photo, anchor="nw")
        cv.create_rectangle(ox, oy, ox + W, oy + H, outline=u.BORDER)
        sc = self.scene
        if sc["layout"] == "free":
            if not sc["items"]:
                cv.create_text(cw / 2, ch / 2, text="Click here or press Add image to add pictures from your Downloads.\nYou can also drop images or press Ctrl+V.",
                               fill=u.MUT, font=(u.FONT, 11), justify="center")
            if self.sel is not None and self.sel < len(sc["items"]):
                x0, y0, x1, y1 = self._item_box(sc["items"][self.sel])
                cv.create_rectangle(x0, y0, x1, y1, outline=u.RED, width=2)
                for hx, hy in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
                    cv.create_rectangle(hx - 6, hy - 6, hx + 6, hy + 6, fill=u.RED, outline="white")
        else:
            for i, c in enumerate(grid_cells(len(sc["slots"]))):
                x0, y0, x1, y1 = ox + c[0] * s, oy + c[1] * s, ox + c[2] * s, oy + c[3] * s
                if sc["slots"][i] is None:
                    cv.create_rectangle(x0, y0, x1, y1, outline=u.DIM, dash=(4, 4))
                    cv.create_text((x0 + x1) / 2, (y0 + y1) / 2, fill=u.MUT, font=(u.FONT, 9, "bold"),
                                   text="+  pick from ARCHIVE" if sc["layout"] == "pick" else "(no image yet)")
                if i == self.sel:
                    cv.create_rectangle(x0, y0, x1, y1, outline=u.RED, width=3)

    def _item_box(self, it):
        ox, oy, s = self._geom[:3]
        iw, ih = self.archive[it["aid"]]["full"].size; w = it["w"] * s; h = w * ih / float(iw)
        cx, cy = ox + it["x"] * s, oy + it["y"] * s
        return cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2

    # ------------------------------------------------------------------ side panels
    def _draw_scenes(self):
        u = self.ui; c = self.sc; c.delete("all"); self._refs = []; W = max(c.winfo_width(), 150)
        tw = W - 20; th = int(tw * 9 / 16); y = 6
        for i, sc in enumerate(self.scenes):
            im = self._thumbs.get(id(sc))
            if im is None:
                im = self._thumbs[id(sc)] = ImageTk.PhotoImage(self.render(sc, tw, th))
            self._refs.append(im)
            c.create_image(10, y, image=im, anchor="nw")
            c.create_rectangle(10, y, 10 + tw, y + th, outline=u.RED if i == self.cur else u.BORDER, width=3 if i == self.cur else 1)
            n = self._count_images(sc)
            c.create_text(10, y + th + 4, anchor="nw", fill=u.TXT if i == self.cur else u.MUT, font=(u.FONT, 8, "bold"),
                          text="%d   \u00b7   %d image%s%s" % (i + 1, n, "" if n == 1 else "s", "   \u266a" if media.clean(sc.get("text", "")) else ""))
            y += th + 26
        c.configure(scrollregion=(0, 0, W, y)); self._scene_rows = (th + 26, y)

    def _scene_click(self, e):
        y = self.sc.canvasy(e.y); i = int((y - 6) // self._scene_rows[0])
        if 0 <= i < len(self.scenes) and i != self.cur:
            self.cur = i; self.sel = None; self.changed()

    def _draw_archive(self):
        u = self.ui; c = self.ac; c.delete("all"); self._ar = []; W = max(c.winfo_width(), 150)
        self.lbl_arch.configure(text="ARCHIVE  (%d)" % len(self.archive))
        cell = (W - 8) // 2; sc = self.scene
        used = set(sc["slots"]) | set(it["aid"] for it in sc["items"]) if sc["layout"] != "free" else set(it["aid"] for it in sc["items"])
        for k, a in enumerate(self.archive):
            if "thumb" not in a:
                t = a["prev"].copy(); t.thumbnail((cell - 10, cell - 10), Image.LANCZOS)
                bg = Image.new("RGBA", t.size, self.ui.CARD2); bg.paste(t, (0, 0), t)
                a["thumb"] = ImageTk.PhotoImage(bg)
            self._ar.append(a["thumb"])
            x, y = 4 + (k % 2) * cell, 4 + (k // 2) * cell
            c.create_rectangle(x, y, x + cell - 4, y + cell - 4, outline=u.GREEN if k in used else u.BORDER, width=2 if k in used else 1)
            c.create_image(x + (cell - 4) / 2, y + (cell - 4) / 2, image=a["thumb"])
        rows = (len(self.archive) + 1) // 2
        c.configure(scrollregion=(0, 0, W, 8 + rows * cell)); self._acell = cell

    def _arch_hit(self, e):
        x, y = e.x, self.ac.canvasy(e.y); k = int((y - 4) // self._acell) * 2 + int((x - 4) // self._acell)
        return k if 0 <= k < len(self.archive) and x >= 4 else None

    def _arch_click(self, e):
        k = self._arch_hit(e)
        if k is None: return
        sc = self.scene
        if self._place(k, replace_sel=(sc["layout"] != "free" and self.sel is not None)):
            self.changed(); self.say("%s added to scene %d." % (self.archive[k]["name"], self.cur + 1), self.ui.GREEN)

    def _arch_right(self, e):
        k = self._arch_hit(e)
        if k is None: return
        m = tk.Menu(self.app, tearoff=0); m.add_command(label="Remove from ARCHIVE (and from all scenes)", command=lambda: self._arch_remove(k))
        m.tk_popup(e.x_root, e.y_root)

    def _arch_remove(self, r):
        del self.archive[r]
        for sc in self.scenes:
            sc["slots"] = [None if a == r else (a - 1 if a is not None and a > r else a) for a in sc["slots"]]
            sc["items"] = [dict(it, aid=it["aid"] - 1 if it["aid"] > r else it["aid"]) for it in sc["items"] if it["aid"] != r]
        self._tiles.clear(); self._thumbs.clear(); self.sel = None; self.changed()

    def _wheel_any(self, e):
        if self.app.tab != self.TAB: return
        w = self.app.winfo_containing(e.x_root, e.y_root)
        if w is self.sc or w is self.ac:
            w.yview_scroll(-1 if e.delta > 0 else 1, "units")
        elif w is self.cv and self.scene["layout"] == "free" and self.sel is not None and self.sel < len(self.scene["items"]):
            it = self.scene["items"][self.sel]; it["w"] = max(24.0, min(BW * 4.0, it["w"] * (1.06 if e.delta > 0 else 1 / 1.06))); self.changed(thumbs=False)
            self._sched_thumbs()

    def _sched_thumbs(self):
        self.after(300, lambda: (self._thumbs.pop(id(self.scene), None), self._draw_scenes()))

    # ------------------------------------------------------------------ board mouse
    def _to_board(self, e):
        ox, oy, s = self._geom[:3]
        return (e.x - ox) / s, (e.y - oy) / s

    def _hit_slot(self, e):
        bx, by = self._to_board(e)
        for i, c in enumerate(grid_cells(len(self.scene["slots"]))):
            if c[0] <= bx <= c[2] and c[1] <= by <= c[3]: return i
        return None

    def _hit_item(self, e):
        for i in range(len(self.scene["items"]) - 1, -1, -1):
            x0, y0, x1, y1 = self._item_box(self.scene["items"][i])
            if x0 <= e.x <= x1 and y0 <= e.y <= y1: return i
        return None

    def _press(self, e):
        sc = self.scene; self.cv.focus_set(); self.drag = None
        if sc["layout"] == "free":
            if self.sel is not None and self.sel < len(sc["items"]):
                it = sc["items"][self.sel]; x0, y0, x1, y1 = self._item_box(it)
                for hx, hy, sx, sy in ((x0, y0, -1, -1), (x1, y0, 1, -1), (x0, y1, -1, 1), (x1, y1, 1, 1)):
                    if abs(e.x - hx) <= 9 and abs(e.y - hy) <= 9:
                        iw, ih = self.archive[it["aid"]]["full"].size; h = it["w"] * ih / float(iw)
                        self.drag = ("size", sx, sy, it["x"] - sx * it["w"] / 2.0, it["y"] - sy * h / 2.0, iw / float(ih)); return
            i = self._hit_item(e)
            if i is None:
                self.sel = None; self.sync(); self.redraw()
                if not sc["items"]: self.add_images()
                return
            it = sc["items"].pop(i); sc["items"].append(it); self.sel = len(sc["items"]) - 1
            bx, by = self._to_board(e); self.drag = ("move", bx - it["x"], by - it["y"]); self.sync(); self.redraw()
        else:
            i = self._hit_slot(e); self.sel = i; self.sync(); self.redraw()
            if i is not None:
                if sc["slots"][i] is None and not self.archive: self.add_images(); return
                self.drag = ("slot", i)

    def _motion(self, e):
        d = self.drag
        if not d: return
        sc = self.scene
        if d[0] == "move":
            it = sc["items"][self.sel]; bx, by = self._to_board(e); it["x"], it["y"] = bx - d[1], by - d[2]
        elif d[0] == "size":
            it = sc["items"][self.sel]; _, sx, sy, ax, ay, asp = d; bx, by = self._to_board(e)
            w = max(24.0, min(BW * 4.0, abs(bx - ax), abs(by - ay) * asp)); h = w / asp
            it["w"] = w; it["x"] = ax + sx * w / 2.0; it["y"] = ay + sy * h / 2.0
        else:
            return
        self.redraw()

    def _release(self, e):
        d = self.drag; self.drag = None
        if not d: return
        if d[0] == "slot":
            j = self._hit_slot(e); sl = self.scene["slots"]
            if j is not None and j != d[1]:
                sl[d[1]], sl[j] = sl[j], sl[d[1]]; self.sel = j; self.changed(); return
            return
        self.changed()

    def _right(self, e):
        sc = self.scene; m = tk.Menu(self.app, tearoff=0)
        if sc["layout"] == "free":
            i = self._hit_item(e)
            if i is None: return
            self.sel = i; self.redraw()
            m.add_command(label="Bring to front", command=self.to_front); m.add_command(label="Delete image", command=self.delete_sel)
        else:
            i = self._hit_slot(e)
            if i is None: return
            self.sel = i; self.redraw()
            m.add_command(label="Remove slot" if sc["layout"] == "auto" else "Clear slot", command=self.delete_sel)
        m.tk_popup(e.x_root, e.y_root)

    def _hover(self, e):
        c = "arrow"
        if self.scene["layout"] == "free":
            if self._hit_item(e) is not None: c = "fleur"
        elif self._hit_slot(e) is not None: c = "hand2"
        self.cv.configure(cursor=c)

    # ------------------------------------------------------------------ export
    def _stamp(self):
        return time.strftime("%Y-%m-%d %H-%M-%S")

    def download(self):
        sc = self.scene
        if not self._count_images(sc):
            messagebox.showinfo(self.ui.APP, "Add some images to this scene first.", parent=self.app); return
        out = os.path.join(self.ui.downloads_dir(), "%s %s%s.png" % (self.NAME, self._stamp(), " scene %d" % (self.cur + 1) if len(self.scenes) > 1 else ""))
        try:
            self.render(sc, BW, BH, final=True).save(out, "PNG")
        except Exception as ex:
            self.say("Export failed: %s" % ex, self.ui.RED2); messagebox.showerror(self.ui.APP, "Couldn't save the PNG:\n%s" % ex, parent=self.app); return
        self.say("Saved: " + out, self.ui.GREEN); self._offer(out)

    def download_all(self):
        full = [(i, s) for i, s in enumerate(self.scenes) if self._count_images(s)]
        if not full:
            messagebox.showinfo(self.ui.APP, "Add some images first.", parent=self.app); return
        folder = os.path.join(self.ui.downloads_dir(), "%s %s" % (self.NAME, self._stamp()))
        try:
            os.makedirs(folder, exist_ok=True); pages = []
            for i, s in full:
                im = self.render(s, BW, BH, final=True); im.save(os.path.join(folder, "Scene %d.png" % (i + 1)), "PNG"); pages.append(im)
            pdf = os.path.join(folder, "%s.pdf" % self.NAME)
            pages[0].save(pdf, "PDF", save_all=True, append_images=pages[1:], resolution=100.0)
        except Exception as ex:
            self.say("Export failed: %s" % ex, self.ui.RED2); messagebox.showerror(self.ui.APP, "Couldn't save the scenes:\n%s" % ex, parent=self.app); return
        self.say("Saved %d scene%s (PNG each + one PDF) in: %s" % (len(full), "" if len(full) == 1 else "s", folder), self.ui.GREEN); self._offer(folder, True)

    def _offer(self, path, folder=False):
        if messagebox.askyesno(self.ui.APP, "Saved to:\n\n%s\n\nShow it in its folder?" % path, parent=self.app):
            import subprocess, webbrowser
            if os.name == "nt":
                subprocess.Popen('explorer "%s"' % path if folder else 'explorer /select,"%s"' % path)
            else:
                webbrowser.open("file://" + (path if folder else os.path.dirname(path)))

    # ------------------------------------------------------------------ project save / open
    def save_project(self):
        if not self.archive:
            messagebox.showinfo(self.ui.APP, "Add some images first.", parent=self.app); return
        p = filedialog.asksaveasfilename(parent=self.app, title="Save project", initialdir=self.ui.downloads_dir(), defaultextension=self.EXT,
                                         initialfile=self.NAME.replace("\u2122", "").strip(), filetypes=[("%s project" % self.NAME, "*" + self.EXT)])
        if not p: return
        try:
            with zipfile.ZipFile(p, "w", zipfile.ZIP_STORED) as z:
                meta = {"version": 1, "cur": self.cur, "scenes": self.scenes, "archive": [{"name": a["name"], "file": "img%d.png" % i} for i, a in enumerate(self.archive)]}
                z.writestr("project.json", json.dumps(meta))
                for i, a in enumerate(self.archive):
                    b = io.BytesIO(); a["full"].save(b, "PNG"); z.writestr("img%d.png" % i, b.getvalue())
        except Exception as ex:
            messagebox.showerror(self.ui.APP, "Couldn't save the project:\n%s" % ex, parent=self.app); return
        self.say("Project saved: " + p, self.ui.GREEN)

    def open_project(self, path=None):
        p = path or filedialog.askopenfilename(parent=self.app, title="Open project", initialdir=self.ui.downloads_dir(), filetypes=[("%s project" % self.NAME, "*" + self.EXT)])
        if not p: return
        try:
            with zipfile.ZipFile(p) as z:
                meta = json.loads(z.read("project.json").decode("utf-8")); arch = []
                for a in meta["archive"]:
                    im = Image.open(io.BytesIO(z.read(a["file"]))).convert("RGBA"); prev = im.copy(); prev.thumbnail((1000, 1000), Image.BILINEAR)
                    arch.append({"name": a["name"], "path": None, "full": im, "prev": prev})
            scenes = meta["scenes"] or [new_scene()]
        except Exception as ex:
            messagebox.showerror(self.ui.APP, "Couldn't open that project:\n%s" % ex, parent=self.app); return
        self.archive, self.scenes, self.cur, self.sel = arch, scenes, min(int(meta.get("cur", 0)), len(scenes) - 1), None
        self._tiles.clear(); self._thumbs.clear(); self.changed(); self.say("Project opened.", self.ui.GREEN)

    # ------------------------------------------------------------------ app hooks
    def enter(self):
        self.after(50, self.changed)

    def leave(self):
        self.stop_voice()

    def escape(self):
        self.sel = None; self.sync(); self.redraw()

    def close(self):
        self.stop_voice(); return True


class AgeOfChicsPanel(EmbladePanel):
    """AGE OF CHICS™ - the same scene board as Emblade Starheart Studio™, with its own separate scenes, ARCHIVE and projects."""
    TAB = "chics"
    NAME = "AGE OF CHICS™"
    EXT = ".ageofchics"
    LOGO = None
