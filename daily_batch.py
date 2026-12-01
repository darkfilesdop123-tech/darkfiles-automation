"""Daily Mystery Ledger production: three long videos and three Shorts.

Visual treatment is cinematic 2.5D/Ken Burns motion over archival imagery, not full 3D.
Scheduled uploads are private until their publishAt time; YouTube makes them public then.
"""
import json
import os
import subprocess
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from google import genai
from google.genai import errors, types
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from gtts import gTTS

from content_pipeline import commons_image, make_frame, run

ROOT = Path("output")
MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
ET = ZoneInfo("America/New_York")
LONG_SIZE = (1920, 1080)
SHORT_SIZE = (1080, 1920)
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

# Ten connected episodes are spread across the seven daily runs.
SERIES_EPISODES = {
    0: [1, 2], 1: [3, 4], 2: [5, 6], 3: [7], 4: [8], 5: [9], 6: [10]
}
PUBLISH_SLOTS = [
    ("long", 10), ("short", 12), ("long", 13),
    ("short", 17), ("long", 18), ("short", 20),
]


def generate_daily_package():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY GitHub Secret is missing.")
    client = genai.Client(api_key=api_key)
    weekday = datetime.now(ET).weekday()
    episode_numbers = SERIES_EPISODES[weekday]
    standalone_count = 3 - len(episode_numbers)
    episode_list = ", ".join(str(n) for n in episode_numbers)
    prompt = f"""
Create today's original content package for the English-language YouTube channel Mystery Ledger.
Audience: United States. Niche: documented American history, overlooked historical events,
evidence-based historical mysteries. Tone: cinematic, intelligent, suspenseful, accurate.
Today's connected-series episode numbers: {episode_list}.
Create exactly THREE DIFFERENT long-form videos and THREE Shorts total.

LONG-FORM:
- Exactly 3 videos, each designed for 8–12 minutes of natural English narration.
- Each video has exactly 18 scenes, each 65–85 spoken words, plus 18 scene-matched visual_queries.
- Each is a distinct real American historical story, not a variation of another story.
- Each has title under 90 characters, a 2–4 sentence factual description, and at least 3 credible
  source names or URLs to verify. Include a compelling cold open, clear narrative arc, evidence,
  context, and a satisfying evidence-led conclusion.

CONNECTED SHORTS SERIES:
- Create exactly {len(episode_numbers)} episodes, numbered {episode_list}, for one coherent
  10-part series about the documented historical mystery of the Roanoke colony.
- Series progression: 1 context and timeline; 2 the colony's last known records; 3 the word CROATOAN;
  4 relations with Indigenous communities and colonial context; 5 supply and resupply evidence;
  6 archaeological clues and their limits; 7 competing explanations; 8 what primary sources say;
  9 what remains unproven; 10 evidence-weighted conclusion.
- Do not repeat prior episode beats. Make each episode understandable on its own but reward watching
  the series in order. Never present a disputed theory as fact.
- Each episode has exactly 6 narration scenes, each 8–18 spoken words, and 6 visual_queries.
- Include episode number in title and description. Include at least 2 credible sources to verify.

STANDALONE SHORTS:
- Create exactly {standalone_count} independent Shorts about different documented American history
  stories, not Roanoke and not duplicating the long-form stories.
- Each has exactly 6 scenes (8–18 spoken words each), 6 scene-matched visual_queries, a strong hook,
  escalating clues, factual payoff, title under 70 characters, concise description and 2 sources.

FACTUALITY AND ORIGINALITY:
Use only documented people, events, dates and evidence. No invented quotes, fake documents,
unsupported conspiracies, fabricated citations or sensational accusations. Signal uncertainty where
historians disagree. Each video must have its own narrative structure and original narration.
Do not claim that sources were independently checked. Do not pad with repeated summaries or generic
calls to action. Avoid reused wording across videos.
Return ONLY valid JSON with this exact shape:
{{
 "long_forms":[{{"title":"","description":"","scenes":[],"visual_queries":[],"sources_to_verify":[]}}],
 "series_episodes":[{{"episode_number":1,"title":"","description":"","scenes":[],"visual_queries":[],"sources_to_verify":[]}}],
 "standalone_shorts":[{{"title":"","description":"","scenes":[],"visual_queries":[],"sources_to_verify":[]}}]
}}
"""
    # Try the configured primary model, then lighter/alternate supported models.
    fallback_models = [
        name.strip() for name in os.environ.get(
            "GEMINI_FALLBACK_MODELS", "gemini-3.5-flash-lite,gemini-3.7-flash"
        ).split(",") if name.strip()
    ]
    model_candidates = list(dict.fromkeys([MODEL] + fallback_models))
    last_error = None

    for model_name in model_candidates:
        for attempt in range(1, 4):
            try:
                print(f"Generating daily package with {model_name} (attempt {attempt}/3)")
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.55,
                        max_output_tokens=30000,
                    ),
                )
                if not response.text:
                    raise ValueError("Gemini returned an empty response.")
                data = json.loads(response.text)
                if len(data["long_forms"]) != 3:
                    raise ValueError("Expected exactly three long-form scripts.")
                if len(data["series_episodes"]) != len(episode_numbers):
                    raise ValueError("Incorrect number of connected-series episodes.")
                if len(data["standalone_shorts"]) != standalone_count:
                    raise ValueError("Incorrect number of standalone Shorts.")
                for item in data["long_forms"]:
                    if len(item["scenes"]) != 18 or len(item["visual_queries"]) != 18:
                        raise ValueError("Each long-form needs 18 scenes and visual queries.")
                for item in data["series_episodes"] + data["standalone_shorts"]:
                    if len(item["scenes"]) != 6 or len(item["visual_queries"]) != 6:
                        raise ValueError("Each Short needs six scenes and visual queries.")
                actual_eps = sorted(x["episode_number"] for x in data["series_episodes"])
                if actual_eps != sorted(episode_numbers):
                    raise ValueError("Series episode numbers do not match today's schedule.")
                print(f"Daily package generated successfully using {model_name}")
                return data
            except errors.APIError as exc:
                last_error = exc
                code = getattr(exc, "code", None)
                if code not in (429, 500, 502, 503, 504):
                    raise
                if attempt < 3:
                    delay = 15 * (2 ** (attempt - 1))
                    print(
                        f"{model_name} returned retryable API error {code}; "
                        f"retrying in {delay}s"
                    )
                    time.sleep(delay)
                else:
                    print(f"{model_name} unavailable after 3 attempts; trying next model.")

    raise RuntimeError(
        "All configured Gemini models failed after retries. "
        "Check Google AI Studio model access/quota and try again. "
        f"Last API error: {last_error}"
    )


def render_motion_video(item, folder, is_short):
    """Render scene-matched archival visuals with slow 2.5D camera movement."""
    from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter
    from content_pipeline import font, wrap

    size = SHORT_SIZE if is_short else LONG_SIZE
    folder.mkdir(parents=True, exist_ok=True)
    segments, credits, seen = [], [], set()
    for index, (narration, query) in enumerate(zip(item["scenes"], item["visual_queries"]), 1):
        audio = folder / f"audio-{index:02d}.mp3"
        gTTS(text=narration, lang="en", tld="com").save(str(audio))
        source = folder / f"source-{index:02d}.jpg"
        credit = commons_image(query, source, seen)
        photo = source if credit else None
        if credit:
            seen.add(credit["title"])
            credits.append({"scene": index, **credit})
        frame = folder / f"scene-{index:02d}.jpg"
        make_frame(photo, narration, index, len(item["scenes"]), frame, size, is_short)
        segment = folder / f"segment-{index:02d}.mp4"
        w, h = size
        vf = (
            f"zoompan=z='min(zoom+0.00022,1.08)':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d=1:s={w}x{h}:fps=30,format=yuv420p"
        )
        run([
            "ffmpeg", "-y", "-loop", "1", "-framerate", "30", "-i", str(frame),
            "-i", str(audio), "-vf", vf, "-c:v", "libx264", "-preset", "veryfast",
            "-tune", "stillimage", "-c:a", "aac", "-b:a", "128k", "-shortest",
            "-movflags", "+faststart", str(segment),
        ])
        segments.append(segment)
    concat = folder / "concat.txt"
    concat.write_text("".join(f"file '{p.resolve()}'\n" for p in segments), encoding="utf-8")
    output = folder / "video.mp4"
    run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-c:a", "aac", "-b:a", "128k", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(output),
    ])
    (folder / "IMAGE-CREDITS.json").write_text(json.dumps(credits, indent=2), encoding="utf-8")
    (folder / "UPLOAD-INFO.txt").write_text(
        f"TITLE: {item['title']}\n\nDESCRIPTION:\n{item['description']}\n\n"
        "SOURCES TO VERIFY:\n" +
        "\n".join(f"- {s}" for s in item.get("sources_to_verify", [])) +
        "\n\nFact-check claims and verify every image license before publication.\n",
        encoding="utf-8",
    )
    return output


def upload_scheduled(video_path, item, is_short, publish_at):
    token_raw = os.environ.get("YOUTUBE_TOKEN_JSON")
    if not token_raw:
        raise RuntimeError("YOUTUBE_TOKEN_JSON GitHub Secret is missing.")
    credentials = Credentials.from_authorized_user_info(json.loads(token_raw), SCOPES)
    if credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())
    if not credentials.valid:
        raise RuntimeError("YouTube OAuth credentials are invalid or expired.")
    youtube = build("youtube", "v3", credentials=credentials, cache_discovery=False)
    description = item["description"] + "\n\n#MysteryLedger" + (" #Shorts" if is_short else "")
    tags = ["Mystery Ledger", "American history", "history", "historical mystery"]
    if is_short:
        tags.append("Shorts")
    body = {
        "snippet": {
            "title": item["title"][:100],
            "description": description[:5000],
            "categoryId": "27",
            "tags": tags,
        },
        "status": {
            "privacyStatus": "private",
            "publishAt": publish_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(str(video_path), mimetype="video/mp4",
                            chunksize=8 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"Upload {item['title'][:45]}: {int(status.progress() * 100)}%")
    video_id = response["id"]
    return {
        "video_id": video_id,
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "title": item["title"],
        "scheduled_publish_et": publish_at.isoformat(),
        "visibility_before_publish": "private",
    }


def main():
    package = generate_daily_package()
    now_et = datetime.now(ET)
    run_folder = ROOT / now_et.strftime("%Y%m%d-%H%M%S")
    run_folder.mkdir(parents=True, exist_ok=True)
    (run_folder / "content-package.json").write_text(json.dumps(package, indent=2), encoding="utf-8")

    shorts = package["series_episodes"] + package["standalone_shorts"]
    shorts.sort(key=lambda x: (0, x["episode_number"]) if "episode_number" in x else (1, x["title"]))
    if len(package["long_forms"]) != 3 or len(shorts) != 3:
        raise RuntimeError("Daily package must contain exactly three long videos and three Shorts.")
    items = [
        ("long", package["long_forms"][0]),
        ("short", shorts[0]),
        ("long", package["long_forms"][1]),
        ("short", shorts[1]),
        ("long", package["long_forms"][2]),
        ("short", shorts[2]),
    ]

    uploads = []
    for (kind, hour), (item_kind, item) in zip(PUBLISH_SLOTS, items):
        if kind != item_kind:
            raise RuntimeError("Internal publishing slot/type mismatch.")
        folder_name = f"{kind}-{len([x for x in uploads if x['kind'] == kind]) + 1}"
        video_path = render_motion_video(item, run_folder / folder_name, kind == "short")
        current_et = datetime.now(ET)
        publish_at = current_et.replace(hour=hour, minute=0, second=0, microsecond=0)
        if publish_at <= current_et + timedelta(minutes=30):
            publish_at += timedelta(days=1)
        result = upload_scheduled(video_path, item, kind == "short", publish_at)
        result["kind"] = kind
        uploads.append(result)
        print(f"Scheduled {kind}: {result['title']} -> {result['scheduled_publish_et']}")

    (run_folder / "UPLOAD-RESULTS.json").write_text(json.dumps(uploads, indent=2), encoding="utf-8")
    print("Daily batch complete: three long-form videos and three Shorts scheduled.")
    print("Review factual claims and image licensing in the artifact; scheduled uploads are not public until publishAt.")


if __name__ == "__main__":
    main()
