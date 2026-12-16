#!/usr/bin/env python3
"""Download licensed instrumental music, or render a separate new background mix.
No paid API. Never use an existing mixed MP3 as --dry.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import urllib.request
import urllib.parse

ROOT = Path(__file__).resolve().parents[1]
MUSIC = ROOT / "music" / "production"
BASE = "https://incompetech.com/music/royalty-free/"
TRACKS = {
    "B02": ("USUAN1700064", "Teddy Bear Waltz"),
    "B03": ("USUAN1100532", "Dreamy Flashback"),
    "B04": ("USUAN1100425", "Bumbly March"),
}
LICENSE = "https://creativecommons.org/licenses/by/4.0/"

def run(*args):
    subprocess.run([str(x) for x in args], check=True)

def duration(path):
    value = subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "a:0",
         "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        text=True).strip()
    seconds = float(value)
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError(f"Bad audio duration: {path}")
    return seconds

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "NewYear-audio-production/1.0"})
    with urllib.request.urlopen(req, timeout=60) as response:
        return response.read()

def fetch():
    MUSIC.mkdir(parents=True, exist_ok=True)
    catalog = json.loads(get(BASE + "pieces.json"))
    if isinstance(catalog, dict):
        rows = catalog.get("pieces", catalog.get("data", list(catalog.values())))
    else:
        rows = catalog
    if isinstance(rows, dict):
        rows = list(rows.values())
    records = []
    for key, (isrc, title) in TRACKS.items():
        matches = [r for r in rows if isinstance(r, dict) and str(r.get("isrc","")).upper() == isrc]
        if len(matches) != 1:
            raise RuntimeError(f"Expected one official catalog entry: {isrc}")
        row = matches[0]
        if row.get("title","").casefold() != title.casefold():
            raise RuntimeError(f"Unexpected title for {isrc}")
        filename = row["filename"]
        if Path(filename).name != filename or not filename.lower().endswith(".mp3"):
            raise RuntimeError(f"Unexpected filename: {filename}")
        url = BASE + "mp3-royaltyfree/" + urllib.parse.quote(filename)
        target = MUSIC / (key + ".mp3")
        temporary = MUSIC / (key + ".part.mp3")
        try:
            data = get(url)
            if not 10000 < len(data) < 40000000:
                raise RuntimeError("Unexpected audio size")
            temporary.write_bytes(data)
            seconds = duration(temporary)
            run("ffmpeg", "-v", "error", "-xerror", "-i", temporary, "-f", "null", "-")
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
        records.append(dict(id=key, title=title, isrc=isrc, author="Kevin MacLeod",
                            source=BASE+"index.html?isrc="+isrc, download=url, license=LICENSE,
                            seconds=seconds, sha256=hashlib.sha256(data).hexdigest(),
                            listening_review="PENDING"))
    (MUSIC / "SOURCES.json").write_text(json.dumps(records, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print("Downloaded and decoded 3/3. Human listening review still required.")

def mix(args):
    dry = Path(args.dry)
    out = Path(args.out)
    if dry.resolve() == out.resolve() or out.exists():
        raise ValueError("Choose a new output file; never overwrite existing audio")
    total = duration(dry)
    cues = json.loads(Path(args.cues).read_text(encoding="utf-8"))
    if not isinstance(cues, list) or not cues:
        raise ValueError("Actual, nonempty cue list required")
    inputs = []
    filters = []
    previous_end = 0.0
    for i, cue in enumerate(sorted(cues, key=lambda x: x["start"]), 1):
        key = cue["track"]
        if key == "B01":
            if not args.b01:
                raise ValueError("Supply the original B01 instrumental")
            source = Path(args.b01)
        elif key in TRACKS:
            source = MUSIC / (key + ".mp3")
        else:
            raise ValueError(f"Unknown track: {key}")
        start, end = float(cue["start"]), float(cue["end"])
        offset = float(cue.get("offset",0))
        gain = float(cue.get("gain_db",-18))
        if not all(math.isfinite(x) for x in (start,end,offset,gain)):
            raise ValueError("Non-finite cue")
        if not 0 <= previous_end <= start < end <= total + 0.001 or offset < 0:
            raise ValueError(f"Invalid/overlapping cue {cue}")
        if not -40 <= gain <= -6:
            raise ValueError("Unsafe background gain")
        seconds = end - start
        if seconds + offset > duration(source) + 0.02:
            raise ValueError(f"Split {key} into musical phrases; no hard looping: {cue}")
        fade = min(float(cue.get("fade",0.7)),seconds/2)
        if not math.isfinite(fade) or fade < 0.05:
            raise ValueError("Invalid fade")
        previous_end = end
        inputs.extend(["-i", str(source)])
        filters.append(
            f"[{i}:a]atrim=start={offset:.6f}:duration={seconds:.6f},"
            "asetpts=PTS-STARTPTS,aformat=sample_rates=48000:channel_layouts=stereo,"
            f"loudnorm=I=-18:TP=-3:LRA=11,aresample=48000,volume={gain:.2f}dB,"
            f"afade=t=in:st=0:d={fade:.6f},"
            f"afade=t=out:st={seconds-fade:.6f}:d={fade:.6f},"
            f"adelay={round(start*1000)}:all=1[b{i}]")
    labels = "".join(f"[b{i}]" for i in range(1,len(cues)+1))
    filters.append(f"{labels}amix=inputs={len(cues)}:normalize=0:dropout_transition=0,apad,atrim=duration={total:.6f}[bg]")
    filters.append("[0:a]aformat=sample_rates=48000:channel_layouts=stereo[dry]")
    filters.append("[dry][bg]amix=inputs=2:duration=first:normalize=0:dropout_transition=0,alimiter=limit=0.89:level=0:latency=1[mix]")
    out.parent.mkdir(parents=True,exist_ok=True)
    run("ffmpeg","-v","error","-n","-i",dry,*inputs,"-filter_complex",";".join(filters),
        "-map","[mix]","-ar","48000","-c:a","pcm_s24le",out)
    print("Preview only; verify speech, cue placement, loudness, mono, and listening before release.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action",required=True)
    sub.add_parser("fetch")
    p = sub.add_parser("mix")
    p.add_argument("--dry",required=True,help="Clean dialogue/SFX/song mix with NO old background")
    p.add_argument("--cues",required=True)
    p.add_argument("--b01")
    p.add_argument("--out",required=True)
    p.add_argument("--confirm-dry",action="store_true",help="Confirm source has no previous background")
    args = parser.parse_args()
    if args.action == "fetch":
        fetch()
    elif not args.confirm_dry:
        parser.error("Verify dry source and add --confirm-dry")
    else:
        mix(args)
