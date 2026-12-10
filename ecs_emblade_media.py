"""Narration (TTS) + MP4 export for Emblade Starheart Studio(tm). Ported from EPISODIA's pipeline (voices, per-scene narration,
narration track, crossfaded scene video streamed into ffmpeg). No lip sync. (c)2026 EX Inc./HYPERION DIGITAL (c)2026"""
import hashlib, os, re, shutil, subprocess, tempfile, threading, wave
from PIL import Image
import ecs_core as core
import ecs_tts as tts

NO_WINDOW = 0x08000000 if os.name == "nt" else 0
TTS_RATE = 48000
TTS_LEAD, TTS_TAIL = 0.30, 0.45     # silence before the line starts / breathing room after it (same as EPISODIA)
XFADE_SECS = 0.55
SCENE_SECS = 4.0                    # scene length when it has no narration
FPS = 24
OUT_W, OUT_H = 1280, 720
ZOOM_END = 1.06                     # slow push-in on each scene (EPISODIA uses 1.12 on single pictures)

# (label, key, culture). Edge neural voices need internet; every one falls back to an installed Windows voice, offline.
VOICES = [
    ("English (US) \u2013 Aria, female", "edge:en-US-AriaNeural", "en-US"),
    ("English (US) \u2013 Guy, male", "edge:en-US-GuyNeural", "en-US"),
    ("English (US) \u2013 Jenny, female", "edge:en-US-JennyNeural", "en-US"),
    ("English (UK) \u2013 Sonia, female", "edge:en-GB-SoniaNeural", "en-GB"),
    ("English (UK) \u2013 Ryan, male", "edge:en-GB-RyanNeural", "en-GB"),
    ("\ud55c\uad6d\uc5b4 (Korean) \u2013 SunHi", "edge:ko-KR-SunHiNeural", "ko-KR"),
    ("\u65e5\u672c\u8a9e (Japanese) \u2013 Nanami", "edge:ja-JP-NanamiNeural", "ja-JP"),
    ("Japanese \u2013 Keita (male)", "edge:ja-JP-KeitaNeural", "ja-JP"),
]
DEFAULT_VOICE = VOICES[0][1]


def clean(text):
    return re.sub(r"\s+", " ", (text or "").replace("\u200b", "")).strip()


def culture_of(key):
    for _, k, c in VOICES:
        if k == key:
            return c
    return "en-US"


def cache_dir():
    d = os.path.join(tempfile.gettempdir(), "EmbladeStarheartStudio_tts"); os.makedirs(d, exist_ok=True); return d


def wav_seconds(path):
    with wave.open(path, "rb") as w:
        return w.getnframes() / float(w.getframerate() or 1)


def _to_wav(src, dst):
    cmd = [core.ffmpeg_exe(), "-y", "-loglevel", "error", "-i", src, "-ac", "1", "-ar", str(TTS_RATE), "-c:a", "pcm_s16le", dst]
    p = subprocess.run(cmd, capture_output=True, creationflags=NO_WINDOW, timeout=120)
    if p.returncode != 0 or not os.path.isfile(dst) or os.path.getsize(dst) < 200:
        raise RuntimeError(p.stderr.decode("utf-8", "replace")[-200:] or "wav convert failed")


def _edge(text, voice, mp3):
    import asyncio, edge_tts

    async def go():
        await edge_tts.Communicate(text, voice).save(mp3)
    asyncio.run(go())
    if not os.path.isfile(mp3) or os.path.getsize(mp3) < 200:
        raise RuntimeError("edge-tts returned no audio")


def _sapi_culture(text, culture, wav):
    """Offline Windows voice for a language (Korean/Japanese/other), via System.Speech. Same idea as EPISODIA."""
    if os.name != "nt":
        raise RuntimeError("Windows voice not available")
    txt = wav + ".txt"
    with open(txt, "w", encoding="utf-8-sig") as f:
        f.write(text)
    ps = ("Add-Type -AssemblyName System.Speech;$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;$c='%s';"
          "$v=$s.GetInstalledVoices()|?{$_.Enabled -and $_.VoiceInfo.Culture.Name -eq $c}|select -First 1;"
          "if(-not $v){$v=$s.GetInstalledVoices()|?{$_.Enabled -and $_.VoiceInfo.Culture.Name.StartsWith($c.Substring(0,2))}|select -First 1};"
          "if(-not $v){[Console]::Error.WriteLine('no installed voice for '+$c);exit 3};$s.SelectVoice($v.VoiceInfo.Name);"
          "$t=[IO.File]::ReadAllText('%s',[Text.Encoding]::UTF8);$s.SetOutputToWaveFile('%s');$s.Speak($t);$s.Dispose()"
          ) % (culture, txt.replace("'", "''"), wav.replace("'", "''"))
    try:
        tts._ps(ps, 180)
    finally:
        try: os.remove(txt)
        except Exception: pass
    if not os.path.isfile(wav) or os.path.getsize(wav) < 200:
        raise RuntimeError("Windows voice failed")


def installed_voices():
    try:
        return tts.list_voices()
    except Exception:
        return []


def synth(text, key):
    """Return (wav_path, seconds, engine). Online neural voice first, then an installed Windows voice (works offline)."""
    text = clean(text)
    if not text:
        return None, 0.0, ""
    out = os.path.join(cache_dir(), hashlib.sha1(("v1|%s|%s" % (key, text)).encode("utf-8")).hexdigest()[:20] + ".wav")
    if os.path.isfile(out) and os.path.getsize(out) > 200:
        return out, wav_seconds(out), "cache"
    errs = []; engine = ""
    if key.startswith("edge:"):
        mp3 = out + ".mp3"
        try:
            _edge(text, key[5:], mp3); _to_wav(mp3, out); engine = key
        except Exception as e:
            errs.append("online voice: %s" % e)
        finally:
            try: os.remove(mp3)
            except Exception: pass
    if not engine:
        raw = out + ".sapi.wav"
        try:
            if key.startswith("win:"):
                tts.synthesize(text, raw, voice=key[4:])
            else:
                cul = culture_of(key)
                if cul.startswith("en"):
                    names = installed_voices(); pick = next((n for n in names if re.search(r"english|david|zira|mark|hazel|george|susan|james|richard|catherine", n, re.I)), None)
                    tts.synthesize(text, raw, voice=pick)
                else:
                    _sapi_culture(text, cul, raw)
            _to_wav(raw, out); engine = "windows"
        except Exception as e:
            errs.append("Windows voice: %s" % e)
        finally:
            try: os.remove(raw)
            except Exception: pass
    if not engine:
        raise RuntimeError("; ".join(errs))
    return out, wav_seconds(out), engine


def scene_seconds(speech):
    if speech <= 0:
        return SCENE_SECS
    return max(SCENE_SECS, TTS_LEAD + speech + TTS_TAIL + XFADE_SECS)


def build_narration(segments, total, out_wav):
    n = int(round(total * TTS_RATE)); buf = bytearray(n * 2)
    for start, path in segments:
        with wave.open(path, "rb") as w:
            data = w.readframes(w.getnframes())
        off = int(round(start * TTS_RATE)) * 2; end = min(len(buf), off + len(data))
        if end > off:
            buf[off:end] = data[:end - off]
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(TTS_RATE); w.writeframes(bytes(buf))


def _zoomed(im, z):
    if z <= 1.0001:
        return im
    w, h = im.size; cw, ch = w / z, h / z; x0, y0 = (w - cw) / 2.0, (h - ch) / 2.0
    return im.resize((w, h), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))


def export_video(items, out_path, progress=None, status=None):
    """items: [(PIL RGB image, narration text, voice key)] in scene order. Returns warnings. Raises on failure.
    Each scene lasts as long as its narration (min 4 s, or 4 s with no narration); scenes crossfade like EPISODIA."""
    warns = []; wavs = []; durs = []
    for i, (im, text, key) in enumerate(items):
        text = clean(text)
        if not text:
            wavs.append(None); durs.append(SCENE_SECS); continue
        if status: status("Making the voice for scene %d of %d\u2026" % (i + 1, len(items)))
        try:
            w, sec, _ = synth(text, key)
            wavs.append(w); durs.append(scene_seconds(sec))
        except Exception as e:
            wavs.append(None); durs.append(SCENE_SECS); warns.append("Scene %d: couldn't make the voice (%s)" % (i + 1, str(e)[:160]))
    base = [im.convert("RGB").resize((OUT_W, OUT_H), Image.LANCZOS) for im, _, _ in items]
    starts = []; t = 0.0
    for d in durs:
        starts.append(t); t += d
    nframes = max(1, int(t * FPS)); total = nframes / float(FPS)
    segs = [(starts[i] + TTS_LEAD, w) for i, w in enumerate(wavs) if w]
    tmpd = tempfile.mkdtemp(prefix="emblade_vid_"); narration = None
    cmd = [core.ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (OUT_W, OUT_H), "-r", str(FPS), "-i", "-"]
    if segs:
        narration = os.path.join(tmpd, "narration.wav"); build_narration(segs, total, narration)
        cmd += ["-i", narration, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "160k", "-ar", str(TTS_RATE), "-shortest"]
    else:
        cmd += ["-an"]; warns.append("None of the scenes has narration, so the video has no sound.")
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "fast", "-crf", "20", "-movflags", "+faststart", out_path]
    if status: status("Rendering the video\u2026")
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NO_WINDOW)
    errbuf = []
    th = threading.Thread(target=lambda: errbuf.append(proc.stderr.read()), daemon=True); th.start()
    n = len(items)
    try:
        for f in range(nframes):
            t = f / float(FPS); idx = n - 1
            for i in range(n):
                if t < starts[i] + durs[i]:
                    idx = i; break
            span = durs[idx]; local = t - starts[idx]
            fr = _zoomed(base[idx], 1.0 + (ZOOM_END - 1.0) * min(1.0, local / span))
            if idx + 1 < n and local >= span - XFADE_SECS:
                fr = Image.blend(fr, base[idx + 1], max(0.0, min(1.0, (local - (span - XFADE_SECS)) / XFADE_SECS)))
            proc.stdin.write(fr.tobytes())
            if progress and (f % 4 == 0 or f == nframes - 1):
                progress((f + 1) / float(nframes))
        proc.stdin.close(); rc = proc.wait(timeout=300); th.join(5)
    except Exception as e:
        try: proc.kill()
        except Exception: pass
        raise RuntimeError(str(e))
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)
    if rc != 0 or not os.path.isfile(out_path) or os.path.getsize(out_path) < 1000:
        raise RuntimeError("Video export failed: " + ((errbuf[0].decode("utf-8", "replace")[-400:]) if errbuf else "unknown"))
    return warns
