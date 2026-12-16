import asyncio
import json
import random
import subprocess
import shutil
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import edge_tts

ROOT = Path(__file__).parent
OUT = ROOT / "output"
TMP = ROOT / "tmp"
OUT.mkdir(exist_ok=True)
TMP.mkdir(exist_ok=True)

W, H = 1080, 1920
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

def font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()

def wrap_text(draw, text, fnt, max_width):
    words = text.split()
    lines, line = [], ""
    for word in words:
        test = (line + " " + word).strip()
        if draw.textbbox((0, 0), test, font=fnt)[2] <= max_width:
            line = test
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines

def make_slide(text, idx, total, out_path, title):
    # Fons degradat fosc amb formes geomètriques; no depèn de cap API externa.
    img = Image.new("RGB", (W, H))
    px = img.load()
    for y in range(H):
        t = y / H
        c = (int(10 + 16*t), int(18 + 8*t), int(42 + 35*t))
        for x in range(W):
            px[x, y] = c
    d = ImageDraw.Draw(img, "RGBA")
    d.ellipse((720, -180, 1250, 350), fill=(40, 120, 255, 55))
    d.ellipse((-220, 1350, 400, 2000), fill=(130, 60, 220, 45))
    d.rounded_rectangle((70, 120, 1010, 1800), radius=55,
                        fill=(8, 15, 35, 115), outline=(255,255,255,45), width=3)

    small = font(FONT_BOLD, 38)
    big = font(FONT_BOLD, 76)
    body = font(FONT_BOLD, 67)
    foot = font(FONT_REG, 32)

    d.text((125, 190), "AUTO REELS AI  •  CURIOSITATS", font=small, fill=(150,205,255,255))
    d.rounded_rectangle((125, 300, 330, 315), radius=8, fill=(75,190,255,255))
    d.text((125, 360), title.upper(), font=small, fill=(255,205,100,255))

    lines = wrap_text(d, text, body, 800)
    line_h = 100
    block_h = len(lines) * line_h
    y = (H - block_h) // 2 - 30
    for line in lines:
        box = d.textbbox((0,0), line, font=body)
        x = (W - (box[2]-box[0])) // 2
        d.text((x+3, y+5), line, font=body, fill=(0,0,0,180))
        d.text((x, y), line, font=body, fill=(255,255,255,255))
        y += line_h

    d.text((125, 1650), f"{idx:02d} / {total:02d}", font=small, fill=(150,205,255,255))
    d.text((125, 1720), "Segueix per descobrir-ne més", font=foot, fill=(220,230,245,255))
    img.save(out_path, quality=95)

async def make_voice(text, path):
    communicate = edge_tts.Communicate(text, voice="ca-ES-EnricNeural", rate="+5%")
    await communicate.save(str(path))

def run(cmd):
    subprocess.run(cmd, check=True)

def main():
    if not shutil.which("ffmpeg"):
        raise RuntimeError("FFmpeg no està instal·lat.")
    topics = json.loads((ROOT / "topics.json").read_text(encoding="utf-8"))
    # Canvia d'idea segons el dia perquè el mateix vídeo no es repeteixi cada execució.
    import datetime
    day_index = datetime.date.today().toordinal()
    topic = topics[day_index % len(topics)]

    full_text = topic["hook"] + " " + " ".join(topic["slides"]) + " " + topic["cta"]
    audio = TMP / "voice.mp3"
    asyncio.run(make_voice(full_text, audio))

    slides_dir = TMP / "slides"
    slides_dir.mkdir(exist_ok=True)
    cards = [topic["hook"]] + topic["slides"] + [topic["cta"]]
    image_paths = []
    for i, card in enumerate(cards, start=1):
        p = slides_dir / f"slide_{i:02d}.png"
        make_slide(card, i, len(cards), p, topic["title"])
        image_paths.append(p)

    # Calcula durada de veu per repartir-la entre les targetes.
    probe = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(audio)
    ], text=True).strip()
    total_duration = float(probe)
    per_slide = max(2.5, total_duration / len(image_paths))

    concat_file = TMP / "slides.txt"
    with concat_file.open("w", encoding="utf-8") as f:
        for p in image_paths:
            f.write(f"file '{p.as_posix()}'\n")
            f.write(f"duration {per_slide:.3f}\n")
        f.write(f"file '{image_paths[-1].as_posix()}'\n")

    safe_title = "".join(c if c.isalnum() else "_" for c in topic["title"]).strip("_")
    output = OUT / f"reel_{safe_title}.mp4"
    run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
        "-i", str(audio), "-vf", "fps=30,format=yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
        str(output)
    ])
    caption = OUT / f"caption_{safe_title}.txt"
    caption.write_text(
        topic["hook"] + "\n\n" + topic["cta"] +
        "\n\n#curiositats #sabiesque #ciencia #reels\n\n" +
        "Imatges i disseny generats automàticament. Veu sintètica.",
        encoding="utf-8"
    )
    print(f"Vídeo creat: {output}")

if __name__ == "__main__":
    main()
