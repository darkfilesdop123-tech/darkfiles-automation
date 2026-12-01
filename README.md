# Mystery Ledger — daily video automation

This repository now includes a daily production workflow targeting:
- **3 long-form videos per day**, each 8–12 minutes, 16:9.
- **3 YouTube Shorts per day**, 9:16.
- **42 total videos per week** (21 long-form + 21 Shorts). Ten of the weekly Shorts form a connected 10-part Roanoke mystery series; the remaining 11 Shorts are standalone stories.
- US Eastern publishing slots: long-form at 10 AM, 1 PM and 6 PM; Shorts at 12 PM, 5 PM and 8 PM.

The channel niche is documented American history, lesser-known historical events, and evidence-based historical mysteries. Scripts are English-language and aimed at a US audience.

## What the daily workflow does

1. Gemini generates three distinct long-form scripts and three Shorts scripts for the day. Long-form scripts target 18 scenes of 65–85 spoken words; Shorts target six concise scenes.
2. The ten-episode Roanoke series is distributed over the week, with standalone Shorts filling the remaining daily slots.
3. gTTS creates narration. Wikimedia Commons is searched for scene-matched archival imagery, with attribution metadata saved.
4. Pillow builds scene cards and FFmpeg applies slow Ken Burns camera movement to add motion to archival stills.
5. The workflow uploads six videos and sets a future `publishAt` time. YouTube keeps scheduled videos private until the scheduled release time, then makes them public.
6. The workflow saves videos, scripts, source suggestions, upload details and image-credit metadata as an artifact for 14 days.

## Important visual limitation

The current renderer creates **cinematic 2.5D motion from still images** (slow zoom/pan and scene cards). It is **not genuine 3D animation**. Full 3D scenes require a separate Blender/3D-rendering pipeline and significantly more compute.

## Required GitHub Actions secrets

In **Repository Settings → Secrets and variables → Actions**, configure:

- `GEMINI_API_KEY` — Google Gemini API key.
- `YOUTUBE_TOKEN_JSON` — OAuth user token JSON for the YouTube channel, with the `youtube.upload` scope.

The token must include a refresh token for unattended runs. Re-authorize it if the refresh token is missing, revoked, or expired. Never commit API keys, OAuth tokens, or client secrets.

## Run it

1. Enable GitHub Actions for the repository.
2. Open **Actions → Mystery Ledger Daily Production**.
3. Select **Run workflow** for a manual run, or let the daily schedule trigger it.
4. Download the `mystery-ledger-daily-package` artifact from the completed run.
5. Review historical claims, sources and image licenses. The videos are scheduled public automatically; cancel or change the scheduled publish time if editorial review is not complete.

The workflow starts at 09:00 UTC. GitHub scheduled workflows are best-effort and may be delayed. Publishing slots are calculated in the `America/New_York` timezone, including daylight-saving changes. If the workflow starts too late to meet a slot, that slot is moved to the next day.

## Monetization, policy and reliability notes

- **No workflow can guarantee virality, subscribers, views, revenue, or fast monetization.** Track click-through rate, first-30-second retention, average view duration, returning viewers, subscribers gained, likes and comments in YouTube Analytics and adjust topics/packaging from actual audience response.
- High volume alone does not help monetization. Every upload must provide original narration, substantive research, distinct storytelling and meaningful editorial value. Repetitive, mass-produced or low-value templated videos can fail YouTube monetization review.
- Gemini's suggested sources are leads, not verified citations. Fact-check every claim against primary sources or reputable historical institutions before publication.
- Wikimedia Commons file metadata is saved in each video's `IMAGE-CREDITS.json`. Verify each file's license and attribution requirements; Commons files do not all share the same license.
- The current pipeline does not add YouTube Shopping product tags. Product tagging depends on channel/country eligibility and YouTube Shopping access; affiliate links require approved programs and clear disclosures.
- Three 8–12 minute videos plus three Shorts daily is a substantial workload. GitHub Actions execution limits, Gemini quotas, YouTube upload quotas, network failures and rendering time can prevent a batch from completing. Check run logs and artifacts every day.
- YouTube scheduled uploads remain private until their publish time. This workflow schedules public release; it does not wait for a human approval step.
- Generated files are saved under `output/<run timestamp>/` and retained as workflow artifacts for 14 days.

## Existing weekly entry point

`main.py` and `content_pipeline.py` are retained for the earlier weekly package/manual workflow. The daily GitHub Actions schedule runs `daily_batch.py`.
