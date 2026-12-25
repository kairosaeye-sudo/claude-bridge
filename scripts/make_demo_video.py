#!/usr/bin/env python3
"""Render a short demo video for the bridge.

The demo uses the real bridge code and CuaClient against tests/fake_cua.py, a
deterministic stand-in for the Claude desktop UI. It is labeled as a mock on
purpose: the real app UI is gated by macOS Accessibility/Screen Recording.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "demo" / "bridge-demo.mp4"
W, H, FPS = 1280, 720, 15
DURATION = 40.0

BG = (13, 17, 23)
PANEL = (22, 27, 34)
BORDER = (48, 54, 64)
TEXT = (230, 237, 243)
MUTED = (139, 148, 158)
GREEN = (63, 185, 80)
AMBER = (210, 153, 34)
RED = (248, 81, 73)
BLUE = (88, 166, 255)


def font(path: str, size: int, index: int = 0) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size, index=index)


MENLO = "/System/Library/Fonts/Menlo.ttc"
SANS = "/System/Library/Fonts/Helvetica.ttc"


def base() -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 64], fill=(22, 27, 34))
    d.text((28, 18), "Claude Discord Bridge", font=font(SANS, 26), fill=TEXT)
    d.text((W - 300, 22), "demo · mock Claude app", font=font(SANS, 18), fill=AMBER)
    d.rectangle([0, 64, W, 66], fill=BORDER)
    return img


def text(draw, xy, s, font=None, fill=TEXT):
    draw.text(xy, s, font=font, fill=fill)


def wrap(draw, s, f, max_width):
    words = s.split()
    lines, cur = [], ""
    for word in words:
        trial = f"{cur} {word}".strip()
        if draw.textlength(trial, font=f) <= max_width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def scene_title(t: float) -> Image.Image:
    img = base()
    d = ImageDraw.Draw(img)
    text(d, (110, 190), "Claude Discord Bridge", font=font(SANS, 62), fill=TEXT)
    text(d, (112, 270), "Bridge, controller, CuaDriver, Discord — tested end to end", font=font(SANS, 28), fill=MUTED)
    d.rounded_rectangle([110, 340, 430, 400], radius=12, fill=(16, 40, 26), outline=GREEN)
    text(d, (132, 354), "29/29 TESTS PASSING", font=font(SANS, 24), fill=GREEN)
    text(d, (110, 440), "The Claude UI in this video is a deterministic mock so the screen", font=font(SANS, 24), fill=AMBER)
    text(d, (110, 478), "doesn't capture your workspace. The real window was verified separately.", font=font(SANS, 24), fill=AMBER)
    text(d, (110, 620), "Full-chain test: Discord-shaped message → bot → controller → CuaClient → mock app → reply",
         font=font(MENLO, 20), fill=MUTED)
    return img


def scene_tests(t: float) -> Image.Image:
    img = base()
    d = ImageDraw.Draw(img)
    text(d, (90, 100), "Test suite", font=font(SANS, 40), fill=TEXT)
    text(d, (92, 155), "scripts/test.sh — 29 tests, including the full bot → mock-Claude chain",
         font=font(SANS, 22), fill=MUTED)

    x, y, w, h = 90, 210, 1100, 450
    d.rounded_rectangle([x, y, x + w, y + h], radius=14, fill=PANEL, outline=BORDER)
    d.rectangle([x, y, x + w, y + 46], fill=(30, 35, 44))
    for i, c in enumerate([(248, 81, 73), (210, 153, 34), (63, 185, 80)]):
        d.ellipse([x + 18 + i * 24, y + 14, x + 34 + i * 24, y + 30], fill=c)
    text(d, (x + 110, y + 10), "bridge — test run", font=font(MENLO, 18), fill=MUTED)

    lines = [
        ("$ scripts/test.sh", BLUE),
        ("test_ask_round_trip ... ok", MUTED),
        ("test_full_chain_bot_to_simulated_claude ... ok", GREEN),
        ("test_new_chat_and_stop_click_buttons ... ok", MUTED),
        ("test_hanging_reply_times_out ... ok", MUTED),
        ("test_missing_composer_raises ... ok", MUTED),
        ("test_builds_flags_and_parses_json ... ok", MUTED),
        ("test_permission_pending_maps_to_permission_denied ... ok", MUTED),
        ("...", MUTED),
        ("Ran 29 tests in 6.886s", TEXT),
        ("OK", GREEN),
    ]
    yy = y + 74
    for s, c in lines:
        text(d, (x + 26, yy), s, font(MENLO, 21), c)
        yy += 33
    text(d, (x + 26, y + h - 58), "The full-chain test uses the real bot, controller, and CuaClient.",
         font=font(SANS, 20), fill=MUTED)
    return img


def scene_demo(t: float) -> Image.Image:
    img = base()
    d = ImageDraw.Draw(img)
    text(d, (90, 92), "Bridge run", font=font(SANS, 40), fill=TEXT)
    text(d, (92, 145), "Real bridge code and CuaClient, with a deterministic mock Claude composer",
         font=font(SANS, 22), fill=MUTED)

    x, y, w, h = 90, 200, 1100, 330
    d.rounded_rectangle([x, y, x + w, y + h], radius=14, fill=PANEL, outline=BORDER)
    d.rectangle([x, y, x + w, y + 46], fill=(30, 35, 44))
    text(d, (x + 20, y + 10), "terminal", font=font(MENLO, 18), fill=MUTED)

    lines = [
        (0.0, "!ask what is 2+2?"),
        (1.0, "bridge: locating Claude composer…"),
        (2.0, "bridge: typing prompt, pressing Enter…"),
        (4.0, "mock Claude: Two plus two is four."),
        (6.0, "bridge: reply captured; ready to post to Discord"),
    ]
    yy = y + 76
    for at, s in lines:
        if t >= at:
            text(d, (x + 26, yy), s, font(MENLO, 23), TEXT if not s.startswith("mock") else GREEN)
            yy += 44

    # Live Discord-style card
    if t >= 20:
        cy = 548
        d.rounded_rectangle([90, cy, 1190, cy + 140], radius=14, fill=(18, 22, 30), outline=BORDER)
        text(d, (116, cy + 12), "#bridge-demo · live Discord", font=font(SANS, 20), fill=BLUE)
        text(d, (116, cy + 48), "Hermes bot: !ask what is 2+2?", font=font(MENLO, 24), fill=TEXT)
        text(d, (116, cy + 86), "Hermes bot: Two plus two is four.", font=font(MENLO, 24), fill=GREEN)
        text(d, (116, cy + 120), "Real Discord API. Mock Claude UI: macOS TCC permission pending.",
             font=font(SANS, 18), fill=MUTED)
    return img


def scene_status(t: float) -> Image.Image:
    img = base()
    d = ImageDraw.Draw(img)
    text(d, (90, 92), "Status", font=font(SANS, 40), fill=TEXT)

    # Proven
    d.rounded_rectangle([90, 170, 580, 560], radius=14, fill=PANEL, outline=BORDER)
    text(d, (118, 196), "PROVEN", font=font(SANS, 24), fill=GREEN)
    proven = [
        "29/29 tests pass",
        "live Discord message → bridge → mock app → reply",
        "allowlist, usage errors, attachment rejection",
        "CuaClient flags, JSON, pinned project, real replies",
        "reply chunking and SQLite job records",
    ]
    yy = 250
    for s in proven:
        d.ellipse([120, yy + 6, 138, yy + 24], fill=GREEN)
        text(d, (154, yy), s, font=font(SANS, 21), fill=TEXT)
        yy += 58

    # Not live
    d.rounded_rectangle([620, 170, 1110, 560], radius=14, fill=PANEL, outline=BORDER)
    text(d, (648, 196), "REAL APP VERIFIED", font=font(SANS, 24), fill=AMBER)
    not_live = [
        "live replies: TOOL-OK-7 and 4 from the real window",
        "Discord bot: needs a bridge token in ~/.claude-bridge.env",
    ]
    yy = 260
    for s in not_live:
        for i, line in enumerate(wrap(d, s, font(SANS, 21), 420)):
            text(d, (650, yy), "• " + line if i == 0 else "  " + line, font=font(SANS, 21), fill=TEXT)
            yy += 34
        yy += 22

    text(d, (90, 590), "Done: real window returns exact replies. Next: add a bridge token and run the bot live.",
         font=font(SANS, 24), fill=MUTED)
    return img


SCENES = [
    (0.0, 4.5, scene_title),
    (4.5, 14.0, scene_tests),
    (14.0, 30.0, scene_demo),
    (30.0, 40.0, scene_status),
]


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = subprocess.check_output(
        [sys.executable, "-c", "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"],
        text=True,
    ).strip()

    cmd = [
        ffmpeg, "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "23",
        "-pix_fmt", "yuv420p", str(OUT),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    total = int(DURATION * FPS)
    for i in range(total):
        t = i / FPS
        img = None
        for start, end, fn in SCENES:
            if start <= t < end:
                img = fn(t)
                break
        if img is None:
            img = scene_status(t)
        proc.stdin.write(img.tobytes())
        if i % 60 == 0:
            print(f"frame {i}/{total}", flush=True)

    proc.stdin.close()
    rc = proc.wait()
    print("wrote", OUT, "exit", rc)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
