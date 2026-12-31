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
# The "(natural)" voices are Microsoft's conversational/expressive neural voices (service tags: Conversation, Expressive/Warm);
# Aria, Guy and the other older voices are tagged News/Novel, which is why they read like a newsreader.
VOICES = [
    ("English (US) \u2013 Ava, female (natural)", "edge:en-US-AvaMultilingualNeural", "en-US"),
    ("English (US) \u2013 Andrew, male (natural)", "edge:en-US-AndrewMultilingualNeural", "en-US"),
    ("English (US) \u2013 Emma, female (natural)", "edge:en-US-EmmaMultilingualNeural", "en-US"),
    ("English (US) \u2013 Brian, male (natural)", "edge:en-US-BrianMultilingualNeural", "en-US"),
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
RATE_EN, RATE_OTHER = "-6%", "-4%"     # a touch slower than the service default, which reads quickly
PAUSE_SENTENCE, PAUSE_CLAUSE = 0.42, 0.20
CACHE_VER = "v2"
info = {"fallback": False, "voice": "", "reason": "", "note": ""}   # filled by synth(); the UI shows the note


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


def _split(text):
    """Split narration into (chunk, pause_after_seconds). Sentences always; long sentences also at commas.
    Each chunk is spoken separately, then joined with a short silence, so the delivery breathes like a person."""
    cjk = bool(re.search(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]", text))
    sents = [x.strip() for x in re.split(r"(?<=[.!?\u2026])\s+|(?<=[\u3002\uff01\uff1f])", text) if x.strip()]
    limit, minlen = (40, 8) if cjk else (90, 20)
    out = []
    for sn in sents:
        parts = [sn]
        if len(sn) > limit:
            cl = [x for x in re.split(r"(?<=[,;:\u3001\uff0c\uff1b\uff1a])\s*", sn) if x.strip()]
            parts = []; cur = ""
            for c in cl:
                cur += c if not cur or cjk else " " + c
                if len(cur) >= minlen:
                    parts.append(cur); cur = ""
            if cur:
                if parts and len(cur) < minlen: parts[-1] += ("" if cjk else " ") + cur
                else: parts.append(cur)
        for i, pt in enumerate(parts):
            out.append((pt.strip(), PAUSE_SENTENCE if i == len(parts) - 1 else PAUSE_CLAUSE))
    out = [(t, p) for t, p in out if re.search(r"\w", t)]
    if out: out[-1] = (out[-1][0], 0.0)
    return out or [(text, 0.0)]


def _is_net_error(msg):
    return bool(re.search(r"getaddrinfo|Cannot connect|ClientConnector|Name or service|Network is unreachable|timed out|Timeout|"
                          r"TimeoutError|Connection (reset|refused|aborted)|SSL|certificate|WinError 10|11001|socket", msg, re.I))


def _edge_bytes(chunks, voice, rate):
    """Fetch every chunk from the online neural voice (3 tries each, short back-off). Returns [mp3 bytes]. Raises with a clear reason."""
    import asyncio, edge_tts

    async def one(text):
        last = None
        for attempt in range(3):
            try:
                async def go():
                    buf = bytearray()
                    async for m in edge_tts.Communicate(text, voice, rate=rate, connect_timeout=12, receive_timeout=45).stream():
                        if m["type"] == "audio": buf += m["data"]
                    return bytes(buf)
                data = await asyncio.wait_for(go(), 70)
                if len(data) < 300: raise RuntimeError("the voice service sent no audio")
                return data
            except Exception as e:
                last = e; await asyncio.sleep(0.8 * (attempt + 1))
        raise RuntimeError("%s: %s" % (type(last).__name__, last))

    async def run():
        sem = asyncio.Semaphore(3)
        async def lim(t):
            async with sem: return await one(t)
        return await asyncio.gather(*[lim(t) for t in chunks])
    return asyncio.run(run())


def _trim(x, sr, pad=0.03, thr=220):
    import numpy as np
    idx = np.where(np.abs(x) > thr)[0]
    if len(idx) == 0: return x
    a = max(0, idx[0] - int(sr * pad)); b = min(len(x), idx[-1] + int(sr * pad)); return x[a:b]


def speed_pct(base, speed):
    """1.6.6: Speed slider of REX BOARD / EX STUDIO (-5 .. +5, 0 = the natural pace) -> edge-tts rate string.
    Each step is 4 %, and the result never goes above +12 % so the voice never sounds rushed."""
    try: speed = float(speed or 0)
    except Exception: speed = 0.0
    pct = int(round(int(base.rstrip("%")) + speed * 4))
    pct = max(-45, min(12, pct))
    return "%+d%%" % pct


def _edge_wav(text, voice, wav, speed=0):
    """Natural delivery: chunk at sentences/commas, slightly slower rate, trimmed + joined with human-length pauses."""
    import numpy as np
    parts = _split(text); rate = RATE_EN if voice.startswith("en-") else RATE_OTHER
    if speed: rate = speed_pct(rate, speed)
    datas = _edge_bytes([t for t, _ in parts], voice, rate)
    segs = []; tmpd = tempfile.mkdtemp(prefix="emblade_edge_")
    try:
        for i, ((_, pause), data) in enumerate(zip(parts, datas)):
            mp3 = os.path.join(tmpd, "c%d.mp3" % i); w = os.path.join(tmpd, "c%d.wav" % i)
            with open(mp3, "wb") as f: f.write(data)
            _to_wav(mp3, w)
            with wave.open(w, "rb") as r: x = np.frombuffer(r.readframes(r.getnframes()), dtype=np.int16).astype(np.float32)
            x = _trim(x, TTS_RATE); n = int(TTS_RATE * 0.008)
            if len(x) > 2 * n:
                x[:n] *= np.linspace(0, 1, n); x[-n:] *= np.linspace(1, 0, n)
            segs.append(x)
            if pause > 0: segs.append(np.zeros(int(TTS_RATE * pause), dtype=np.float32))
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)
    y = np.clip(np.concatenate(segs), -32768, 32767).astype(np.int16)
    with wave.open(wav, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(TTS_RATE); w.writeframes(y.tobytes())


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


def _gender(key):
    for lab, k, _ in VOICES:
        if k == key:
            return "male" if re.search(r"\bmale\b|male\)", lab) and "female" not in lab else "female"
    return "female"


def pick_windows_voice(names, key):
    """Best installed English voice: 'Natural'/'Online' (newest) first, then voices of the chosen gender, older robotic ones last."""
    def score(n):
        if re.search(r"natural", n, re.I): g = 0
        elif re.search(r"online|neural|aria|jenny|guy|ava|andrew|emma|brian", n, re.I): g = 1
        else: g = 2
        male = bool(re.search(r"david|mark|george|james|richard|guy|ryan|andrew|brian|eric|christopher", n, re.I))
        fem = bool(re.search(r"zira|hazel|susan|catherine|aria|jenny|ava|emma|sonia|michelle", n, re.I))
        match = 0 if (male and _gender(key) == "male") or (fem and _gender(key) == "female") else 1
        old = 1 if re.search(r"david|mark|george|james|richard", n, re.I) else 0
        eng = 0 if re.search(r"english|en-|david|zira|mark|hazel|george|susan|james|richard|catherine|aria|jenny|guy|ava|andrew|emma|brian|sonia", n, re.I) else 1
        return (eng, g, match, old)
    c = sorted(names, key=score)
    return c[0] if c and score(c[0])[0] == 0 else None


def _reason_text(err):
    msg = str(err)
    if _is_net_error(msg): return "no internet connection, or the online voice service can't be reached"
    return "the online voice service gave an error (%s)" % msg[:120]


def synth(text, key, speed=0):
    """Return (wav_path, seconds, engine). Online neural voice first (3 tries per chunk); only if that fails, an installed
    Windows voice. The offline fallback is cached separately, so a later call with internet still gets the natural voice.
    `info` says whether the fallback was used, and why."""
    text = clean(text)
    info.update(fallback=False, voice="", reason="", note="")
    if not text:
        return None, 0.0, ""
    stag = "" if not speed else "|speed=%s" % speed
    h = lambda tag: os.path.join(cache_dir(), hashlib.sha1(("%s|%s|%s|%s%s" % (CACHE_VER, tag, key, text, stag)).encode("utf-8")).hexdigest()[:20] + ".wav")
    out_edge, out_win = h("edge"), h("win")
    if key.startswith("edge:") and os.path.isfile(out_edge) and os.path.getsize(out_edge) > 200:
        return out_edge, wav_seconds(out_edge), "cache"
    errs = []; reason = ""
    if key.startswith("edge:"):
        try:
            _edge_wav(text, key[5:], out_edge, speed)
            return out_edge, wav_seconds(out_edge), key
        except Exception as e:
            reason = _reason_text(e); errs.append("online voice: %s" % e)
            try: os.remove(out_edge)
            except Exception: pass
    elif os.path.isfile(out_win) and os.path.getsize(out_win) > 200:
        return out_win, wav_seconds(out_win), "windows-cache"
    raw = out_win + ".sapi.wav"; used = ""
    srate = int(round(float(speed or 0) * 2))
    try:
        if key.startswith("win:"):
            used = key[4:]; tts.synthesize(text, raw, voice=used, rate=srate)
        else:
            cul = culture_of(key)
            if cul.startswith("en"):
                used = pick_windows_voice(installed_voices(), key) or ""
                tts.synthesize(text, raw, voice=used or None, rate=srate)
            else:
                _sapi_culture(text, cul, raw); used = "Windows %s voice" % cul
        _to_wav(raw, out_win)
    except Exception as e:
        errs.append("Windows voice: %s" % e)
        raise RuntimeError("; ".join(errs))
    finally:
        try: os.remove(raw)
        except Exception: pass
    if key.startswith("edge:"):
        info.update(fallback=True, voice=used or "default Windows voice", reason=reason,
                    note=NOTICE % (reason, used or "default Windows voice"))
    return out_win, wav_seconds(out_win), "windows"


NOTICE = ("Offline voice in use: the natural online voice couldn't be reached (%s). Narrating with the Windows voice \u201c%s\u201d instead. "
          "Connect to the internet for the natural voice.")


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
            if info["fallback"]:
                warns.append("Scene %d: used the offline Windows voice \u201c%s\u201d because %s." % (i + 1, info["voice"], info["reason"]))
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


# ---------------------------------------------------------------- 1.6.6: natural voices for REX BOARD and EX STUDIO lip sync
WIN_PREFIX = "Windows voice (offline) \u2013 "


def board_voice_labels(windows_names=()):
    """Voice picker for REX BOARD / EX STUDIO: the natural neural voices first, then every other neural voice
    (English, Korean, Japanese female + male), then the installed offline Windows voices."""
    labels = [lab for lab, _, _ in VOICES]
    labels += [WIN_PREFIX + n for n in (windows_names or []) if WIN_PREFIX + n not in labels]
    return labels


def board_voice_key(label):
    label = label or ""
    for lab, k, _ in VOICES:
        if lab == label:
            return k
    if label.startswith(WIN_PREFIX):
        return "win:" + label[len(WIN_PREFIX):]
    return DEFAULT_VOICE


def board_synth(text, label, wav_path, speed=0):
    """Speak `text` with the picked voice into wav_path (16-bit PCM WAV) using the Emblade Starheart Studio engine:
    Microsoft neural voice online (sentence/clause chunking, human pauses, calm pace), installed Windows voice only
    when offline or when an offline Windows voice was picked. Returns dict(engine, fallback, note, seconds)."""
    key = board_voice_key(label)
    src, sec, eng = synth(text, key, speed)
    if not src:
        raise ValueError("Type something to say first.")
    if os.path.abspath(src) != os.path.abspath(wav_path):
        shutil.copyfile(src, wav_path)
    fb = bool(info.get("fallback"))
    note = info.get("note", "") if fb else ""
    return {"engine": eng, "fallback": fb, "note": note, "seconds": sec, "key": key,
            "natural": str(eng) != "windows" and not str(eng).startswith("windows")}
