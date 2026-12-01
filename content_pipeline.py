import html
import json
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from google import genai
from google.genai import errors, types
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from gtts import gTTS
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter

ROOT = Path("output")
ROOT.mkdir(exist_ok=True)
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
CHANNEL = "Mystery Ledger"
LONG_SIZE = (1920, 1080)
SHORT_SIZE = (1080, 1920)
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")


def run(command):
    subprocess.run(command, check=True)


def font(size, bold=False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ]
    for candidate in candidates:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def wrap(draw, text, selected_font, max_width):
    lines, current = [], ""
    for word in text.split():
        candidate = (current + " " + word).strip()
        if draw.textbbox((0, 0), candidate, font=selected_font)[2] <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def commons_image(query, destination, seen):
    """Download a relevant Wikimedia Commons image and return attribution metadata."""
    try:
        params = {
            "action": "query", "format": "json", "generator": "search",
            "gsrsearch": f"filetype:bitmap {query}", "gsrnamespace": 6,
            "gsrlimit": 10, "prop": "imageinfo", "iiprop": "url|extmetadata",
            "iiurlwidth": 1600,
        }
        url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={"User-Agent": "MysteryLedgerVideoBot/2.0 (video project)"})
        with urllib.request.urlopen(req, timeout=25) as response:
            pages = json.loads(response.read().decode("utf-8")).get("query", {}).get("pages", {})
        for page in pages.values():
            title = page.get("title", "")
            if title in seen:
                continue
            info = (page.get("imageinfo") or [{}])[0]
            image_url = info.get("thumburl") or info.get("url")
            if not image_url:
                continue
            request = urllib.request.Request(image_url, headers={"User-Agent": "MysteryLedgerVideoBot/2.0"})
            with urllib.request.urlopen(request, timeout=30) as response:
                data = response.read()
            if len(data) < 8000:
                continue
            Path(destination).write_bytes(data)
            meta = info.get("extmetadata", {})
            artist = html.unescape(re.sub("<[^>]+>", "", meta.get("Artist", {}).get("value", "Unknown")))
            license_name = meta.get("LicenseShortName", {}).get("value", "License not listed")
            return {"title": title, "artist": artist[:250], "license": license_name}
    except Exception as exc:
        print(f"Wikimedia lookup failed for {query!r}: {exc}")
    return None


def make_frame(photo_path, caption, index, total, destination, size, is_short):
    width, height = size
    if photo_path and Path(photo_path).exists():
        image = Image.open(photo_path).convert("RGB")
        scale = max(width / image.width, height / image.height)
        image = image.resize((int(image.width * scale), int(image.height * scale)), Image.Resampling.LANCZOS)
        left, top = (image.width - width) // 2, (image.height - height) // 2
        image = image.crop((left, top, left + width, top + height))
        image = ImageEnhance.Brightness(image).enhance(0.43 if is_short else 0.50)
        image = image.filter(ImageFilter.GaussianBlur(0.35))
    else:
        image = Image.new("RGB", size, (9, 15, 30))
        draw_bg = ImageDraw.Draw(image)
        for y in range(height):
            t = y / max(1, height)
            draw_bg.line((0, y, width, y), fill=(int(8 + 12*t), int(13 + 10*t), int(28 + 20*t)))
    draw = ImageDraw.Draw(image, "RGBA")
    margin = int(width * 0.055)
    panel = (margin, int(height * 0.08), width - margin, int(height * 0.92))
    draw.rounded_rectangle(panel, radius=max(20, int(width * 0.025)),
                           fill=(0, 0, 0, 105), outline=(205, 180, 125, 155), width=max(2, width // 600))
    draw.text((margin + 28, int(height * 0.12)), f"{CHANNEL.upper()}  /  MYSTERY & HISTORY",
              font=font(max(20, width // 48), True), fill=(205, 215, 240, 255))
    draw.text((margin + 28, int(height * 0.22)), f"CASE FILE  {index:02d}",
              font=font(max(24, width // 38), True), fill=(255, 205, 125, 255))
    text_font = font(max(34, width // (15 if is_short else 22)), True)
    lines = wrap(draw, caption, text_font, width - 2 * margin - 65)
    line_height = int(text_font.size * 1.28)
    max_lines = 6 if is_short else 5
    lines = lines[:max_lines]
    block_height = len(lines) * line_height
    y = int(height * 0.57) - block_height // 2
    for line in lines:
        draw.text((margin + 32, y), line, font=text_font, fill=(255, 255, 255, 255),
                  stroke_width=max(1, width // 700), stroke_fill=(0, 0, 0, 230))
        y += line_height
    footer = f"FOLLOW FOR MORE  •  {index}/{total}" if is_short else f"MYSTERY LEDGER  •  {index}/{total}"
    draw.text((margin + 28, int(height * 0.86)), footer,
              font=font(max(18, width // 55), True), fill=(220, 225, 240, 255))
    image.save(destination, quality=93)


def generate_package():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY GitHub Secret is missing.")
    client = genai.Client(api_key=api_key)
    prompt = """
Create a complete original weekly content package for the English-language YouTube channel Mystery Ledger.
Niche: documented American history, lesser-known historical events, and evidence-based historical mysteries.
Audience: US viewers. Tone: cinematic, curious, suspenseful, factual, never sensationalist.

Create exactly:
A) ONE long-form video, designed for 8-12 minutes at natural narration speed.
- 18 connected narration scenes, each approximately 65-85 spoken words.
- A strong cold open, clear chronological/logical progression, evidence-based explanation, and satisfying conclusion.
- Include 18 specific visual search queries matched to the scene.
B) THREE SHORTS, each a completely different story and independent of the long-form story and each other.
- Exactly 6 narration scenes per Short, approximately 8-18 spoken words per scene (about 45-60 seconds total).
- Strong first-line hook, progressive clues, payoff, and brief follow invitation in the final scene.
- Exactly 6 distinct scene-matched visual search queries per Short.

FACTUALITY:
Use well-documented historical topics. Do not invent quotations, events, evidence, dates, people, or sources.
Avoid conspiracy claims and unsupported accusations. If historians disagree, state the uncertainty.
Provide at least three credible source names or URLs for the long video and two for each Short.
Do not claim that sources have been independently checked.
Visual queries should be concrete and specific, 3-7 words each; vary archival photos, buildings, artifacts,
newspapers, portraits, and maps. Do not use maps as filler.

Return ONLY valid JSON with this exact shape:
{
  "long_form": {
    "title": "under 90 characters",
    "description": "factual 2-4 sentence description with relevant hashtags",
    "scenes": ["18 narration segments"],
    "visual_queries": ["18 queries"],
    "sources_to_verify": ["at least 3 source names or URLs"]
  },
  "shorts": [
    {
      "title": "under 70 characters",
      "description": "2-3 factual sentences plus relevant hashtags",
      "scenes": ["6 narration segments"],
      "visual_queries": ["6 queries"],
      "sources_to_verify": ["at least 2 source names or URLs"]
    }
  ]
}
The three Shorts must cover three distinct historical stories. Keep all narration natural when read aloud.
"""
    for attempt in range(1, 5):
        try:
            print(f"Generating weekly package with Gemini ({attempt}/4)")
            response = client.models.generate_content(
                model=MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.65,
                    max_output_tokens=12000,
                ),
            )
            if not response.text:
                raise ValueError("Gemini returned an empty response.")
            data = json.loads(response.text)
            long_video = data["long_form"]
            shorts = data["shorts"]
            if len(long_video["scenes"]) != 18 or len(long_video["visual_queries"]) != 18 or len(shorts) != 3:
                raise ValueError("Generated package has incorrect long-form or Shorts scene counts.")
            for short in shorts:
                if len(short["scenes"]) != 6 or len(short["visual_queries"]) != 6:
                    raise ValueError("Each Short must contain exactly six scenes and six visual queries.")
            return data
        except errors.APIError as exc:
            status = getattr(exc, "code", None)
            if status not in (429, 500, 502, 503, 504) or attempt == 4:
                raise
            delay = 10 * (2 ** (attempt - 1))
            print(f"Temporary Gemini error {status}; retrying in {delay}s")
            time.sleep(delay)
    raise RuntimeError("Gemini content generation failed.")


def render_video(item, folder, label, is_short):
    size = SHORT_SIZE if is_short else LONG_SIZE
    folder.mkdir(parents=True, exist_ok=True)
    audio_files, segment_files, credits = [], [], []
    seen_titles = set()
    scenes = item["scenes"]
    for index, (narration, query) in enumerate(zip(scenes, item["visual_queries"]), 1):
        audio = folder / f"audio-{index:02d}.mp3"
        gTTS(text=narration, lang="en", tld="com").save(str(audio))
        audio_files.append(audio)
        source = folder / f"source-{index:02d}.jpg"
        credit = commons_image(query, source, seen_titles)
        if credit:
            seen_titles.add(credit["title"])
            credits.append({"scene": index, **credit})
            photo = source
            print(f"{label} scene {index}: image {credit['title']}")
        else:
            photo = None
            print(f"{label} scene {index}: using designed background fallback")
        frame = folder / f"scene-{index:02d}.jpg"
        make_frame(photo, narration, index, len(scenes), frame, size, is_short)
        segment = folder / f"segment-{index:02d}.mp4"
        run([
            "ffmpeg", "-y", "-loop", "1", "-i", str(frame), "-i", str(audio),
            "-vf", f"scale={size[0]}:{size[1]},format=yuv420p",
            "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage",
            "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(segment),
        ])
        segment_files.append(segment)
    concat = folder / "concat.txt"
    concat.write_text("".join(f"file '{p.resolve()}'\n" for p in segment_files), encoding="utf-8")
    final_video = folder / ("mystery-ledger-short.mp4" if is_short else "mystery-ledger-long.mp4")
    run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-c:a", "aac", "-b:a", "128k", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(final_video),
    ])
    (folder / "IMAGE-CREDITS.json").write_text(json.dumps(credits, indent=2), encoding="utf-8")
    (folder / "UPLOAD-INFO.txt").write_text(
        f"TITLE: {item['title']}\n\nDESCRIPTION:\n{item['description']}\n\n"
        f"SOURCES TO VERIFY:\n" + "\n".join(f"- {s}" for s in item.get("sources_to_verify", [])) +
        "\n\nVerify all historical claims and image license/attribution requirements before making public.\n",
        encoding="utf-8",
    )
    return final_video


def youtube_upload(video_path, title, description, is_short):
    token_raw = os.environ.get("YOUTUBE_TOKEN_JSON")
    if not token_raw:
        raise RuntimeError("YOUTUBE_TOKEN_JSON GitHub Secret is missing.")
    credentials = Credentials.from_authorized_user_info(json.loads(token_raw), SCOPES)
    if credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())
    if not credentials.valid:
        raise RuntimeError("YouTube OAuth credentials are invalid or expired. Re-authorize the channel.")
    youtube = build("youtube", "v3", credentials=credentials, cache_discovery=False)
    tags = ["Mystery Ledger", "American history", "history", "historical mystery"]
    if is_short:
        tags.append("Shorts")
    body = {
        "snippet": {
            "title": title[:100],
            "description": (description + "\n\n#MysteryLedger" + (" #Shorts" if is_short else ""))[:5000],
            "categoryId": "27",
            "tags": tags,
        },
        "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False},
    }
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"Upload progress for {title[:45]}: {int(status.progress() * 100)}%")
    video_id = response["id"]
    print(f"Uploaded PRIVATE video: https://www.youtube.com/watch?v={video_id}")
    return {"video_id": video_id, "url": f"https://www.youtube.com/watch?v={video_id}", "title": title}


def main():
    package = generate_package()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    run_folder = ROOT / stamp
    run_folder.mkdir(parents=True, exist_ok=True)
    (run_folder / "content-package.json").write_text(json.dumps(package, indent=2), encoding="utf-8")
    uploads = []

    long_folder = run_folder / "long-form"
    long_video = render_video(package["long_form"], long_folder, "Long-form", False)
    uploads.append(youtube_upload(long_video, package["long_form"]["title"], package["long_form"]["description"], False))

    for index, short in enumerate(package["shorts"], 1):
        short_folder = run_folder / f"short-{index}"
        short_video = render_video(short, short_folder, f"Short {index}", True)
        uploads.append(youtube_upload(short_video, short["title"], short["description"], True))

    (run_folder / "UPLOAD-RESULTS.json").write_text(json.dumps(uploads, indent=2), encoding="utf-8")
    print(f"Finished: {len(uploads)} videos uploaded as PRIVATE drafts.")
    print("Review each video, its sources, and image credits in the workflow artifact before publishing.")


if __name__ == "__main__":
    main()
