#!/usr/bin/env python3
"""Turn scripts/*.json into episodes/*.mp3 with Taiwanese Mandarin and American English voices.

Each script is {"title", "description", "pub", "queue": [[kind, value], ...]} where kind is
  "zh"                 Taiwanese Mandarin (the teacher)
  "en" / "en-slow"     American English voice 1, normal / slow
  "en2" / "en2-slow"   American English voice 2 (second speaker in dialogues), normal / slow
  "pause"              silence, value in milliseconds

Designed to finish without anyone watching:
  * every synthesized segment is cached on disk (TTS_CACHE_DIR), so a run that is cut short
    or hits a flaky service resumes where it stopped instead of starting over;
  * short sentences are merged into one request, which means far fewer calls to the service;
  * a hung request times out, retries back off, and a run stops cleanly when the service keeps
    refusing or when its time budget (MAX_MINUTES) is used up; the next scheduled run continues;
  * only scripts from the last MAX_AGE_DAYS days are built, so stale scripts never block today's.

`--pending` prints how many scripts still need audio (stdlib only, used by the workflow).
Requires: ffmpeg, pip install edge-tts numpy
"""
import asyncio
import datetime
import glob
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
import wave

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(root)

SR = 24000
START = time.time()
MAX_MINUTES = float(os.environ.get("MAX_MINUTES", "30"))
DEADLINE = START + MAX_MINUTES * 60
MAX_AGE_DAYS = int(os.environ.get("MAX_AGE_DAYS", "3"))
RETRIES = int(os.environ.get("TTS_RETRIES", "6"))
CACHE_DIR = os.environ.get("TTS_CACHE_DIR") or os.path.join(root, ".ttscache")

DEFAULT_VOICES = {"zh": "zh-TW-YunJheNeural", "en": "en-US-ChristopherNeural", "en2": "en-US-JennyNeural"}
DEFAULT_RATES = {"zh": "+0%", "en": "+0%", "en-slow": "-25%", "en2": "+0%", "en2-slow": "-25%"}
KINDS = ("zh", "en", "en-slow", "en2", "en2-slow")

np = None  # imported in main(), so that `--pending` needs nothing but the standard library


class Budget(Exception):
    pass


class SegmentFailed(Exception):
    pass


def tw_today():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date()


def stem_date(stem):
    try:
        return datetime.date.fromisoformat(stem[:10])
    except ValueError:
        return None


def load_manifest():
    if os.path.exists("audio-manifest.json"):
        return json.load(open("audio-manifest.json", encoding="utf-8"))
    return {}


def pending_scripts(manifest):
    """Scripts that are recent enough and have no up-to-date mp3, newest first."""
    today = tw_today()
    out = []
    for path in sorted(glob.glob("scripts/*.json"), reverse=True):
        stem = os.path.splitext(os.path.basename(path))[0]
        d = stem_date(stem)
        raw = open(path, "rb").read()
        digest = hashlib.sha256(raw).hexdigest()
        if manifest.get(stem) == digest and os.path.exists(f"episodes/{stem}.mp3"):
            continue
        if d and (today - d).days > MAX_AGE_DAYS:
            print("skipping stale script", stem, flush=True)
            continue
        out.append((stem, raw, digest))
    return out


# ---------------------------------------------------------------- text and synthesis

def split_text(text, base):
    if base == "zh":
        parts = re.findall(r"[^。！？!?；;\n]+[。！？!?；;]?", text)
    else:
        parts = re.findall(r"[^.!?]+[.!?]*\s*", text)
    parts = [p.strip() for p in parts if p.strip()]
    return parts or [text]


def chunk_text(text, base):
    """Few, longer requests: merge sentences up to a size limit."""
    limit = 90 if base == "zh" else 220
    if len(text) <= limit:
        return [text]
    sep = "" if base == "zh" else " "
    out, cur = [], ""
    for p in split_text(text, base):
        if cur and len(cur) + len(sep) + len(p) > limit:
            out.append(cur)
            cur = p
        else:
            cur = cur + sep + p if cur else p
    if cur:
        out.append(cur)
    return out


def silence(ms):
    return np.zeros(int(SR * ms / 1000), dtype=np.float32)


def decode(path):
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ar", str(SR), "-ac", "1", "-"],
        capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def cache_file(voice, rate, pitch, text):
    key = hashlib.sha1(f"{voice}|{rate}|{pitch}|{text}".encode("utf-8")).hexdigest()
    return os.path.join(CACHE_DIR, key + ".mp3")


async def synth(text, voice, rate, pitch):
    import edge_tts
    os.makedirs(CACHE_DIR, exist_ok=True)
    cp = cache_file(voice, rate, pitch, text)
    if os.path.exists(cp):
        try:
            arr = decode(cp)
            if arr.size >= SR * 0.1:
                return arr
        except Exception:
            pass
        os.unlink(cp)
    last = None
    for attempt in range(RETRIES):
        if time.time() > DEADLINE:
            raise Budget()
        tmp = cp[:-4] + ".tmp.mp3"
        try:
            await asyncio.wait_for(
                edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(tmp), timeout=60)
            arr = decode(tmp)
            if arr.size < SR * 0.1:
                raise RuntimeError("empty audio")
            os.replace(tmp, cp)
            await asyncio.sleep(0.3 + random.random() * 0.3)
            return arr
        except Budget:
            raise
        except Exception as e:  # service hiccup or hang: back off and retry
            last = e
            print(f"retry {attempt + 1}/{RETRIES}: {voice} {text[:20]!r}: {str(e)[:110]}", flush=True)
            if os.path.exists(tmp):
                os.unlink(tmp)
            await asyncio.sleep(min(40, 3 * 2 ** attempt) + random.random())
    # Edge keeps refusing this sentence: fall back to other voice sources so the episode still gets built.
    for name, fn in (("azure", _azure), ("gtts", _gtts)):
        tmp = cp[:-4] + ".tmp.mp3"
        try:
            await asyncio.get_running_loop().run_in_executor(None, fn, text, voice, rate, pitch, tmp)
            arr = decode(tmp)
            if arr.size < SR * 0.1:
                raise RuntimeError("empty audio")
            os.replace(tmp, cp)
            print(f"fallback {name} used for {text[:20]!r}", flush=True)
            return arr
        except Exception as e:
            last = f"{last} | {name}: {str(e)[:80]}"
            if os.path.exists(tmp):
                os.unlink(tmp)
    raise SegmentFailed(f"{text[:30]!r}: {last}")


def _azure(text, voice, rate, pitch, out):
    """Same neural voices through the official Azure Speech API (needs AZURE_SPEECH_KEY / AZURE_SPEECH_REGION)."""
    import urllib.request
    from xml.sax.saxutils import escape
    key, region = os.environ.get("AZURE_SPEECH_KEY"), os.environ.get("AZURE_SPEECH_REGION")
    if not key or not region:
        raise RuntimeError("no Azure key")
    lang = "-".join(voice.split("-")[:2])
    ssml = (f"<speak version='1.0' xml:lang='{lang}'><voice name='{voice}'>"
            f"<prosody rate='{rate}' pitch='{pitch}'>{escape(text)}</prosody></voice></speak>")
    req = urllib.request.Request(
        f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1", data=ssml.encode("utf-8"),
        headers={"Ocp-Apim-Subscription-Key": key, "Content-Type": "application/ssml+xml",
                 "X-Microsoft-OutputFormat": "audio-24khz-48kbitrate-mono-mp3", "User-Agent": "daily-learning-podcast"})
    with urllib.request.urlopen(req, timeout=60) as r:
        open(out, "wb").write(r.read())


def _gtts(text, voice, rate, pitch, out):
    """Last resort without any key: Google Translate voice (different timbre, no pitch control)."""
    from gtts import gTTS
    lang = "zh-TW" if voice.startswith("zh") else "en"
    slow = rate.startswith("-") and int(re.sub(r"[^0-9]", "", rate) or 0) >= 15
    gTTS(text=text, lang=lang, slow=slow).save(out)


def settings(script):
    voices = dict(DEFAULT_VOICES)
    voices.update(script.get("voices", {}))
    po = script.get("pitch", {})
    pitches = {"zh": po.get("zh", "+0Hz"), "en": po.get("en", "+0Hz"), "en2": po.get("en2", "+0Hz")}
    ro = script.get("rate", {})
    rates = dict(DEFAULT_RATES)
    rates.update({k: v for k, v in ro.items() if k in KINDS})
    if "en2" not in ro and "en" in ro:
        rates["en2"] = ro["en"]
    if "en2-slow" not in ro and "en-slow" in ro:
        rates["en2-slow"] = ro["en-slow"]
    return voices, pitches, rates


def kind_params(kind, voices, pitches, rates):
    if kind == "zh":
        return "zh", voices["zh"], rates["zh"], pitches["zh"]
    if kind in ("en2", "en2-slow"):
        return "en", voices["en2"], rates[kind], pitches["en2"]
    if kind in ("en", "en-slow"):
        return "en", voices["en"], rates[kind], pitches["en"]
    raise ValueError(f"unknown kind {kind!r}")


async def build_audio(script, out_mp3):
    voices, pitches, rates = settings(script)
    chunks = []
    for kind, value in script["queue"]:
        if kind == "pause":
            chunks.append(silence(value))
            continue
        base, voice, rate, pitch = kind_params(kind, voices, pitches, rates)
        parts = chunk_text(value, base)
        for part in parts:
            chunks.append(await synth(part, voice, rate, pitch))
            if len(parts) > 1:
                chunks.append(silence(250))
        chunks.append(silence(150))
    pcm = np.concatenate(chunks)
    pcm = pcm / max(1e-6, float(np.abs(pcm).max())) * 0.9
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "a.wav")
        with wave.open(wav, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((pcm * 32767).astype(np.int16).tobytes())
        fx = ""
        if script.get("fx") == "warm":
            fx = ("highpass=f=60,equalizer=f=110:width_type=h:width=120:g=2.5,"
                  "equalizer=f=260:width_type=q:width=1:g=1,"
                  "acompressor=threshold=0.12:ratio=2:attack=15:release=250:makeup=1.5,")
        elif script.get("fx") == "deep":
            fx = ("highpass=f=70,equalizer=f=110:width_type=h:width=120:g=4,"
                  "equalizer=f=260:width_type=q:width=1:g=1.5,equalizer=f=6500:width_type=h:width=3000:g=-2,"
                  "acompressor=threshold=0.09:ratio=3:attack=10:release=200:makeup=2,")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", wav, "-af", fx + "loudnorm=I=-16:TP=-1.5:LRA=11",
                        "-codec:a", "libmp3lame", "-b:a", "96k", "-ar", "44100", out_mp3], check=True)
    return len(pcm) / SR


# ---------------------------------------------------------------- main

def main():
    global np
    manifest = load_manifest()
    if "--pending" in sys.argv:
        n = len(pending_scripts(manifest))
        print("pending", n)
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as f:
                f.write(f"pending={n}\n")
        return

    import numpy
    np = numpy
    episodes = json.load(open("episodes.json", encoding="utf-8")) if os.path.exists("episodes.json") else []
    os.makedirs("episodes", exist_ok=True)
    built, failed, stopped = 0, [], ""
    consecutive_failures = 0
    for stem, raw, digest in pending_scripts(manifest):
        script = json.loads(raw.decode("utf-8"))
        out = f"episodes/{stem}.mp3"
        print("building", stem, flush=True)
        try:
            dur = asyncio.run(build_audio(script, out))
        except Budget:
            stopped = "time budget used up; the next scheduled run resumes from the segment cache"
            break
        except SegmentFailed as e:
            print("FAILED", stem, e, flush=True)
            failed.append(stem)
            consecutive_failures += 1
            if consecutive_failures >= 2:
                stopped = "the voice service keeps refusing; the next scheduled run will try again"
                break
            continue
        consecutive_failures = 0
        entry = {"id": stem, "title": script["title"], "description": script["description"],
                 "file": out, "duration": int(dur), "pub": script["pub"]}
        episodes = [e for e in episodes if e["id"] != stem] + [entry]
        manifest[stem] = digest
        built += 1
        json.dump(episodes, open("episodes.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        json.dump(manifest, open("audio-manifest.json", "w", encoding="utf-8"), indent=2)
    json.dump(episodes, open("episodes.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump(manifest, open("audio-manifest.json", "w", encoding="utf-8"), indent=2)
    subprocess.run([sys.executable, "tools/build_feed.py"], check=True)
    left = len(pending_scripts(manifest))
    print(f"episodes built: {built}  failed: {failed}  still pending: {left}  {stopped}")


main()
