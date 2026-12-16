"""Export the interview script on macOS. Run ./export_pdf.command [--watch]."""
import argparse
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "interview.md"
OUTPUT = ROOT / "output/pdf/interview.pdf"
FONTS = Path("/System/Library/Fonts/Supplemental")
W, H = A4
MARGIN, LEFT, TOP, BOTTOM = 38, 67, 82, 51
RIGHT = W - MARGIN
WIDTH = RIGHT - LEFT
HEIGHT = H - TOP - BOTTOM
BODY_SIZE, TITLE_SIZE, NOTE_SIZE = 14, 26, 10
BLACK, RED = "#000000", "#8D3042"
INK, GOLD, GRAY, RULE = "#1B3041", "#976827", "#536576", "#C8D0D4"
QUESTION_FILL = "#FBF4E7"


@dataclass
class Turn:
    speaker: str
    text: str
    notes: list = field(default_factory=list)
    optional: bool = False


@dataclass
class Script:
    number: int
    topic: str
    role: str
    turns: list = field(default_factory=list)

    @property
    def interviewer(self):
        # Use roles, not question marks. An answer can include a rhetorical question.
        name = self.role.lower().split()[0]
        return {"sry": "J", "jyz": "S", "anyone": "A"}.get(name, self.turns[0].speaker)


def parse(source):
    scripts = []
    topic, turn, optional = "", None, False
    number = 0
    for n, raw in enumerate(source.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("## "):
            topic = line[3:].strip()
            number += 1
            turn = None
        elif line.startswith("### ") and topic:
            scripts.append(Script(number, topic, line[4:].strip()))
            turn = None
        elif line.lower() == "- optional":
            optional = True
        elif re.match(r"^[JSAB]:", line) and scripts and scripts[-1].number == number:
            turn = Turn(line[0], line[2:].strip(), optional=optional)
            scripts[-1].turns.append(turn)
            optional = False
        elif line.startswith("**") and line.endswith("**") and turn:
            turn.notes.append(line[2:-2])
        elif turn and not line.startswith(("#", "**")):
            turn.text += " " + line
        else:
            raise ValueError(f"第 {n} 行格式无法识别：{line}")
    if not scripts or any(not s.turns for s in scripts) or optional:
        raise ValueError("请检查话题、回答者标题和台词是否完整")
    return scripts


def fonts():
    for name, suffix in [("Roman", ""), ("Bold", " Bold"), ("Italic", " Italic")]:
        path = FONTS / f"Times New Roman{suffix}.ttf"
        pdfmetrics.registerFont(TTFont(name, str(path)))
    for name, index in [("Song", 6), ("SongBold", 1)]:
        pdfmetrics.registerFont(TTFont(name, str(FONTS / "Songti.ttc"), subfontIndex=index))


def runs(text, bold=False):
    for segment in re.findall(r"[\x00-\x7f\u2000-\u206f]+|[^\x00-\x7f\u2000-\u206f]+", text):
        latin = ord(segment[0]) < 128 or 0x2000 <= ord(segment[0]) <= 0x206f
        yield (("Bold" if bold else "Roman") if latin else
               ("SongBold" if bold else "Song")), segment


def measure(text, size, bold=False):
    return sum(pdfmetrics.stringWidth(part, face, size) for face, part in runs(text, bold))


def spoken_lines(phrase, size):
    """Keep lines close in length and prefer pauses over a lone trailing word."""
    words = phrase.split()
    widths = [measure(w, size) for w in words]
    space = measure(" ", size)
    # For every prefix, minimize the line count first, then raggedness.
    best = [(0, 0, [])]
    for end in range(1, len(words)+1):
        width = -space
        candidates = []
        for start in reversed(range(end)):
            width += widths[start] + space
            if width > WIDTH:
                break
            count, cost, rows = best[start]
            penalty = (WIDTH - width) ** 2
            if end == len(words):
                penalty *= 0.62
            elif words[end-1].endswith((".", "?", "!", ",")):
                penalty -= 18000
            elif words[end].lower() in ("and", "but", "when", "so", "that", "to", "if"):
                penalty -= 6500
            candidates.append((count+1, cost+penalty, rows+[" ".join(words[start:end])]))
        if not candidates:
            raise ValueError(f"单词过长，无法排版：{words[end-1]}")
        best.append(min(candidates))
    return best[-1][2] or [""]


def wrap(text, size, note=False):
    limit = WIDTH - (20 if note else 0)
    lines = []
    # A Markdown hard break starts a new spoken phrase.
    for phrase in text.split("\\ "):
        if not note and not re.search(r"[\u3400-\u9fff]", phrase):
            lines.extend(spoken_lines(phrase.rstrip("\\"), size))
            continue
        row = ""
        for word in re.findall(r" *[\x21-\x7e\u2000-\u206f]+| *[^ ]", phrase.rstrip("\\")):
            if row and measure(row + word, size, note) > limit:
                if word.strip() in "。，、！？）”":
                    lines.append(row[:-1])
                    row = row[-1]
                else:
                    lines.append(row)
                    row = ""
            row = (row + word).lstrip()
        if row or not lines:
            lines.append(row)
    return lines


def layout(rows):
    count = sum(len(lines) for _, lines, _ in rows)
    extra = sum(19 * t.optional + sum(11 + 14 * len(n) for n in notes)
                for t, _, notes in rows)
    gaps = max(1, len(rows) - 1)
    available = HEIGHT - extra
    leading = min(BODY_SIZE * 1.32, (available - gaps * 5) / count)
    if leading < BODY_SIZE * 1.15:
        return None
    gap = min(13, (available - count * leading) / gaps)
    return rows, leading, gap


def pages(script):
    """Start each version on a fresh page and balance complete exchanges."""
    rows = [(t, wrap(t.text, BODY_SIZE), [wrap(n, NOTE_SIZE, True) for n in t.notes])
            for t in script.turns]
    # Prefer intact question/answer pairs, then fewer pages and balanced lengths.
    best = [((0, 0, 0), [])]
    for end in range(1, len(rows) + 1):
        choices = []
        lines = 0
        for start in reversed(range(end)):
            page = layout(rows[start:end])
            if not page:
                break
            turn, speech, notes = rows[start]
            lines += len(speech) + sum(map(len, notes)) + int(turn.optional)
            (splits, count, cost), previous = best[start]
            split = start > 0 and turn.speaker != script.interviewer
            score = (splits + split, count + 1, cost + lines ** 2)
            choices.append((score, previous + [page]))
        if not choices:
            raise ValueError("单段台词超过一页，请拆成两段并分别标上角色。")
        best.append(min(choices, key=lambda item: item[0]))
    return best[-1][1]


def paint(c, x, y, text, size, color, bold=False):
    c.setFillColor(HexColor(color))
    for face, segment in runs(text, bold):
        c.setFont(face, size)
        c.drawString(x, y, segment)
        x += pdfmetrics.stringWidth(segment, face, size)
    if x > RIGHT + 0.1:
        raise ValueError(f"文字超出右边界：{text}")


def rule(c, x, y, end, color=RULE, weight=0.6):
    c.setStrokeColor(HexColor(color))
    c.setLineWidth(weight)
    c.line(x, y, end, y)


def draw_page(c, script, page, part, total):
    rows, leading, gap = page
    title = script.topic
    label = script.role
    if part:
        label += "  (cont.)"
    paint(c, MARGIN, H-54, f"{script.number:02}", 23, GOLD)
    paint(c, LEFT + 6, H-54, title, TITLE_SIZE, INK, True)
    c.setFillColor(HexColor(GRAY))
    c.setFont("Italic", 13)
    c.drawRightString(RIGHT, H-53, label)
    rule(c, MARGIN, H-67, RIGHT)
    rule(c, MARGIN, H-67, LEFT-6, GOLD, 1.6)
    y = H - TOP
    for turn, lines, notes in rows:
        if turn.optional:
            c.setFillColor(HexColor(GOLD))
            c.setFont("Italic", 11)
            c.drawString(LEFT, y-12, "Optional")
            rule(c, LEFT+48, y-9, RIGHT)
            y -= 19
        question = turn.speaker == script.interviewer
        color = BLACK if question else RED
        if question and turn.text:
            # Use the space between turns for padding, keeping the initials outside.
            pad = min(3.5, gap * 0.45)
            height = leading * len(lines) + 2 * pad
            bottom = y + pad - height
            c.setFillColor(HexColor(QUESTION_FILL))
            c.rect(LEFT-8, bottom, WIDTH+14, height, stroke=0, fill=1)
            c.setFillColor(HexColor(GOLD))
            c.rect(LEFT-8, bottom, 1.7, height, stroke=0, fill=1)
        offset = (leading + BODY_SIZE * 0.60) / 2
        paint(c, MARGIN + 2, y-offset, turn.speaker + ":", BODY_SIZE, color, True)
        for line in lines:
            paint(c, LEFT, y-offset, line, BODY_SIZE, color)
            y -= leading
        for note in notes:
            y -= 7
            for i, line in enumerate(note):
                paint(c, LEFT, y-10.5-14*i, line, NOTE_SIZE, "#593C1C", True)
            y -= 4 + 14 * len(note)
        y -= gap
    assert y+gap >= BOTTOM-0.1
    rule(c, MARGIN, 39, RIGHT)
    c.setFillColor(HexColor(GRAY))
    c.setFont("Italic", 10.5)
    c.drawString(MARGIN, 23, "Advanced English Listening and Speaking")
    c.setFont("Roman", 10.5)
    c.drawRightString(RIGHT, 23, f"{c.getPageNumber():02}  /  {total:02}")
    c.showPage()


def export(source):
    book = [(s, pages(s)) for s in parse(source)]
    total = sum(len(group) for _, group in book)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    # Replace only a complete PDF, so a failed edit keeps the last good copy.
    with NamedTemporaryFile(dir=OUTPUT.parent, suffix=".pdf", delete=False) as tmp:
        path = Path(tmp.name)
    try:
        c = Canvas(str(path), pagesize=A4, pageCompression=1, initialFontName="Roman")
        c.setTitle("English Interviews")
        c.setAuthor("Advanced English Listening and Speaking")
        previous = None
        for index, (script, group) in enumerate(book):
            key = f"script{index}"
            c.bookmarkPage(key)
            if previous != script.number:
                chapter = f"topic{script.number}"
                c.bookmarkPage(chapter)
                c.addOutlineEntry(script.topic, chapter, level=0)
                previous = script.number
            c.addOutlineEntry(script.role, key, level=1)
            for part, page in enumerate(group):
                draw_page(c, script, page, part, total)
        c.save()
        os.replace(path, OUTPUT)
    finally:
        path.unlink(missing_ok=True)
    print(f"已更新 {OUTPUT.relative_to(ROOT)}，共 {total} 页。", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--watch", action="store_true", help="保存后自动生成 PDF，按 Ctrl+C 停止")
    args = parser.parse_args()
    fonts()
    if not args.watch:
        export(SOURCE.read_text(encoding="utf-8"))
    else:
        print("正在监听 interview.md，按 Ctrl+C 停止。", flush=True)
        last = None
        try:
            while True:
                if SOURCE.exists():
                    current = SOURCE.read_text(encoding="utf-8")
                    if current != last:
                        last = current
                        try:
                            export(current)
                        except Exception as error:
                            print(f"暂未更新：{error}", flush=True)
                time.sleep(0.6)
        except KeyboardInterrupt:
            pass
