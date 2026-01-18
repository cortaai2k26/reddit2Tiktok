import os
import re
import json
import time
import asyncio
from pathlib import Path
from datetime import datetime

import praw
from dotenv import load_dotenv
import edge_tts



SUBREDDITS = [
    "BestofRedditorUpdates",
    "TwoHotTakes",
    "AmItheAsshole",
    "relationship_advice",
    "relationships",
    "offmychest",
    "TrueOffMyChest",
    "confession",
    "pettyrevenge",
    "ProRevenge",
    "MaliciousCompliance",
    "RelatosDoReddit",
]

VOICE = "pt-BR-FranciscaNeural" 
RATE = "-5%"
PITCH = "+0Hz"

OUTPUT_DIR = Path("audios")
STATE_FILE = Path("state_seen.json")

MAX_POSTS_PER_SUB = 3
MIN_CHARS = 400 
MAX_CHARS = 8000
SLEEP_BETWEEN_REQUESTS = 1.2  # respeitar rate limit com folga


def clean_text(t: str) -> str:
    t = re.sub(r"http\S+", "", t)
    t = re.sub(r"\[(.*?)\]\((.*?)\)", r"\1", t)  # [texto](link) -> texto
    t = re.sub(r"[*_>`#\-]{1,}", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()

def load_seen() -> set[str]:
    if STATE_FILE.exists():
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            return set(data.get("seen_ids", []))
        except Exception:
            return set()
    return set()

def save_seen(seen: set[str]) -> None:
    STATE_FILE.write_text(
        json.dumps({"seen_ids": sorted(seen)}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

async def tts_to_mp3(text: str, out_path: Path) -> None:
    communicate = edge_tts.Communicate(text, VOICE, rate=RATE, pitch=PITCH)
    await communicate.save(str(out_path))


def make_reddit() -> praw.Reddit:
    load_dotenv()
    cid = os.environ.get("REDDIT_CLIENT_ID")
    csec = os.environ.get("REDDIT_CLIENT_SECRET")
    ua = os.environ.get("REDDIT_USER_AGENT")

    if not cid or not csec or not ua:
        raise SystemExit(
            "Faltou configurar .env (REDDIT_CLIENT_ID, REDDIT_CLIENT_SECRET, REDDIT_USER_AGENT)."
        )

    reddit = praw.Reddit(
        client_id=cid,
        client_secret=csec,
        user_agent=ua,
    )
    reddit.read_only = True
    return reddit

def build_script_text(submission) -> str:
    title = clean_text(submission.title or "")
    body = clean_text(submission.selftext or "")
    if not body:
        body = "(Post com link — sem texto no corpo.)"

    text = f"Título: {title}\n\n{body}"
    text = text[:MAX_CHARS]
    return text

async def run():
    reddit = make_reddit()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    seen = load_seen()
    total = 0

    stamp = datetime.now().strftime("%Y-%m-%d")

    for sub_name in SUBREDDITS:
        subreddit = reddit.subreddit(sub_name)

        posts = subreddit.top(time_filter="day", limit=20)

        picked = 0
        for s in posts:
            if picked >= MAX_POSTS_PER_SUB:
                break

            if getattr(s, "over_18", False):
                continue

            body = (s.selftext or "").strip()
            if len(body) < MIN_CHARS:
                continue

            if s.id in seen:
                continue

            text = build_script_text(s)
            safe_title = re.sub(r"[^a-zA-Z0-9áàâãéèêíìîóòôõúùûçÁÀÂÃÉÈÊÍÌÎÓÒÔÕÚÙÛÇ _-]+", "", s.title)
            safe_title = re.sub(r"\s+", " ", safe_title).strip()[:60]
            filename = f"{stamp}_{sub_name}_{s.id}_{safe_title}".replace(" ", "_")

            out_mp3 = OUTPUT_DIR / f"{filename}.mp3"
            out_txt = OUTPUT_DIR / f"{filename}.txt"

            out_txt.write_text(text, encoding="utf-8")
            await tts_to_mp3(text, out_mp3)

            print(f"[OK] {sub_name} -> {out_mp3}")
            seen.add(s.id)
            picked += 1
            total += 1

            time.sleep(SLEEP_BETWEEN_REQUESTS)


        time.sleep(SLEEP_BETWEEN_REQUESTS)

    save_seen(seen)
    print(f"\nFinalizado. Novos áudios gerados: {total}")

if __name__ == "__main__":
    asyncio.run(run())
