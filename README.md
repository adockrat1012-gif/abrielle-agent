# 🐾 Abrielle: social media agent

Posts Siberian cat tips, facts, kitten diaries and "meet the family" stories for
[Abrielle](https://www.abrielle.co.za), in the look of the website.

Every second day, around 11:00 (South African time). Photo posts and reels take turns, never both on one day:

| Day | What goes out |
|---|---|
| **Photo day** | Feed post (Instagram and Facebook) + Instagram story |
| **Reel day** | About 10 seconds of real video, no photos (Instagram and Facebook) + the same video as Instagram story |

It also makes a photo post on the day itself for South African holidays and cat days (`calendar_sa.py`).

## How it works

1. **06:00** – GitHub Actions (`.github/workflows/post.yml`) makes the post and saves it in `posts/<date>/`.
2. **07:00** – a scheduled Claude task emails the owner the plan for the day, what to film and how the page is
   growing (`PLAN_EMAIL.md`).
3. **About 11:00** – a scheduled Claude task checks the pictures, publishes through Composio and answers
   new comments and messages. Its full instructions are in `SCHEDULED_TASK.md`.

## Our own videos and photos

Drop them in the private Google Drive folder "Abrielle - Send videos and photos here". What to film is in
`FILMING_GUIDE.md`. On reel days the task edits the oldest unused video; raw videos never go into this public
repo. A video with "viral song" in its name is edited without music and handed back, so a trending song can be
added in the Instagram app. On a reel day without any video, a photo post goes out instead.

## Pictures

`photos/` holds 142 of Abrielle's own Siberians from the website; `library.json` says where each cat's
face is so it is never cut off. The least recently used photo is always picked next.

Optional extra: add a repository secret `PIXABAY_API_KEY` and one photo per post, and clips for
reel days without a video of ours, may come from Pixabay, only when tagged as a Siberian cat. Kitten posts and named cats always use our own.

- **Never use a picture again:** add its id to `posts/blocked_photos.json`.
- **Add a photo:** put it in a `photos/` group folder and add a line to `library.json`
  (`"face": [x, y, width]`, each from 0 to 1).

## Changing things

- Days, start date, accounts: `config.yaml`
- Topics, tips, captions, hashtags: `abrielle_agent/content.py`
- Words that may never be posted: `BANNED` in `abrielle_agent/wording.py`
- Pause everything: switch off the two scheduled Claude tasks at claude.ai/code/routines.

Everything runs in the cloud. No computer has to be on.

## On your own computer

```bash
pip install -r requirements.txt                  # also needs ffmpeg
python -m abrielle_agent plan --days 60          # see what is coming
python -m abrielle_agent generate --force        # make today's post
python -m abrielle_agent look clip.mov            # see the moments in a clip
python -m abrielle_agent reel clip.mov --hook "Ordered a dumpling." "Got a kitten." --opener "First caption line"
python -m unittest discover -s tests -t .        # checks two years of posts for repeats
```

Fonts: Fraunces and Readex Pro (SIL Open Font License, see `fonts/`). Photos and logo © Abrielle.
