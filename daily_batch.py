"""Daily Mystery Ledger production: one long-form video and two Shorts per day.

Visual treatment is cinematic 2.5D/Ken Burns motion over archival imagery, not genuine 3D.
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

# A 14-episode connected story arc runs Monday-Sunday, two Shorts per day.
SERIES_EPISODES = {day: [day * 2 + 1, day * 2 + 2] for day in range(7)}
PUBLISH_SLOTS = [("long", 10), ("short", 14), ("short", 18)]
WEEKLY_THEMES = [
    "Roanoke and the evidence behind the lost colony",
    "Overlooked turning points of the American Revolution",
    "Civil War spies, escape networks, and hidden operations",
    "Forgotten disasters that reshaped American cities",
    "Prohibition-era crime and documented investigations",
    "Indigenous history behind famous American landmarks",
    "The Gold Rush: frauds, disasters, and lost settlements",
    "Cold War secrets documented in declassified records",
    "The Underground Railroad and verified resistance networks",
    "American shipwrecks, lighthouses, and maritime mysteries",
    "The Salem witch trials: records, accusations, and aftermath",
    "The Manhattan Project: people, places, and documented secrets",
    "Forgotten stories of the Great Depression",
    "The history of American labor strikes and deadly conflicts",
    "Women whose documented actions changed American history",
    "The real history of the Donner Party and western migration",
    "The 1918 influenza pandemic in American communities",
    "The history of America's forgotten forts and frontier posts",
    "The early FBI and famous documented investigations",
    "The Japanese American incarceration: records and personal stories",
    "The 1911 Triangle fire and the reforms that followed",
    "American expeditions that disappeared or failed",
    "The history of America's infamous outlaw legends",
    "The 1906 San Francisco earthquake and its hidden stories",
    "The 1960s space race beyond the moon landing",
    "The history of America's ghost towns and abandoned settlements",
]


def generate_daily_package():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY GitHub Secret is missing.")
    client = genai.Client(api_key=api_key)
    now_et = datetime.now(ET)
    weekday = now_et.weekday()
    episode_numbers = SERIES_EPISODES[weekday]
    iso_year, iso_week, _ = now_et.isocalendar()
    weekly_theme = WEEKLY_THEMES[(iso_week - 1) % len(WEEKLY_THEMES)]
    week_key = f"{iso_year}-W{iso_week:02d}"
    episode_list = ", ".join(str(n) for n in episode_numbers)
    prompt = f"""
Create today's content package for Mystery Ledger, an English-language channel for US viewers.
Niche: documented American history, overlooked events, and evidence-based historical mysteries.
Tone: cinematic, intelligent, suspenseful, high-retention, and historically accurate.

WEEKLY SERIES LOCK:
- ISO week: {week_key}
- One connected theme for the entire week: {weekly_theme}
- Today's episodes: {episode_list}
- Exactly 14 episodes run in order across Monday-Sunday, two per day.
- Each Short MUST present TWO distinct but closely related documented historical stories.
- Episode 1 introduces the theme; episodes 2-13 add fresh cases and evidence; episode 14 concludes
  with an evidence-weighted explanation. Do not invent certainty or repeat previous episodes.

Create exactly ONE long-form video and TWO Shorts.

LONG-FORM:
- Exactly 1 video, designed for 8-12 minutes of natural English narration.
- Exactly 18 scenes, each 65-85 spoken words, plus 18 scene-matched visual_queries.
- Cover a distinct story related to this week's theme, not a recap of today's Shorts.
- Strong cold open, narrative arc, context, evidence, and satisfying factual conclusion.
- Title under 90 characters; description 2-4 factual sentences; at least 3 credible sources.

SHORTS:
- Exactly 2 episodes, numbered {episode_list}, from this week's 14-part series.
- Each Short tells TWO distinct historical stories connected to the weekly theme.
- Exactly 6 narration scenes (8-18 spoken words each) and 6 visual_queries.
- Structure: scene 1 hook; scenes 2-3 story A; scenes 4-5 story B; scene 6 explains the connection.
- Include episode number and consistent series identifier in title/description.
- At least 2 credible sources per Short. Each episode must stand alone and reward sequential viewing.

FACTUALITY:
Use only documented people, events, dates, and evidence. No invented quotations, fake documents,
unsupported conspiracies, fabricated citations, or sensational accusations. Signal uncertainty.
Do not claim sources were independently checked. Avoid repeated wording.
Return ONLY valid JSON with this exact shape:
{{
 "weekly_theme":"{weekly_theme}",
 "week_key":"{week_key}",
 "long_forms":[{{"title":"","description":"","scenes":[],"visual_queries":[],"sources_to_verify":[]}}],
 "series_episodes":[{{"episode_number":1,"title":"","description":"","scenes":[],"visual_queries":[],"sources_to_verify":[]}}]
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
                if len(data["long_forms"]) != 1:
                    raise ValueError("Expected exactly one long-form script.")
                if len(data["series_episodes"]) != len(episode_numbers):
                    raise ValueError("Incorrect number of connected-series episodes.")
                if data.get("week_key") != week_key or data.get("weekly_theme") != weekly_theme:
                    raise ValueError("Generated package does not match this week's locked theme.")
                for item in data["long_forms"]:
                    if len(item["scenes"]) != 18 or len(item["visual_queries"]) != 18:
                        raise ValueError("Long-form needs 18 scenes and visual queries.")
                for item in data["series_episodes"]:
                    if len(item["scenes"]) != 6 or len(item["visual_queries"]) != 6:
                        raise ValueError("Each Short needs six scenes and visual queries.")
                    if len(item.get("sources_to_verify", [])) < 2:
                        raise ValueError("Each Short needs at least two sources.")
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
            except (ValueError, KeyError, TypeError) as exc:
                last_error = exc
                print(
                    f"{model_name} returned invalid JSON/content structure: {exc}. "
                    "Retrying generation with stricter scene-count instructions."
                )
                prompt += (
                    "\\n\\nCRITICAL CORRECTION FOR THIS RETRY: Your previous response failed "
                    f"validation with: {exc}. Return valid JSON only. Include exactly one long_forms "
                    "item with 18 scenes and 18 visual_queries, and exactly two series_episodes "
                    "items, each with exactly 6 scenes, 6 visual_queries, and at least 2 sources. "
                    "Do not omit, merge, or add scenes. Each scene must be a separate array element."
                )
                if attempt == 3:
                    print(f"{model_name} produced invalid content after 3 attempts; trying next model.")

    raise RuntimeError(
        "All configured Gemini models failed after retries. "
        "Check Google AI Studio model access/quota and try again. "
        f"Last API error: {last_error}"
    )


def render_motion_video(item, folder, is_short):
    """Render a true 3D Blender diorama for every scene, then add narration and motion."""
    from content_pipeline import make_frame

    size = SHORT_SIZE if is_short else LONG_SIZE
    folder.mkdir(parents=True, exist_ok=True)
    jobs = [
        {"index": i, "query": query, "is_short": is_short}
        for i, query in enumerate(item["visual_queries"], 1)
    ]
    jobs_file = folder / "blender-jobs.json"
    jobs_file.write_text(json.dumps(jobs, indent=2), encoding="utf-8")
    render_dir = folder / "blender-renders"
    render_dir.mkdir(parents=True, exist_ok=True)

    blender = os.environ.get("BLENDER_BIN", "blender")
    script = Path(__file__).with_name("blender_scene.py")
    print(f"Rendering {len(jobs)} genuine 3D scene(s) with Blender for {item['title']}")
    subprocess.run(
        [blender, "-b", "-t", "2", "--python", str(script), "--",
         str(jobs_file), str(render_dir)],
        check=True,
    )

    segments, credits = [], []
    for index, narration in enumerate(item["scenes"], 1):
        audio = folder / f"audio-{index:02d}.mp3"
        gTTS(text=narration, lang="en", tld="com").save(str(audio))
        rendered = render_dir / f"scene-{index:02d}.png"
        if not rendered.exists():
            raise RuntimeError(f"Blender did not produce expected 3D render: {rendered}")
        frame = folder / f"scene-{index:02d}.jpg"
        make_frame(rendered, narration, index, len(item["scenes"]), frame, size, is_short)
        segment = folder / f"segment-{index:02d}.mp4"
        w, h = size
        vf = (
            f"zoompan=z='min(zoom+0.00018,1.06)':"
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
    (folder / "IMAGE-CREDITS.json").write_text("[]", encoding="utf-8")
    (folder / "VISUAL-RENDER-INFO.txt").write_text(
        "Visuals: procedural 3D historical dioramas rendered with Blender. "
        "These are illustrative reconstructions, not archival footage or photoreal scans.\n"
        "Review historical accuracy and visual interpretation before publication.\n",
        encoding="utf-8",
    )
    (folder / "UPLOAD-INFO.txt").write_text(
        f"TITLE: {item['title']}\n\nDESCRIPTION:\n{item['description']}\n\n"
        "SOURCES TO VERIFY:\n" +
        "\n".join(f"- {s}" for s in item.get("sources_to_verify", [])) +
        "\n\nFact-check claims and review illustrative 3D reconstructions before publication.\n",
        encoding="utf-8",
    )
    return output


def get_youtube_credentials():
    """Validate/refresh OAuth before spending time generating and rendering videos."""
    token_raw = os.environ.get("YOUTUBE_TOKEN_JSON")
    if not token_raw:
        raise RuntimeError("YOUTUBE_TOKEN_JSON GitHub Secret is missing. Re-authorize YouTube and update this secret.")
    try:
        credentials = Credentials.from_authorized_user_info(json.loads(token_raw), SCOPES)
        if credentials.expired and credentials.refresh_token:
            credentials.refresh(Request())
        if not credentials.valid:
            raise RuntimeError("YouTube OAuth credentials are invalid or expired.")
        return credentials
    except Exception as exc:
        message = str(exc)
        if "invalid_grant" in message or "Token has been expired or revoked" in message:
            raise RuntimeError(
                "YOUTUBE_TOKEN_JSON is REVOKED/EXPIRED (Google invalid_grant). "
                "Re-authorize the YouTube channel and replace the GitHub Actions secret "
                "YOUTUBE_TOKEN_JSON with the newly generated full token JSON. "
                "No videos were rendered or uploaded in this run."
            ) from exc
        raise RuntimeError(f"Could not validate YOUTUBE_TOKEN_JSON: {message}") from exc


def upload_scheduled(video_path, item, is_short, publish_at, credentials):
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
    # Fail before Gemini/Blender work if YouTube OAuth is broken.
    youtube_credentials = get_youtube_credentials()
    print("YouTube OAuth credentials validated successfully.")
    package = generate_daily_package()
    now_et = datetime.now(ET)
    run_folder = ROOT / now_et.strftime("%Y%m%d-%H%M%S")
    run_folder.mkdir(parents=True, exist_ok=True)
    (run_folder / "content-package.json").write_text(json.dumps(package, indent=2), encoding="utf-8")

    shorts = sorted(package["series_episodes"], key=lambda x: x["episode_number"])
    if len(package["long_forms"]) != 1 or len(shorts) != 2:
        raise RuntimeError("Daily package must contain one long video and two Shorts.")
    items = [("long", package["long_forms"][0]), ("short", shorts[0]), ("short", shorts[1])]

    uploads = []
    upload_limit_hit = False
    for index, (kind, item) in enumerate(items, 1):
        video_path = render_motion_video(item, run_folder / f"{kind}-{index}", kind == "short")
        # Rendering can take hours. Choose a future slot only after this file is ready,
        # so publishAt is never stale by the time the upload reaches YouTube.
        slot_hour = PUBLISH_SLOTS[index - 1][1]
        now_et = datetime.now(ET)
        publish_at = now_et.replace(hour=slot_hour, minute=0, second=0, microsecond=0)
        if publish_at <= now_et + timedelta(minutes=30):
            publish_at += timedelta(days=1)
        result = {"kind": kind, "title": item["title"], "video_file": str(video_path)}
        if upload_limit_hit:
            result["upload_status"] = "not_attempted_due_to_youtube_daily_limit"
        else:
            try:
                uploaded = upload_scheduled(video_path, item, kind == "short", publish_at, youtube_credentials)
                result.update(uploaded)
                result["upload_status"] = "scheduled"
            except Exception as exc:
                message = str(exc)
                result["upload_status"] = "failed"
                result["error"] = message[:1500]
                if "uploadLimitExceeded" in message or "exceeded the number of videos" in message:
                    result["upload_status"] = "blocked_by_youtube_daily_upload_limit"
                    upload_limit_hit = True
                    print("YouTube upload limit reached; remaining videos will be rendered but not uploaded.")
                else:
                    print(f"Upload failed for {item['title']}: {message}")
        uploads.append(result)
        # Persist each result immediately so successful video IDs are not lost.
        (run_folder / "UPLOAD-RESULTS.json").write_text(json.dumps(uploads, indent=2), encoding="utf-8")

    scheduled_count = sum(1 for item in uploads if item.get("upload_status") == "scheduled")
    print(f"Daily batch complete: {len(items)} rendered; {scheduled_count} scheduled.")
    print("Verify facts and image licenses before publication. Scheduled uploads remain private until publishAt.")


if __name__ == "__main__":
    main()
