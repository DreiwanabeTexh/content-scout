# Content Scout

Paste a link to a long video. Get its full transcript and an **idea file** you can give to any AI, which then suggests your next video: similar content, a different perspective, or both.

It runs on your own computer. It is free, needs no account, and works without an API key.

## Start it (Windows)

1. Install [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org/) 20 or newer:
   ```powershell
   winget install astral-sh.uv
   winget install OpenJS.NodeJS.LTS
   ```
2. Download this project and double-click `start.bat`. Your browser opens the app.

On Mac or Linux (not tested yet): `uv run python -m app.main`

## Use it

1. Paste a video link, or use a video or audio file from your computer.
2. Choose what you want back, and add your niche, target length and language.
3. Read the transcript if you like. Long videos are split into parts, and you can search for a word.
4. Press **Download idea file**, then attach it to a new chat with ChatGPT, Claude, Gemini or any other AI.

The idea file holds the instructions, the video's details and the whole transcript. It asks for a summary, the main claims, why the video holds attention, what it leaves out, and five ideas with hooks and outlines. It also tells the AI to stay original and never rewrite the source script.

To change what it asks for, edit the text files in `prompts/`.

## Summaries inside the app (optional)

Copy `.env.example`, name the copy `.env`, add one API key (Gemini, Claude or OpenAI), and restart the app. The transcript is then sent to that company, which may charge you. Without a key, nothing is sent to any AI.

## What works

| Source | Status |
|---|---|
| YouTube | Works, and uses captions when there are any |
| Facebook public videos | Works. There are usually no captions, so the app transcribes the sound |
| Vimeo, Dailymotion | Blocked by the site when tested. Use a file instead |
| Other sites | May work if [yt-dlp supports them](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md) |
| Private or login-only videos | Not supported |

**When there are no captions**, your computer transcribes the speech. The first time downloads a 1.6 GB speech model. On an 8-core Ryzen 7 5700X, one hour of video takes about 20 minutes. The "Quick" option takes about half that time, but it makes many mistakes in Tagalog.

**If links stop working,** open `start.bat` again and press Y to update the downloader. Video sites change often.

## Please use it fairly

Use it to study videos, not to copy them. Some sites' terms do not allow downloading, even for research, so check the rules that apply to you. Transcripts belong to their creators: do not republish them.

## For developers

```powershell
uv sync
uv run pytest
uv run python -m app.cli "VIDEO_LINK" --mode different --language Taglish
```

Python and FastAPI, plain HTML, CSS and JavaScript, [yt-dlp](https://github.com/yt-dlp/yt-dlp) and [faster-whisper](https://github.com/SYSTRAN/faster-whisper). MIT license. The font, Schibsted Grotesk, uses the SIL Open Font License. The drawings are [Open Doodles](https://www.opendoodles.com) by Pablo Stanley (CC0), and the icons are [Phosphor](https://phosphoricons.com) (MIT). Design notes are in `DESIGN.md`.
