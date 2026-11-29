#!/usr/bin/env python3
"""Check a playback screendump against the DNG's own preview, or a live-view
screendump against the plain JPEG given as sensor-image.

  python3 prime-iv/emulator/pbcheck.py lcd.png IMK12675.DNG
  python3 prime-iv/emulator/pbcheck.py lv.png scene.jpg
  python3 prime-iv/emulator/pbcheck.py IMGP0001.JPG scene.jpg     # a capture (any 3:2 image)

The first image is scaled to 720x480 (a screendump already is). Its image
area (centred, full height) must match the preview (exiftool -PreviewImage,
turned by the file's Orientation) with a per-channel median |difference| of
at most 24 levels (the median ignores the OSD drawn over part of it;
playback's own resize gives about 19, live view about 2, a capture 0), and
must match it better than the preview turned 180 degrees.
Needs exiftool and Pillow.
"""
import io, subprocess, sys
from PIL import Image, ImageChops, ImageStat

shot, dng = sys.argv[1:3]
jpg = subprocess.run(['exiftool', '-b', '-PreviewImage', dng], capture_output=True, check=True).stdout \
    if dng.lower().endswith('.dng') else open(dng, 'rb').read()
ori = subprocess.run(['exiftool', '-n', '-s3', '-Orientation', dng], capture_output=True, text=True).stdout.strip()
ref = Image.open(io.BytesIO(jpg)).convert('RGB')
rot = {'3': Image.ROTATE_180, '6': Image.ROTATE_270, '8': Image.ROTATE_90}.get(ori)  # PIL turns CCW
ref = ref.transpose(rot) if rot is not None else ref
w = round(480 * ref.width / ref.height)                      # 320 portrait, 720 landscape
x0, box = (720 - w) // 2, (0, 60, w, 420)                    # skip the OSD rows at top/bottom
lcd = Image.open(shot).convert('RGB').resize((720, 480), Image.BOX)   # no-op on a screendump
lcd = lcd.crop((x0, 0, x0 + w, 480)).crop(box)
ref = ref.resize((w, 480), Image.BOX)
diff = lambda r: sum(ImageStat.Stat(ImageChops.difference(lcd, r.crop(box))).mean) / 3
med = ImageStat.Stat(ImageChops.difference(lcd, ref.crop(box))).median
good, flip = diff(ref), diff(ref.transpose(Image.ROTATE_180))
print(f'median |diff| {med}; mean |diff| {good:.1f} upright vs {flip:.1f} turned')
assert max(med) <= 24, 'picture differs'
assert good < flip, 'orientation wrong'
print('OK')
