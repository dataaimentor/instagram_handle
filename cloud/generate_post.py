"""Generate the next sequential Data & AI course carousel and render 1080x1350 PNG slides."""

from __future__ import annotations

import json
import os
import re
import sys
import textwrap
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
PAD_X = 76
CONTENT_W = W - PAD_X * 2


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
            if any(skip in lower for skip in ("embedding", "tts", "image", "live", "cyber", "aqa", "robotics", "computer-use")):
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
                "temperature": 0.7,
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
                        break  # model unavailable or unsupported on this endpoint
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

Return JSON for ONE new 7-day week focusing on an advanced subtopic in Data Engineering or AI Engineering (e.g. Lakehouse/Spark/dbt Internals, Real-Time Streaming with Kafka/Flink, GraphRAG & Advanced Retrieval, Fine-Tuning & LoRA, Production EvalOps & Guardrails).
Schema:
{{
  "week": {next_week},
  "series_title": "Short Series Name",
  "pillar": "Data Engineering or AI Engineering",
  "lessons": [
    {{"day": 1, "title": "Lesson Title", "focus": "1-sentence technical scope"}},
    ... (7 lessons total, day 1..7)
  ]
}}
"""
    new_week = call_gemini(prompt, api_key)
    curriculum.setdefault("weeks", []).append(new_week)
    CURRICULUM_PATH.write_text(json.dumps(curriculum, indent=2) + "\n", encoding="utf-8")
    return curriculum


def generate_lesson_content(lesson: dict, next_lesson: dict | None, api_key: str) -> dict:
    """Use Gemini to generate a 7-slide carousel spec + reach-optimized caption."""
    next_teaser = (
        f"Day {next_lesson['day']}/{next_lesson['total_days']}: {next_lesson['title']}"
        if next_lesson
        else "Next week's advanced series"
    )
    tag_prefix = f"WEEK {lesson['week']} • DAY {lesson['day']}/{lesson['total_days']}"

    prompt = f"""
Create an educational, high-retention Instagram carousel post (7 slides) and caption for @dataaimentor.
Lesson:
- Week: {lesson['week']} ({lesson['series_title']})
- Day: {lesson['day']} of {lesson['total_days']}
- Title: {lesson['title']}
- Technical focus: {lesson['focus']}
- Next lesson teaser: {next_teaser}

Slide rules (keep text crisp so every slide fits comfortably on 1080x1350 without overflow):
- Generate 7 slides total:
  1. Cover (`type: "cover"`): Bold 5-8 word hook title, 1-sentence curiosity subtitle, `cta: "Swipe to learn step-by-step ->"`
  2. Why It Matters (`type: "cards"`): 2 comparison cards (`tone: "amber"` for common bottleneck/mistake, `tone: "cyan"` for why this concept solves it)
  3. Core Mental Model (`type: "content"`): 3 numbered bullets (`label` + concise 1-2 line `text`)
  4. Architecture / Pipeline Flow (`type: "content"`): 3-4 numbered steps showing how it runs in production
  5. Deep-Dive Example (`type: "code"`): Short practical title + 1-line subtitle + concise 4-8 line SQL, Python, or JSON `code` snippet + 2 short takeaway bullets
  6. Pitfalls vs Best Practices (`type: "cards"`): 2 rich cards (`tone: "amber"` Common Pitfall, `tone: "cyan"` Senior Best Practice)
  7. Recap & Next Lesson (`type: "content"`): 3 key takeaways + `cta: "Up Next ({next_teaser}) — Save & Follow"`
- Set `tag` on Slide 1 to "{tag_prefix} • {lesson['pillar'].upper()}" and short clear uppercase tags on Slides 2-7.
- Write an engaging Instagram `caption` starting with "📚 Week {lesson['week']} • Day {lesson['day']}/{lesson['total_days']} — {lesson['series_title']}", followed by a strong hook, 3-4 concise bullet insights, a save/comment CTA teasing "{next_teaser}", and 8-12 relevant hashtags. Keep total caption under 1,600 characters.

Return strict JSON:
{{
  "slides": [
    {{
      "type": "cover|cards|content|code",
      "tag": "...",
      "title": "...",
      "subtitle": "...",
      "cards": [{{"tone": "amber|cyan", "heading": "...", "body": "..."}}],
      "bullets": [{{"label": "...", "text": "..."}}],
      "code": "...",
      "cta": "..."
    }}
  ],
  "caption": "..."
}}
"""
    return call_gemini(prompt, api_key)


def wrap_lines(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_w: int) -> list[str]:
    """Word-wrap text cleanly to fit within max_w pixels."""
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
        lines.append(cur)
    return lines


def draw_wrapped(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    fill: tuple[int, int, int],
    x: int,
    y: int,
    max_w: int,
    line_gap: int = 8,
) -> int:
    """Draw wrapped text and return total height drawn."""
    lines = wrap_lines(draw, text, font, max_w)
    bbox = font.getbbox("Ag")
    line_h = (bbox[3] - bbox[1]) + line_gap
    cur_y = y
    for line in lines:
        draw.text((x, cur_y), line, font=font, fill=fill)
        cur_y += line_h
    return cur_y - y


def measure_wrapped(
    draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_w: int, line_gap: int = 8
) -> int:
    """Measure pixel height of wrapped text."""
    lines = wrap_lines(draw, text, font, max_w)
    bbox = font.getbbox("Ag")
    line_h = (bbox[3] - bbox[1]) + line_gap
    return max(line_h, len(lines) * line_h)


def render_slides(slides: list[dict], out_dir: Path, brand: str = "@dataaimentor") -> list[Path]:
    """Render each slide dict into a 1080x1350 PNG image."""
    out_dir.mkdir(parents=True, exist_ok=True)
    f_tag = load_font(22, bold=True)
    f_counter = load_font(24, bold=True)
    f_cover_h1 = load_font(68, bold=True)
    f_h1 = load_font(52, bold=True)
    f_sub = load_font(30, bold=False)
    f_card_h = load_font(28, bold=True)
    f_card_b = load_font(25, bold=False)
    f_num = load_font(23, bold=True)
    f_code = load_font(22, mono=True)
    f_cta = load_font(25, bold=True)
    f_footer = load_font(23, bold=True)

    c_bg1 = (7, 11, 20)
    c_bg2 = (15, 23, 42)
    c_grid = (24, 34, 54)
    c_cyan = (34, 211, 238)
    c_amber = (251, 191, 36)
    c_white = (248, 250, 252)
    c_slate300 = (203, 213, 225)
    c_slate400 = (148, 163, 184)
    c_card = (15, 23, 42)
    c_code_bg = (2, 6, 23)
    c_code_txt = (103, 232, 249)

    outputs: list[Path] = []
    total = len(slides)

    for idx, slide in enumerate(slides, 1):
        img = Image.new("RGB", (W, H), c_bg1)
        draw = ImageDraw.Draw(img)

        # Vertical gradient background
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

        # Top pill + counter
        tag_text = str(slide.get("tag", "DATA & AI")).upper()
        tag_w = min(int(draw.textlength(tag_text, font=f_tag)) + 48, 740)
        draw.rounded_rectangle([PAD_X, 66, PAD_X + tag_w, 120], radius=27, fill=(14, 42, 62), outline=c_cyan, width=2)
        draw.text((PAD_X + 24, 80), tag_text, font=f_tag, fill=c_cyan)

        counter_text = f"{idx:02d} / {total:02d}"
        cw = draw.textlength(counter_text, font=f_counter)
        draw.text((W - PAD_X - cw, 78), counter_text, font=f_counter, fill=c_slate400)

        is_cover = slide.get("type") == "cover"
        cur_y = 265 if is_cover else 185

        if slide.get("title"):
            title_font = f_cover_h1 if is_cover else f_h1
            cur_y += draw_wrapped(draw, str(slide["title"]), title_font, c_white, PAD_X, cur_y, CONTENT_W, 12) + 24

        if slide.get("subtitle"):
            cur_y += draw_wrapped(draw, str(slide["subtitle"]), f_sub, c_slate300, PAD_X, cur_y, CONTENT_W, 10) + 30

        for card in slide.get("cards") or []:
            tone = card.get("tone", "cyan")
            edge = c_amber if tone == "amber" else c_cyan
            bg = (34, 28, 22) if tone == "amber" else (14, 34, 52)
            hh = measure_wrapped(draw, str(card.get("heading", "")), f_card_h, CONTENT_W - 64, 8)
            bh = measure_wrapped(draw, str(card.get("body", "")), f_card_b, CONTENT_W - 64, 8)
            card_h = 26 + hh + 12 + bh + 28
            draw.rounded_rectangle([PAD_X, cur_y, PAD_X + CONTENT_W, cur_y + card_h], radius=24, fill=bg, outline=edge, width=2)
            draw_wrapped(draw, str(card.get("heading", "")), f_card_h, edge, PAD_X + 32, cur_y + 24, CONTENT_W - 64, 8)
            draw_wrapped(draw, str(card.get("body", "")), f_card_b, c_white, PAD_X + 32, cur_y + 24 + hh + 12, CONTENT_W - 64, 8)
            cur_y += card_h + 22

        for b_idx, bullet in enumerate(slide.get("bullets") or [], 1):
            label = str(bullet.get("label", "")) if isinstance(bullet, dict) else ""
            text = str(bullet.get("text", "")) if isinstance(bullet, dict) else str(bullet)
            text_w = CONTENT_W - 130
            lh = measure_wrapped(draw, label, f_card_h, text_w, 6) if label else 0
            bh = measure_wrapped(draw, text, f_card_b, text_w, 8)
            box_h = max(94, 24 + (lh + 6 + bh if label else bh) + 24)

            draw.rounded_rectangle([PAD_X, cur_y, PAD_X + CONTENT_W, cur_y + box_h], radius=22, fill=c_card, outline=(52, 65, 85), width=2)
            draw.rounded_rectangle([PAD_X + 24, cur_y + 22, PAD_X + 78, cur_y + 76], radius=14, fill=(14, 42, 62), outline=c_cyan, width=2)
            num_s = f"{b_idx:02d}"
            nw = draw.textlength(num_s, font=f_num)
            draw.text((PAD_X + 24 + (54 - nw) / 2, cur_y + 35), num_s, font=f_num, fill=c_cyan)

            tx = PAD_X + 100
            ty = cur_y + 22
            if label:
                draw_wrapped(draw, label, f_card_h, c_white, tx, ty, text_w, 6)
                draw_wrapped(draw, text, f_card_b, c_slate300, tx, ty + lh + 6, text_w, 8)
            else:
                draw_wrapped(draw, text, f_card_b, c_white, tx, ty, text_w, 8)
            cur_y += box_h + 20

        if slide.get("code"):
            code_str = str(slide["code"])
            ch = measure_wrapped(draw, code_str, f_code, CONTENT_W - 60, 8)
            box_h = ch + 44
            draw.rounded_rectangle([PAD_X, cur_y, PAD_X + CONTENT_W, cur_y + box_h], radius=20, fill=c_code_bg, outline=c_cyan, width=2)
            draw_wrapped(draw, code_str, f_code, c_code_txt, PAD_X + 30, cur_y + 22, CONTENT_W - 60, 8)
            cur_y += box_h + 22

        if slide.get("cta"):
            cta_text = str(slide["cta"])
            cta_w = min(int(draw.textlength(cta_text, font=f_cta)) + 68, CONTENT_W)
            cta_y = min(max(cur_y + 12, 1080), 1125)
            draw.rounded_rectangle([PAD_X, cta_y, PAD_X + cta_w, cta_y + 74], radius=37, fill=c_cyan)
            draw.text((PAD_X + 34, cta_y + 22), cta_text, font=f_cta, fill=(4, 16, 29))

        # Footer
        draw.line([(PAD_X, 1234), (W - PAD_X, 1234)], fill=(45, 58, 78), width=2)
        draw.text((PAD_X, 1260), brand, font=f_footer, fill=c_white)
        swipe = "Swipe ->" if idx < total else "Save & Follow"
        sw = draw.textlength(swipe, font=f_footer)
        draw.text((W - PAD_X - sw, 1260), swipe, font=f_footer, fill=c_slate400)

        out_path = out_dir / f"slide-{idx}.png"
        img.save(out_path, format="PNG")
        outputs.append(out_path)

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

    # Persist progress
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
