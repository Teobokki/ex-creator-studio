# EX CREATOR STUDIO

One board. Any character or art. Type what it should say: EX CREATOR STUDIO speaks it with an offline Windows voice and lip-syncs the character's mouth to it. Then download the result as an MP4.

![EX CREATOR STUDIO](docs/screenshot_character.png)

![REX BOARD](docs/screenshot_rex_board.png)

The **REX BOARD** shows one character or piece of art. It is the screen the app opens on, and it starts empty.

## Features
- **Upload** a character or any art (png, jpg, jpeg, webp, gif, bmp). The picker opens in your Downloads folder. The board stays empty until you upload something.
- **Auto character detection.** A face landmark model (OpenCV YuNet) finds the two mouth corners on photos, 3D renders and painted faces. Anime/cartoon faces use an anime face detector plus a mouth search, and drawn faces (stickmen, emoji, simple cartoons) are found from their eyes and mouth line. If no face is found, the image is shown as art with no lip sync.
- **Move the mouth spot.** Hover the picture to see the small red mouth spot. Drag it to move it and drag its corner to resize it to the lips. The spot is remembered for that picture, on the board and in EX STUDIO. **Auto-detect** goes back to automatic.
- **Set mouth.** Click the mouth, or drag a box around it, so any character can talk. Right-click marks the image as art, and Esc finishes.
- **Speak.** Natural Microsoft neural voices (Ava by default) speak the text, with a speed setting; the installed Windows voices are kept as the offline fallback. The voice plays while the mouth moves in sync.
- **Bin.** Clears the board: image, text, and the generated audio and video.
- **Download.** Renders the lip-sync animation and the voice into an H.264/AAC MP4. It saves to `Downloads\EX CREATOR STUDIO <date time>.mp4`.
- **Check for updates.** Reads `latest.json` from this repo and installs newer versions.

## New in 1.6.6

Natural voices everywhere. The **REX BOARD** and **EX STUDIO** lip-sync voices now use the same Microsoft neural voices as Emblade Starheart Studio™ instead of the robotic offline Windows voices.

- The Voice picker lists the natural voices first: English (US) Ava (natural, default), Andrew (natural), Emma (natural), Brian (natural), then Aria, Guy, Jenny, English (UK) Sonia and Ryan, Korean SunHi, Japanese Nanami and Japanese Keita (male), then your installed offline Windows voices.
- Natural pacing: sentences and clauses are spoken separately and joined with short human pauses, at a calm pace. The Speed slider still works; at 0 the voice keeps its natural pace, and it never goes faster than +12 %.
- Lip sync and MP4 download (REX BOARD, and EX STUDIO recordings with speech lines) use the new natural audio.
- Needs internet. If the natural voice can't be reached, the installed Windows voice is used and a notice says so. Picking a "Windows voice (offline)" entry uses that Windows voice directly.
- Emblade Starheart Studio™ and AGE OF CHICS™ narration is unchanged (already natural).
- Delivered as a delta update: only the changed files are replaced in the installed app.

## New in 1.6.5

New tab **AGE OF CHICS™**, right next to **Emblade Starheart Studio™**. It is the same scene-based image board: PDF-style scenes (ADD SCENE, Copy, Delete, move up/down), Add image from your Downloads folder (plus drag-and-drop and Ctrl+V), FREE / AUTO COLLAGE / ARCHIVE layouts with the image-count picker, per-scene narration with the same voices, PNG / All scenes (PNG + PDF) export, Save/Open project and DOWNLOAD VIDEO (MP4). It has its own separate scenes and ARCHIVE, and saves its projects as `.ageofchics` files (Emblade Starheart Studio™ keeps `.emblade`). The header shows the text **AGE OF CHICS™**. It starts empty; no images are pre-added. Nothing else changed.

## New in 1.6.4

Remote control of **EX SCREEN RECORDER 2026** for the HYPERION DIGITAL EX in-game overlay:

- `"EX CREATOR STUDIO.exe" --record-start [--out <folder>]` starts recording the full desktop (with system sound, as the recorder does). If EX CREATOR STUDIO isn't running, it opens minimised on the recorder and starts. If it is already running, the command goes to that instance and no second window opens. `--out` saves the MP4 in that folder instead of Videos/Downloads.
- `"EX CREATOR STUDIO.exe" --record-stop` stops and saves, the same way (forwarded if the app is already running).
- Status file `%LOCALAPPDATA%\EX CREATOR STUDIO\recorder_status.json`: `{"recording": bool, "started_at": "<ISO-8601 UTC>" or null, "file": "<path>" or null, "version": "1.6.4"}`. It is updated when recording starts and stops, also from the recorder's own button and hotkeys, and set to `recording: false` when the app exits. After a stop, `file` is the saved MP4.

Nothing else changed.

## New in 1.6.0

### Emblade Starheart Studio™: a scene-based image board (no lip sync)

![Emblade Starheart Studio™](docs/screenshot_emblade_studio.png)

A new tab, **Emblade Starheart Studio™**, is an image board in the REX BOARD style with no lip sync, no voice and no mouth animation. It starts empty: nothing is added until you add images from your Downloads folder. REX BOARD and the other tabs work exactly as before.

- **Scenes, like PDF pages.** The SCENES strip on the left has **+ ADD SCENE**, Copy (duplicate), Delete and up/down reorder buttons, with a thumbnail for every scene. Step through them with the previous/next arrows. Each scene keeps its own images.
- **Add images** with **Add image** (opens in Downloads, pick several at once), by dragging files onto the board, or with Ctrl+V.
- **ARCHIVE.** The panel on the right holds every image you have added in the project, from any scene. Click one to use it in the current scene without uploading it again. Right-click an image to remove it from the project.
- **Layout per scene:**
  - **FREE:** move images, resize from a corner (or with the mouse wheel), Bring to front, Delete image.
  - **AUTO COLLAGE:** choose how many images to use (1 to 24 with **− / +**) and they fill the scene as a neat grid. Each scene prefers different images from the archive.
  - **ARCHIVE:** the same grid, but you choose. Click a slot, then click an image in the ARCHIVE. Drag one slot onto another to swap them.
- **Narration (TTS), no lip sync.** Every scene has its own narration text box and voice, ported from EPISODIA's voice system. The default is **English (US) Ava** (natural). Voices: English (US) Ava, Andrew, Emma and Brian (natural, conversational), Aria, Guy and Jenny; English (UK) Sonia and Ryan; Korean SunHi; Japanese Nanami and Keita (male). Narration is spoken a little slower than the voice default, with short pauses between sentences and clauses, and failed requests are retried 3 times. The natural voices need an internet connection. If the online voice can't be reached, the app uses an installed Windows voice (it prefers any "Natural" voice) and shows a notice saying why. **Play narration** (or Ctrl+Enter) previews it. **Use for all scenes** copies the voice to every scene. (`EX_CREATOR_STUDIO.exe --tts-selftest <folder>` writes a small diagnostic of the bundled online voice engine.)
- **DOWNLOAD VIDEO** renders all scenes, in order, into one MP4 with their narration. It uses EPISODIA's encoder settings: H.264 (yuv420p), 1280x720, 24 fps, AAC 48 kHz, faststart, so it uploads to YouTube. Each scene lasts as long as its narration (at least 4 s, and 4 s when it has none) with a slow push-in and a crossfade into the next scene. A progress bar shows the render, and a save dialog opens in Downloads.
- **Bin** clears the whole board. **Download** saves the current scene as a 1920x1080 PNG. **All scenes** saves a PNG per scene plus one multi-page PDF in a new folder in Downloads.
- **Save / Open** keep the whole project (scenes, layouts and images) in one `.emblade` file.
- The tab bar now sits on its own row so all six tabs fit.

## New in 1.5.5

- Lip sync now looks like the store presenter: both lips stay full and keep their shape, real photos get a natural rosy lip tone (no lipstick look), and the mouth opens to a soft dark-red gap with a hint of upper teeth, lighter low in the middle and tapering into the corners.
- Natural speech peaks (parted lips, not a yawn), closing between syllables, rounder for o/u and wider/flatter for e/i.
- The mouth interior keeps the photo's own grain; black-and-white photos stay black-and-white.
- Drawn, cartoon and stickman faces keep their drawn style with a softer, modest opening.
- Same in the REX BOARD preview, the EX STUDIO square and exported MP4s.

## New in 1.5.4
### One natural mouth, on the real lips
- When the character talks, the real upper lip now moves up and the real lower lip and jaw move down. Only the gap that opens between them is filled, with a dark, rounded mouth inside.
- No more second copy of the lips, flat pink slab or stretched smear on closed-mouth photos.
- The opening follows the lip line (flat, smiling or tilted) and tapers into the real mouth corners, never wider.
- Black-and-white pictures get a dark grey mouth inside.
- Anime faces with a drawn open mouth are found more reliably.
- The mouth still opens wide on each syllable and closes between syllables and on silence. This works on REX BOARD, the EX STUDIO square and the downloaded MP4.

## New in 1.5.3
### Bigger, clearer mouth movement
- The mouth opens wider when the character talks. Normal speech now reaches a big, clear opening on each syllable, where before the opening was smaller.
- It still closes between syllables and on silence, and the opening stays on the lips. This applies on REX BOARD, in the EX STUDIO character square and in the downloaded MP4.

## New in 1.5.2
### Lip sync stays on the lips for tilted heads
- The mouth no longer slides down onto the chin. The mouth now opens evenly around the line between the lips (upper lip up, jaw down), so a character whose mouth is already open opens it wider in place instead of growing a second mouth above it.
- More precise on small and tilted faces. Each face is straightened and enlarged, then its eyes and mouth corners are found again. The mouth snaps to the real gap between the lips, which sits lower than the corners on open mouths and on heads tilted forward.
- The animated mouth turns with the head. Strongly tilted anime, cartoon and drawn heads are also found. The mouth spot marker turns with the head too.

## New in 1.5.1
### Lip sync lands on the lips
- The mouth is now found from the real mouth corners of the face (YuNet landmarks) on photos and 3D or painted characters, so the animated mouth sits on the lips and is as wide as them.
- Anime/cartoon faces no longer pick an eye as the mouth, and drawn faces (stickmen, emoji, simple cartoons) now get lip sync automatically.
- A face cut off by the picture edge no longer puts the mouth outside the picture.
- Drag the small red mouth spot to correct it, and drag its corner to resize it. The spot is remembered for that picture on REX BOARD and in EX STUDIO, and the downloaded video uses it.

## New in 1.5.0
### REX ANIMATE - frame-by-frame 2D animation
Open the **REX ANIMATE** tab to turn stickman drawings into a video.
- **Canvas:** white by default. Presets are 1920×1080 (the default), 1080×1920 vertical and 1080×1080 square.
- **Timeline:** a strip of frames with thumbnails. You can add, duplicate, insert a blank, delete, copy and paste frames, and drag them to reorder. **Hold** shows one drawing for N frames: use the − / + buttons or double-click a frame.
- **Playback:** 6, 8, 12, 24 or 30 fps (12 is the default), with Play / Pause (P), Loop and *From here*. Step with the buttons or the **,** and **.** keys; Home and End jump to the first and last frame.
- **Layers:** each frame has up to 5 drawing layers with visibility, opacity, lock and reorder. Text layers don't count toward the 5. A shared **background** (a colour or an image) sits under every frame.
- **Tools:** brush and pen with **Smoothing** (a stabiliser), pencil, eraser and fill. The lasso can move, scale and rotate a selection. Line, rectangle and ellipse shapes, the eyedropper, zoom and pan work as in EX ART.
- **Colour wheel:** the same one as EX ART. It has an HSV wheel and square, brightness down to 0, hex input, 64 swatches (black and white first) and recent colours. Black is the default.
- **Text:** font, size, colour, bold, outline and colour, and drop shadow. Text stays **editable**: move, resize and rotate it with the Move tool, and double-click to change it. It can stay on a **range of frames**, which suits titles and captions.
- **Import:** drop or paste (Ctrl+V) images and screenshots onto a frame, then move and resize them. You can also set a background image.
- **Audio:** add an MP3 or WAV track. It shows as a waveform on the timeline and plays with the animation. Scrub the waveform for frame-accurate sound.
- **Export:** MP4 (H.264, plus AAC when there is audio) at 1080p or 720p, a GIF, or a PNG sequence, saved to Videos or Downloads. *Smooth video* writes a standard 24 / 30 fps file that holds each drawing. **EX STUDIO** sends the video straight to EX STUDIO.
- **Projects:** `.rexanim` files store frames, layers, text, background and audio. Autosave runs every 2 minutes (File → Recover autosave), and each frame has its own undo / redo.
- **Sample:** File → *Open the sample*. REX, the red-haired stickman, walks in, waves and jumps.
- Onion skin is off by default; a small toggle on the timeline turns it on.

![REX ANIMATE](docs/screenshot_rex_animate.png)
![REX ANIMATE text](docs/screenshot_rex_animate_text.png)

## New in 1.4.0
### EX ART - a layered image editor
Open the **EX ART** tab to paint, edit photos and lay out thumbnails.
- **Canvas:** 1920×1080, 1080×1080, 4K, HD, portrait, A4 or a custom size. The background is white by default; black, transparent or your second colour are options. Opens PNG, JPG and WEBP.
- **Layers:** add, delete, duplicate, rename, drag to reorder, hide, lock, opacity, and blend modes (Normal, Multiply, Screen, Overlay, Add, Darken, Lighten). Also merge down, flatten and layer masks.
- **Tools** (with shortcuts):
  - Move (V), Marquee (M), Lasso (L), Selection brush (Q), Crop (C), Eyedropper (I).
  - Brush (B), Pencil (N), Eraser (E), Fill with tolerance (G), Gradient (Shift+G), Text (T), Shapes (U).
  - Smudge (R), Blur/Sharpen (Shift+R), Clone stamp (S), Hand (H or Space-drag), Zoom (Z or the mouse wheel).
  - The brush has size, hardness, opacity and flow, and uses pen pressure with Windows Ink pens.
- **Colour:**
  - HSV ring and square (reaches pure black and pure white), hex input and a brightness slider down to 0.
  - Primary and secondary colours; black is the primary and white the secondary by default.
  - 64 swatches, black and white first, then the full spectrum, greys, skin tones, pastels and neons. Recent colours are kept too.
- **Adjust and Filter:** brightness/contrast, hue/saturation, levels, invert, grayscale, Gaussian blur, sharpen, noise, and cinematic looks (Teal & Orange, Noir, Warm Film, Cold Night, Faded Matte, Bleach Bypass, Golden Hour).
- **Transform:** free transform (Ctrl+T), flip, rotate and resize the canvas. Undo/redo keeps 80 steps (Ctrl+Z / Ctrl+Y), and a History panel lets you click back to any step.
- **Files:** save a `.exart` project with all its layers (Ctrl+S). Export PNG, JPG or transparent PNG to Pictures or Downloads, or send the picture to REX BOARD or EX STUDIO.

**Screenshots and images on the canvas.** There are several ways to put a screenshot or image on the canvas; each one goes on its own new layer:
- **Add image** (several files at once).
- Drag files from Explorer onto the canvas.
- **Ctrl+V**, for example after PrtScn or Win+Shift+S.
- The **Screenshot** button.

How to adjust a placed image:
- **Move and resize:** drag inside the box to move it. Drag a corner or side handle to resize; Shift keeps the aspect ratio.
- **Rotate:** drag the red handle (Shift snaps to 15°).
- **Apply:** press Enter or click outside the box.
- **Later changes:** click the image again with the Move tool to move or resize it.

![EX ART](docs/screenshot_ex_art.png)
![Placing a screenshot](docs/screenshot_ex_art_images.png)

### EX SCREEN RECORDER 2026
A new tab that records your screen to a YouTube-ready MP4 (H.264 High + AAC 48 kHz, +faststart).
- **What to record:** the full screen, one monitor, one window or a region you drag out.
- **Quality:** 720p30, 1080p30 or 1080p60. Smaller sources are never upscaled.
- **Sound:** system audio only (what you hear, via WASAPI loopback), with an on/off toggle and a level meter. A microphone is never recorded.
- **Controls:**
  - An optional 3-2-1 countdown, Pause/Resume and a recording timer.
  - A small floating Stop/Pause button that is kept out of the video on Windows 10 2004 and later.
  - Global hotkeys that also work while the app is minimised: **Ctrl+Shift+R** starts or stops, and **Ctrl+Shift+F9** pauses or resumes.
- **Saving:** recordings go to **Videos** or **Downloads** as `EX SCREEN RECORDER 2026 <date time>.mp4`.
- **Recent recordings:** the list has Open, Show in folder and Delete, plus **Send frame to EX ART**.
- Nothing is ever uploaded.

![EX SCREEN RECORDER 2026](docs/screenshot_screen_recorder.png)

## New in 1.3.0
- The main board (the one the app opens on) is now called **REX BOARD**. It works exactly the same: the app still opens on it and it starts empty.
- Updates now come from [Teobokki/ex-creator-studio](https://github.com/Teobokki/ex-creator-studio/releases).

## Screenshots on the board - new in 1.2.0
- **Add screenshot** (REX BOARD toolbar) opens Downloads. You can pick one or several png/jpg/webp/bmp files.
- Each screenshot is pinned in front of the character's chest, with a white border and a shadow. **Drag** it anywhere. **Mouse wheel** over it, or drag the red corner handle, to resize. **Right-click** gives Bring to front, Bigger, Smaller and Remove; **Delete** removes the selected one.
- Lip sync keeps working underneath. **Download** includes the screenshots where you placed them, and **Bin** clears them.

![Board with a screenshot](docs/screenshot_board_shots.png)
(The cartoon and the pinned screenshot in this image are test images.)

## EX STUDIO (screen recorder) - new in 1.1.0
REX BOARD stays the screen the app opens on. Switch to the **EX STUDIO** tab to use the recorder.
- **Record:** choose the full desktop or one monitor, and optionally a microphone, then press **Start recording**. A red REC timer runs while you record. The app can minimise itself while recording; restore it and press Stop, or press **Ctrl+Shift+R** anywhere. Capture uses the bundled ffmpeg (gdigrab) at 30 fps H.264.
- **Character square:** a webcam-style rounded square in the top-right. Choose an image from Downloads, and auto mouth detection and **Set mouth** work the same as on the REX BOARD.
- **Make it talk:** after recording, the video plays in the preview. Scrub to a moment, type in the box under the screen, and press **Add line** (or **Speak** to preview). Lines are listed with their time, and you can delete them.
- **Download:** saves `Downloads\EX STUDIO <date time>.mp4`. It contains the recording with the character square lip-syncing during each line (mouth closed otherwise) and the TTS mixed with any mic audio.
- **Bin:** clears the recording, the character and the lines.

![EX STUDIO](docs/screenshot_ex_studio.png)

## How lip sync works
The typed text is rendered to a WAV with SAPI5. For each video frame (30 fps) the app measures the voice's loudness (RMS, noise-gated, compressed, with attack/release smoothing) to decide how far the mouth opens. It measures spectral brightness to decide its width: "ee/s" sounds are wider and "oo" sounds are rounder. The mouth is animated by warping the lower lip and jaw down with a smooth displacement field and lifting the upper lip slightly. A soft-edged mouth interior (shadow, teeth, tongue) is blended into the gap. Live preview and the exported MP4 use the same frames.

## Build
Python 3.11 + PyInstaller (onedir) + Inno Setup. `numpy==1.26.4`, `opencv-python-headless==4.10.0.84`, `pillow`, `imageio-ffmpeg`, `comtypes`.

©2026 EX Inc./HYPERION DIGITAL ©2026
