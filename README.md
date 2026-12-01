# Mystery Ledger — weekly video automation

This repository generates a weekly package for the English-language **Mystery Ledger** YouTube channel:
- **1 long-form video** (target 8–12 minutes, 16:9 landscape)
- **3 independent YouTube Shorts** (vertical 9:16, each a different documented historical story)

The niche remains documented American history, lesser-known historical events, and evidence-based historical mysteries. The long-form story and three Shorts are generated as separate story ideas; the Shorts are not clips cut from the long video.

## What the workflow does

1. Gemini creates the four story scripts, titles, descriptions, visual search phrases, and suggested research sources.
2. gTTS creates English narration for every scene.
3. Wikimedia Commons is searched for scene-matched images. If no suitable image is found, the renderer creates a designed fallback background.
4. Pillow builds the visual scenes and FFmpeg renders the 16:9 long video and three 9:16 Shorts.
5. The workflow uploads all four videos to YouTube with **PRIVATE** visibility.
6. GitHub Actions stores the MP4s, content package, upload details, and image attribution metadata as a downloadable artifact for 14 days.

## Required GitHub Actions secrets

In **Repository Settings → Secrets and variables → Actions**, configure:

- `GEMINI_API_KEY` — Google Gemini API key.
- `YOUTUBE_TOKEN_JSON` — OAuth user token JSON for the YouTube channel, with the `youtube.upload` scope.

The token must include a refresh token for unattended runs. Re-authorize it if the refresh token is missing, revoked, or expired. Never commit API keys, OAuth tokens, or client secrets to this repository.

## Run it

1. Enable GitHub Actions for the repository.
2. Open **Actions → Mystery Ledger Weekly Video Package**.
3. Select **Run workflow** to start a manual run, or let the Sunday schedule trigger it.
4. Open the completed run and download the `mystery-ledger-weekly-package` artifact.
5. Review all four private YouTube uploads, scripts, suggested sources, and image credits before changing visibility to Public or scheduling publication.

## Important editorial and technical notes

- All uploads are intentionally **PRIVATE**. This automation does not make videos public.
- Gemini-generated source suggestions are not independently verified. Fact-check every historical claim against primary sources or reputable historical institutions before publication.
- Wikimedia Commons file metadata is saved under each video folder in `IMAGE-CREDITS.json`. Verify the specific file's license and attribution requirements before publication; not every Commons file has identical terms.
- gTTS, Gemini model availability, API quotas, YouTube upload quotas, and GitHub Actions availability can change.
- Rendering four videos can take a while. The workflow timeout is 120 minutes; unusually long renders or API failures may still require a rerun.
- The scheduled workflow is best-effort, not guaranteed. Check the Actions run history.
- Generated files are saved under `output/<run timestamp>/` and retained as workflow artifacts for 14 days.
