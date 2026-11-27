"""Generate engaging, beginner-friendly Data & AI course carousels and render verified 1080x1350 PNG slides."""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
CURRICULUM_PATH = ROOT / "curriculum.json"
HISTORY_PATH = ROOT / "history.json"

IST = timezone(timedelta(hours=5, minutes=30))
DEFAULT_MODELS = [
    m.strip()
    for m in os.environ.get(
        "GEMINI_MODEL",
        "gemini-3.8-flash,gemini-3.7-flash,gemini-3.5-flash,gemini-3.1-pro",
    ).split(",")
    if m.strip()
]

W, H = 1080, 1350
PAD_X = 72
CONTENT_W = W - PAD_X * 2
FOOTER_TOP = 1230
SAFE_BOTTOM = 1195


def load_font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load the best available sans/mono TrueType font on Linux or Windows."""
    if mono:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
            r"C:\Windows\Fonts\consola.ttf",
        ]
    elif bold:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            r"C:\Windows\Fonts\segoeuib.ttf",
        ]
    else:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            r"C:\Windows\Fonts\segoeui.ttf",
        ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def discover_models(api_key: str) -> list[str]:
    """Discover generateContent models available for this API key, prioritized."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
    candidates: list[str] = []
    try:
        with urllib.request.urlopen(url, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for m in data.get("models", []):
            if "generateContent" not in m.get("supportedGenerationMethods", []):
                continue
            name = m.get("name", "").removeprefix("models/")
            lower = name.lower()
            if any(
                skip in lower
                for skip in ("embedding", "tts", "image", "live", "cyber", "aqa", "robotics", "computer-use")
            ):
                continue
            if "gemini" in lower:
                candidates.append(name)
    except Exception as exc:
        print(f"Model discovery warning: {exc}", file=sys.stderr)

    def rank(name: str) -> tuple[int, str]:
        lower = name.lower()
        if lower == "gemini-3.8-flash":
            return (0, lower)
        if "3." in lower and "flash" in lower:
            return (1, lower)
        if "flash" in lower:
            return (2, lower)
        if "3." in lower and "pro" in lower:
            return (3, lower)
        if "pro" in lower:
            return (4, lower)
        return (5, lower)

    ordered = list(DEFAULT_MODELS)
    for c in sorted(set(candidates), key=rank):
        if c not in ordered:
            ordered.append(c)
    print(f"Candidate Gemini models: {ordered[:10]}", file=sys.stderr)
    return ordered[:10]


def call_gemini(prompt: str, api_key: str) -> dict:
    """Call Gemini REST API with dynamic model discovery, retries, and fallback."""
    payload = json.dumps(
        {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.75,
                "responseMimeType": "application/json",
            },
        }
    ).encode("utf-8")

    models = discover_models(api_key)
    last_err: Exception | None = None
    for round_delay in (0, 15):
        if round_delay:
            print(f"All models busy; waiting {round_delay}s before second pass...", file=sys.stderr)
            time.sleep(round_delay)
        for model in models:
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model}:generateContent?key={api_key}"
            )
            for attempt, delay in enumerate((0, 4), start=1):
                if delay:
                    print(f"Retrying {model} (attempt {attempt}) in {delay}s...", file=sys.stderr)
                    time.sleep(delay)
                req = urllib.request.Request(
                    url,
                    data=payload,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                try:
                    with urllib.request.urlopen(req, timeout=90) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                    text = data["candidates"][0]["content"]["parts"][0]["text"]
                    return json.loads(text)
                except urllib.error.HTTPError as exc:
                    body = exc.read().decode("utf-8", errors="replace")
                    last_err = RuntimeError(f"Gemini API error {exc.code} ({model}): {body}")
                    if exc.code in (400, 404):
                        break
                    if exc.code in (429, 500, 502, 503, 504):
                        continue
                    raise last_err from exc
                except (urllib.error.URLError, TimeoutError) as exc:
                    last_err = RuntimeError(f"Network error ({model}): {exc}")
                    continue

    raise last_err or RuntimeError("Gemini API failed with unknown error")


def flatten_lessons(curriculum: dict) -> list[dict]:
    """Flatten weekly curriculum into an ordered list of lesson dicts."""
    items: list[dict] = []
    for week_obj in curriculum.get("weeks", []):
        week_num = week_obj["week"]
        series_title = week_obj["series_title"]
        pillar = week_obj["pillar"]
        total_days = len(week_obj.get("lessons", []))
        for lesson in week_obj.get("lessons", []):
            items.append(
                {
                    "week": week_num,
                    "day": lesson["day"],
                    "total_days": total_days,
                    "series_title": series_title,
                    "pillar": pillar,
                    "title": lesson["title"],
                    "focus": lesson["focus"],
                }
            )
    return items


def extend_curriculum_if_needed(curriculum: dict, index: int, api_key: str) -> dict:
    """Auto-append a new 7-day advanced week if index reaches end of curriculum."""
    flat = flatten_lessons(curriculum)
    if index < len(flat):
        return curriculum

    next_week = len(curriculum.get("weeks", [])) + 1
    existing = [f"Week {w['week']}: {w['series_title']}" for w in curriculum.get("weeks", [])]
    prompt = f"""
You are designing Week {next_week} of the Instagram course "{curriculum.get('course_name', 'Data & AI Engineering Mastery')}".
Previous weeks: {json.dumps(existing)}

Return JSON for ONE new 7-day week focusing on an engaging, practical subtopic in Data Engineering or AI Engineering (e.g. Lakehouse Internals, Real-Time Streaming, GraphRAG, Fine-Tuning & LoRA, Production EvalOps & Guardrails).
Schema:
{{
  "week": {next_week},
  "series_title": "Short Series Name",
  "pillar": "Data Engineering or AI Engineering",
  "lessons": [
    {{"day": 1, "title": "Lesson Title", "focus": "1-sentence beginner-friendly + technical scope"}}
  ]
}}
"""
    new_week = call_gemini(prompt, api_key)
    curriculum.setdefault("weeks", []).append(new_week)
    CURRICULUM_PATH.write_text(json.dumps(curriculum, indent=2) + "\n", encoding="utf-8")
    return curriculum


def generate_lesson_content(lesson: dict, next_lesson: dict | None, api_key: str) -> dict:
    """Use Gemini to generate a 7-slide beginner-friendly, shareable carousel + caption."""
    next_teaser = (
        f"Day {next_lesson['day']}/{next_lesson['total_days']}: {next_lesson['title']}"
        if next_lesson
        else "Next week's series"
    )
    tag_prefix = f"WEEK {lesson['week']} • DAY {lesson['day']}/{lesson['total_days']}"

    prompt = f"""
Create an ultra-engaging, share-worthy Instagram carousel (7 slides) and caption for @dataaimentor.
Audience: BOTH complete beginners / non-tech readers AND aspiring Data/AI engineers.
Every slide must be immediately understandable to a non-tech friend while teaching real engineering intuition!

Lesson:
- Week: {lesson['week']} ({lesson['series_title']})
- Day: {lesson['day']} of {lesson['total_days']}
- Core Topic: {lesson['title']}
- Scope: {lesson['focus']}
- Next Lesson: {next_teaser}

CRITICAL QUALITY RULES:
1. Plain-English First: Start with relatable everyday analogies (kitchen prep, delivery trucks, Netflix recommendations, WhatsApp messages, grocery inventory). Whenever you mention a tech term (like Kafka, Parquet, RAG, DAG, or Schema), explain it in 4-6 simple words!
2. Consistency: If a slide title says "3 Steps" or "4 Stages", the slide MUST actually have that exact number of steps/items! Never mismatch numbers.
3. Concise for Mobile Readability: Keep bullet text to 1-2 short sentences (max ~110 chars per bullet) and card bodies under ~150 chars so nothing overflows or feels like a textbook.
4. No raw emojis in slide image text (Pillow Linux fonts render monochrome/broken emojis) — use clean ASCII/text markers or plain words inside slides; save emojis for the Instagram caption!
5. Shareability: Give viewers "aha!" moments that make them want to hit Send/Share to a friend learning tech or working in business/product.

Slide-by-Slide Blueprint (7 slides):
1. `type: "cover"` — `tag`: "{tag_prefix} • {lesson['pillar'].upper()}"
   - `title`: Bold, curiosity-driven hook (5-9 words) a non-tech person immediately relates to (e.g. "Why Apps Need Clean Data Before Smart AI").
   - `subtitle`: 1 crisp everyday-language promise ("No heavy jargon — just how real systems actually work.").
   - `highlight`: Short pill badge above title or visual note, e.g. "Part {lesson['day']} of {lesson['total_days']} • 60-Second Read".
   - `cta`: "Swipe to learn simply ->"
2. `type: "cards"` — `tag`: "EVERYDAY ANALOGY"
   - Explain the topic using a vivid real-world analogy (2 contrasting cards: `tone: "amber"` for "Imagine This Chaos..." and `tone: "cyan"` for "The Smart System Fix...").
3. `type: "diagram"` — `tag`: "HOW IT FLOWS"
   - Visual connected pipeline with 3 or 4 `steps` (drawn as connected boxes with arrows!). Each step has `badge` (short label like "STEP 1"), `label` (2-4 words), and `text` (1 short plain-English line). Ensure title matches step count!
4. `type: "cards"` — `tag`: "REAL WORLD IMPACT"
   - Why this matters for real apps/companies (`tone: "amber"` "Without It" vs `tone: "cyan"` "With It" — concrete relatable effects like broken dashboards, wrong prices, slow AI answers).
5. `type: "code"` — `tag`: "PLAIN ENGLISH EXAMPLE"
   - `title`: Relatable scenario title (e.g. "What Happens When You Tap Order")
   - `subtitle`: 1-line plain-English explanation of what the snippet below is doing.
   - `code`: Very short, super readable 4-6 line example (SQL, Python, or pseudo-JSON with simple inline `# comments` explaining each line for beginners).
   - `bullets`: 2 short bullets translating what just happened into non-tech takeaways.
6. `type: "cards"` — `tag`: "MISTAKE VS PRO MOVE"
   - `tone: "amber"` ("Beginner Trap") vs `tone: "cyan"` ("Pro Habit") — one memorable rule of thumb people screenshot & share.
7. `type: "recap"` — `tag`: "SHARE & SAVE"
   - `title`: "3 Things You Now Know"
   - `bullets`: 3 punchy 1-line takeaways summarizing the whole post.
   - `next_up`: "UP NEXT: {next_teaser}"
   - `cta`: "Send this to a friend learning Data & AI!"

Caption rules (emojis ARE great here!):
- Start with "📚 Week {lesson['week']} • Day {lesson['day']}/{lesson['total_days']} — {lesson['series_title']}"
- 1 relatable hook line + 3 short plain-English takeaways
- Ask a fun, easy question anyone can answer in comments + "📩 Share this with a friend getting into tech!" + tease "{next_teaser}"
- 8-12 targeted + broad hashtags. Total caption under 1,600 chars.

Return strict JSON:
{{
  "slides": [
    {{
      "type": "cover|cards|diagram|content|code|recap",
      "tag": "...",
      "highlight": "...",
      "title": "...",
      "subtitle": "...",
      "cards": [{{"tone": "amber|cyan", "heading": "...", "body": "..."}}],
      "steps": [{{"badge": "STEP 1", "label": "...", "text": "..."}}],
      "bullets": [{{"label": "...", "text": "..."}}],
      "code": "...",
      "next_up": "...",
      "cta": "..."
    }}
  ],
  "caption": "..."
}}
"""
    return call_gemini(prompt, api_key)


def wrap_lines(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_w: int) -> list[str]:
    """Word-wrap text cleanly to fit within max_w pixels (handles long tokens safely)."""
    lines: list[str] = []
    for paragraph in text.splitlines() or [""]:
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        cur = words[0]
        for word in words[1:]:
            candidate = f"{cur} {word}"
            if draw.textlength(candidate, font=font) <= max_w:
                cur = candidate
            else:
                lines.append(cur)
                cur = word
        # Hard-break any single overlong token
        while draw.textlength(cur, font=font) > max_w and len(cur) > 4:
            split_at = len(cur) - 1
            while split_at > 1 and draw.textlength(cur[:split_at], font=font) > max_w:
                split_at -= 1
            lines.append(cur[:split_at])
            cur = cur[split_at:]
        lines.append(cur)
    return lines


def line_height(font: ImageFont.ImageFont, gap: int) -> int:
    bbox = font.getbbox("Ag")
    return (bbox[3] - bbox[1]) + gap


def measure_wrapped(
    draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_w: int, gap: int = 8
) -> int:
    lines = wrap_lines(draw, text, font, max_w)
    lh = line_height(font, gap)
    return max(lh, len(lines) * lh)


def draw_wrapped(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    fill: tuple[int, int, int],
    x: int,
    y: int,
    max_w: int,
    gap: int = 8,
) -> int:
    lines = wrap_lines(draw, text, font, max_w)
    lh = line_height(font, gap)
    cur_y = y
    for line in lines:
        draw.text((x, cur_y), line, font=font, fill=fill)
        cur_y += lh
    return cur_y - y


def draw_pill_wrapped(
    draw: ImageDraw.ImageDraw,
    text: str,
    start_size: int,
    x: int,
    y: int,
    max_w: int,
    fill: tuple[int, int, int],
    text_fill: tuple[int, int, int],
    outline: tuple[int, int, int] | None = None,
) -> int:
    """Draw a pill button/banner that wraps or shrinks cleanly so text NEVER overflows."""
    font = load_font(start_size, bold=True)
    inner_max = max_w - 64
    lines = wrap_lines(draw, text, font, inner_max)
    if len(lines) > 2:
        font = load_font(max(18, start_size - 4), bold=True)
        lines = wrap_lines(draw, text, font, inner_max)

    lh = line_height(font, 6)
    text_w = max(draw.textlength(line, font=font) for line in lines) if lines else 0
    pill_w = min(max_w, int(text_w) + 64)
    pill_h = max(64, len(lines) * lh + 32)
    draw.rounded_rectangle(
        [x, y, x + pill_w, y + pill_h],
        radius=min(34, pill_h // 2),
        fill=fill,
        outline=outline,
        width=2 if outline else 0,
    )
    ty = y + (pill_h - len(lines) * lh) // 2 + 2
    for line in lines:
        draw.text((x + 32, ty), line, font=font, fill=text_fill)
        ty += lh
    return pill_h


def render_single_slide(
    slide: dict, idx: int, total: int, brand: str, scale: float = 1.0
) -> tuple[Image.Image, int]:
    """Render one slide at a given typography/spacing scale and return (image, bottom_y)."""
    img = Image.new("RGB", (W, H), (7, 11, 20))
    draw = ImageDraw.Draw(img)

    c_bg1 = (7, 11, 20)
    c_bg2 = (14, 24, 46)
    c_grid = (22, 33, 54)
    c_cyan = (34, 211, 238)
    c_amber = (251, 191, 36)
    c_emerald = (52, 211, 153)
    c_white = (248, 250, 252)
    c_slate300 = (203, 213, 225)
    c_slate400 = (148, 163, 184)
    c_card = (15, 25, 46)
    c_code_bg = (3, 8, 24)
    c_code_txt = (125, 249, 255)

    # Rich gradient background
    for row in range(H):
        t = row / H
        r = int(c_bg1[0] * (1 - t) + c_bg2[0] * t)
        g = int(c_bg1[1] * (1 - t) + c_bg2[1] * t)
        b = int(c_bg1[2] * (1 - t) + c_bg2[2] * t)
        draw.line([(0, row), (W, row)], fill=(r, g, b))

    # Subtle grid
    for gx in range(0, W, 54):
        draw.line([(gx, 0), (gx, H)], fill=c_grid, width=1)
    for gy in range(0, H, 54):
        draw.line([(0, gy), (W, gy)], fill=c_grid, width=1)

    # Decorative geometric accent rings (top-right & bottom-left) for visual flair
    draw.ellipse([760, -140, 1220, 320], outline=(20, 62, 86), width=2)
    draw.ellipse([810, -90, 1170, 270], outline=(16, 48, 70), width=2)
    draw.ellipse([-180, 960, 280, 1420], outline=(58, 44, 22), width=2)

    def sz(base: int) -> int:
        return max(16, int(round(base * scale)))

    f_tag = load_font(sz(20), bold=True)
    f_counter = load_font(sz(23), bold=True)
    f_cover_h1 = load_font(sz(64), bold=True)
    f_h1 = load_font(sz(48), bold=True)
    f_sub = load_font(sz(28), bold=False)
    f_card_h = load_font(sz(26), bold=True)
    f_card_b = load_font(sz(23), bold=False)
    f_num = load_font(sz(21), bold=True)
    f_code = load_font(sz(21), mono=True)
    f_footer = load_font(22, bold=True)

    # Top bar: shrink tag font if needed so it never clips
    tag_text = str(slide.get("tag", "DATA & AI")).upper()
    counter_text = f"{idx:02d} / {total:02d}"
    cw = draw.textlength(counter_text, font=f_counter)
    max_tag_w = W - (PAD_X * 2) - int(cw) - 40
    tag_sz = sz(20)
    f_tag = load_font(tag_sz, bold=True)
    while draw.textlength(tag_text, font=f_tag) + 44 > max_tag_w and tag_sz > 14:
        tag_sz -= 1
        f_tag = load_font(tag_sz, bold=True)
    tag_w = int(draw.textlength(tag_text, font=f_tag)) + 44
    draw.rounded_rectangle([PAD_X, 62, PAD_X + tag_w, 114], radius=26, fill=(14, 42, 66), outline=c_cyan, width=2)
    draw.text((PAD_X + 22, 76), tag_text, font=f_tag, fill=c_cyan)
    draw.text((W - PAD_X - cw, 74), counter_text, font=f_counter, fill=c_slate400)

    # Progress dots under top bar so readers feel momentum across the carousel
    dot_y = 136
    dot_w = 24
    dot_gap = 10
    for d in range(1, total + 1):
        dx = PAD_X + (d - 1) * (dot_w + dot_gap)
        color = c_cyan if d <= idx else (38, 52, 76)
        draw.rounded_rectangle([dx, dot_y, dx + dot_w, dot_y + 6], radius=3, fill=color)

    slide_type = slide.get("type", "content")
    is_cover = slide_type == "cover"
    cur_y = 220 if is_cover else 172
    gap_scale = max(0.75, scale)

    # Optional cover highlight badge
    if slide.get("highlight"):
        ht = str(slide["highlight"]).upper()
        f_hl = load_font(sz(19), bold=True)
        hw = min(CONTENT_W, int(draw.textlength(ht, font=f_hl)) + 40)
        draw.rounded_rectangle([PAD_X, cur_y, PAD_X + hw, cur_y + 44], radius=12, fill=(38, 30, 18), outline=c_amber, width=2)
        draw.text((PAD_X + 20, cur_y + 10), ht, font=f_hl, fill=c_amber)
        cur_y += 66

    if slide.get("title"):
        t_font = f_cover_h1 if is_cover else f_h1
        cur_y += draw_wrapped(draw, str(slide["title"]), t_font, c_white, PAD_X, cur_y, CONTENT_W, int(10 * gap_scale))
        cur_y += int(20 * gap_scale)

    if slide.get("subtitle"):
        cur_y += draw_wrapped(draw, str(slide["subtitle"]), f_sub, c_slate300, PAD_X, cur_y, CONTENT_W, int(8 * gap_scale))
        cur_y += int(26 * gap_scale)

    # Cover decorative story visual (if cover has no cards/bullets)
    if is_cover and not slide.get("cards") and not slide.get("bullets") and not slide.get("steps"):
        box_y = max(cur_y + 16, 650)
        if box_y + 220 < 1030:
            draw.rounded_rectangle([PAD_X, box_y, PAD_X + CONTENT_W, box_y + 190], radius=26, fill=(13, 25, 48), outline=(36, 72, 102), width=2)
            nodes = [("RAW IDEA", c_amber), ("VISUAL STORY", c_cyan), ("REAL SKILL", c_emerald)]
            node_w = 246
            start_nx = PAD_X + 42
            for n_idx, (n_label, n_col) in enumerate(nodes):
                nx = start_nx + n_idx * (node_w + 54)
                ny = box_y + 52
                draw.rounded_rectangle([nx, ny, nx + node_w, ny + 86], radius=18, fill=(18, 34, 62), outline=n_col, width=2)
                nw = draw.textlength(n_label, font=f_num)
                draw.text((nx + (node_w - nw) / 2, ny + 30), n_label, font=f_num, fill=n_col)
                if n_idx < len(nodes) - 1:
                    ax1 = nx + node_w + 8
                    ax2 = ax1 + 38
                    ay = ny + 43
                    draw.line([(ax1, ay), (ax2, ay)], fill=c_cyan, width=3)
                    draw.polygon([(ax2, ay), (ax2 - 10, ay - 7), (ax2 - 10, ay + 7)], fill=c_cyan)
            cur_y = box_y + 210

    # Cards (with thick left accent bar for magazine look)
    for card in slide.get("cards") or []:
        tone = card.get("tone", "cyan")
        edge = c_amber if tone == "amber" else c_cyan
        bg = (30, 24, 18) if tone == "amber" else (12, 30, 48)
        inner_w = CONTENT_W - 76
        hh = measure_wrapped(draw, str(card.get("heading", "")), f_card_h, inner_w, 6)
        bh = measure_wrapped(draw, str(card.get("body", "")), f_card_b, inner_w, 7)
        card_h = 24 + hh + 12 + bh + 26
        draw.rounded_rectangle([PAD_X, cur_y, PAD_X + CONTENT_W, cur_y + card_h], radius=22, fill=bg, outline=edge, width=2)
        draw.rounded_rectangle([PAD_X + 12, cur_y + 18, PAD_X + 20, cur_y + card_h - 18], radius=4, fill=edge)
        draw_wrapped(draw, str(card.get("heading", "")), f_card_h, edge, PAD_X + 42, cur_y + 22, inner_w, 6)
        draw_wrapped(draw, str(card.get("body", "")), f_card_b, c_white, PAD_X + 42, cur_y + 22 + hh + 12, inner_w, 7)
        cur_y += card_h + int(20 * gap_scale)

    # Visual Flow Diagram steps (connected by arrows!)
    steps = slide.get("steps") or []
    for s_idx, step in enumerate(steps):
        badge = str(step.get("badge", f"STEP {s_idx + 1}")).upper()
        label = str(step.get("label", ""))
        text = str(step.get("text", ""))
        badge_w = max(124, int(draw.textlength(badge, font=f_num)) + 32)
        text_x = PAD_X + badge_w + 42
        text_w = (PAD_X + CONTENT_W - 24) - text_x
        lh = measure_wrapped(draw, label, f_card_h, text_w, 5) if label else 0
        th = measure_wrapped(draw, text, f_card_b, text_w, 6) if text else 0
        step_h = max(92, 20 + (lh + 6 + th if label else th) + 20)

        draw.rounded_rectangle([PAD_X, cur_y, PAD_X + CONTENT_W, cur_y + step_h], radius=22, fill=c_card, outline=c_cyan, width=2)
        draw.rounded_rectangle([PAD_X + 20, cur_y + 20, PAD_X + 20 + badge_w, cur_y + 68], radius=14, fill=(14, 46, 70), outline=c_cyan, width=2)
        bw = draw.textlength(badge, font=f_num)
        draw.text((PAD_X + 20 + (badge_w - bw) / 2, cur_y + 31), badge, font=f_num, fill=c_cyan)

        ty = cur_y + 18
        if label:
            draw_wrapped(draw, label, f_card_h, c_white, text_x, ty, text_w, 5)
            draw_wrapped(draw, text, f_card_b, c_slate300, text_x, ty + lh + 6, text_w, 6)
        else:
            draw_wrapped(draw, text, f_card_b, c_white, text_x, ty, text_w, 6)

        cur_y += step_h
        if s_idx < len(steps) - 1:
            ax = W // 2
            ay1 = cur_y + 2
            ay2 = cur_y + 26
            draw.line([(ax, ay1), (ax, ay2 - 6)], fill=c_cyan, width=3)
            draw.polygon([(ax, ay2), (ax - 9, ay2 - 11), (ax + 9, ay2 - 11)], fill=c_cyan)
            cur_y += 28
        else:
            cur_y += int(18 * gap_scale)

    # Numbered Bullets
    for b_idx, bullet in enumerate(slide.get("bullets") or [], 1):
        label = str(bullet.get("label", "")) if isinstance(bullet, dict) else ""
        text = str(bullet.get("text", "")) if isinstance(bullet, dict) else str(bullet)
        text_w = CONTENT_W - 126
        lh = measure_wrapped(draw, label, f_card_h, text_w, 5) if label else 0
        bh = measure_wrapped(draw, text, f_card_b, text_w, 7)
        box_h = max(86, 20 + (lh + 6 + bh if label else bh) + 22)

        draw.rounded_rectangle([PAD_X, cur_y, PAD_X + CONTENT_W, cur_y + box_h], radius=20, fill=c_card, outline=(52, 68, 92), width=2)
        draw.rounded_rectangle([PAD_X + 22, cur_y + 20, PAD_X + 74, cur_y + 72], radius=14, fill=(14, 44, 68), outline=c_cyan, width=2)
        num_s = f"{b_idx:02d}"
        nw = draw.textlength(num_s, font=f_num)
        draw.text((PAD_X + 22 + (52 - nw) / 2, cur_y + 33), num_s, font=f_num, fill=c_cyan)

        tx = PAD_X + 96
        ty = cur_y + 18
        if label:
            draw_wrapped(draw, label, f_card_h, c_white, tx, ty, text_w, 5)
            draw_wrapped(draw, text, f_card_b, c_slate300, tx, ty + lh + 6, text_w, 7)
        else:
            draw_wrapped(draw, text, f_card_b, c_white, tx, ty, text_w, 7)
        cur_y += box_h + int(16 * gap_scale)

    # Code Block
    if slide.get("code"):
        code_str = str(slide["code"])
        ch = measure_wrapped(draw, code_str, f_code, CONTENT_W - 56, 7)
        box_h = ch + 40
        draw.rounded_rectangle([PAD_X, cur_y, PAD_X + CONTENT_W, cur_y + box_h], radius=20, fill=c_code_bg, outline=c_cyan, width=2)
        draw_wrapped(draw, code_str, f_code, c_code_txt, PAD_X + 28, cur_y + 20, CONTENT_W - 56, 7)
        cur_y += box_h + int(18 * gap_scale)

    # Next-Up banner (if present on recap slide)
    if slide.get("next_up"):
        next_h = draw_pill_wrapped(
            draw,
            str(slide["next_up"]),
            sz(21),
            PAD_X,
            cur_y + 4,
            CONTENT_W,
            fill=(18, 34, 62),
            text_fill=c_amber,
            outline=c_amber,
        )
        cur_y += next_h + int(18 * gap_scale)

    # CTA Pill (wrapped & bounded safely!)
    if slide.get("cta"):
        cta_y = max(cur_y + 6, 1020) if is_cover else cur_y + 6
        if cta_y > 1110 and cur_y <= 1110:
            cta_y = 1110
        cta_h = draw_pill_wrapped(
            draw,
            str(slide["cta"]),
            sz(24),
            PAD_X,
            cta_y,
            CONTENT_W,
            fill=c_cyan,
            text_fill=(4, 16, 29),
        )
        cur_y = cta_y + cta_h

    # Footer
    draw.line([(PAD_X, FOOTER_TOP), (W - PAD_X, FOOTER_TOP)], fill=(45, 60, 84), width=2)
    draw.text((PAD_X, 1256), brand, font=f_footer, fill=c_white)
    swipe = "Swipe ->" if idx < total else "Save & Share"
    sw = draw.textlength(swipe, font=f_footer)
    draw.text((W - PAD_X - sw, 1256), swipe, font=f_footer, fill=c_slate400)

    return img, cur_y


def render_slides(slides: list[dict], out_dir: Path, brand: str = "@dataaimentor") -> list[Path]:
    """Render each slide with automatic overflow scaling and post-render verification."""
    out_dir.mkdir(parents=True, exist_ok=True)
    outputs: list[Path] = []
    total = len(slides)

    for idx, slide in enumerate(slides, 1):
        chosen_img: Image.Image | None = None
        chosen_bottom = 0
        for scale in (1.0, 0.92, 0.84, 0.76, 0.68):
            img, bottom_y = render_single_slide(slide, idx, total, brand, scale=scale)
            chosen_img = img
            chosen_bottom = bottom_y
            if bottom_y <= SAFE_BOTTOM:
                if scale < 1.0:
                    print(f"Slide {idx}: auto-scaled to {scale:.2f} (bottom_y={bottom_y})", file=sys.stderr)
                break
        assert chosen_img is not None
        if chosen_bottom > FOOTER_TOP:
            raise RuntimeError(
                f"Slide {idx} overflowed footer even at min scale (bottom_y={chosen_bottom} > {FOOTER_TOP})"
            )

        out_path = out_dir / f"slide-{idx}.png"
        chosen_img.save(out_path, format="PNG")
        if out_path.stat().st_size < 10_000:
            raise RuntimeError(f"Slide {idx} image looks unexpectedly small: {out_path.stat().st_size} bytes")
        outputs.append(out_path)

    print(f"Verified {len(outputs)} slides rendered at {W}x{H} with zero overflow.", file=sys.stderr)
    return outputs


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40]


def main() -> int:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY environment variable is required.")

    repo = os.environ.get("GITHUB_REPOSITORY", "").strip()
    branch = os.environ.get("GITHUB_REF_NAME", "main").strip() or "main"

    curriculum = json.loads(CURRICULUM_PATH.read_text(encoding="utf-8"))
    history = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
    idx = int(history.get("next_lesson_index", 0))

    curriculum = extend_curriculum_if_needed(curriculum, idx, api_key)
    flat = flatten_lessons(curriculum)
    lesson = flat[idx]
    next_lesson = flat[idx + 1] if idx + 1 < len(flat) else None

    generated = generate_lesson_content(lesson, next_lesson, api_key)
    slides = generated["slides"][:8]
    caption = generated["caption"][:2200]

    today_ist = datetime.now(IST).strftime("%Y-%m-%d")
    folder_name = f"{today_ist}-w{lesson['week']}-d{lesson['day']}-{slugify(lesson['title'])}"
    out_dir = ROOT / "slides" / folder_name
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "spec.json").write_text(json.dumps({"lesson": lesson, **generated}, indent=2) + "\n", encoding="utf-8")

    png_paths = render_slides(slides, out_dir)
    slide_urls = [
        f"https://raw.githubusercontent.com/{repo}/{branch}/slides/{folder_name}/{p.name}"
        if repo
        else str(p)
        for p in png_paths
    ]

    history["next_lesson_index"] = idx + 1
    history.setdefault("posted_topics", []).append(
        {
            "date": today_ist,
            "series": lesson["series_title"],
            "week": lesson["week"],
            "day": lesson["day"],
            "topic": lesson["title"],
            "pillar": lesson["pillar"],
            "slides_dir": f"slides/{folder_name}",
            "slide_urls": slide_urls,
        }
    )
    HISTORY_PATH.write_text(json.dumps(history, indent=2) + "\n", encoding="utf-8")

    meta = {
        "tag": f"lesson-{today_ist}-w{lesson['week']}-d{lesson['day']}",
        "title": f"Week {lesson['week']} Day {lesson['day']}: {lesson['title']}",
        "caption": caption,
        "slide_urls": slide_urls,
        "slide_files": [str(p) for p in png_paths],
    }
    (ROOT / "latest_post.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    (ROOT / "latest_caption.txt").write_text(caption, encoding="utf-8")
    print(json.dumps(meta, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
