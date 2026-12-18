#!/usr/bin/env python3
"""Turn the daily page (HTML) into the two audio scripts the make-audio workflow builds.

Usage:  python3 tools/page_to_scripts.py page.html [--pub HH:MM]
If lessons/YYYY-MM-DD.json exists, the English episode comes from that lesson (see lesson_to_script.py).
Reads the page's date (header .date, "YYYY.MM.DD"), the read-aloud queues in `data-q`
(sections #sec-d1..#sec-d3 and #english), the 共通思考 and the reflection question,
and writes scripts/YYYY-MM-DD-knowledge.json and scripts/YYYY-MM-DD-english.json.
The page and the audio therefore always say the same thing.
"""
import html, json, os, re, sys

VOICE = {"voices": {"zh": "zh-TW-YunJheNeural", "en": "en-US-ChristopherNeural"},
         "pitch": {"zh": "-13Hz", "en": "-5Hz"},
         "rate": {"zh": "+5%", "en": "+3%", "en-slow": "-22%"}, "fx": "warm", "rev": 1}
NUM = "一二三四五六七八九十"
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def zh_num(n):
    if n <= 10:
        return NUM[n - 1]
    if n < 20:
        return "十" + NUM[n - 11]
    return NUM[n // 10 - 1] + "十" + (NUM[n % 10 - 1] if n % 10 else "")


def zh_date(y, m, d):
    return f"{zh_num(m)}月{zh_num(d)}日"


def text(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s)).replace("\n", " ").strip()


def build(date, queues, wrap, question, outdir):
    y, m, d = map(int, date.split("-"))
    tags = [q[0][1].rstrip("。") for q in queues["domains"]]
    titles = [q[1][1] for q in queues["domains"]]
    intro = (f"早安，陳老師。今天是{zh_date(y, m, d)}，這是你的跨領域學習時間。"
             f"今天走過三個地方：{'、'.join(tags)}。")
    kq = [["zh", intro], ["pause", 1000]]
    for i, q in enumerate(queues["domains"]):
        kq.append(["zh", f"第{NUM[i]}個領域，"])
        kq += q
        kq.append(["pause", 1500])
    kq += [["zh", "好，我們把三件事串起來。"], ["zh", wrap], ["pause", 800],
           ["zh", "留一個問題給你，在路上慢慢想。" + question], ["pause", 800],
           ["zh", "謝謝你的收聽。祝你今天教學順利，路上平安。"]]
    pub = lambda hhmm: f"{date}T{hhmm}:00+08:00"
    scripts = {
        f"{date}-knowledge": dict(
            title=f"{date} 知識軌：" + "、".join(tags),
            description="；".join(f"{t}：{s}" for t, s in zip(tags, titles)),
            pub=pub("07:01"), queue=kq, **VOICE),
        f"{date}-english": dict(
            title=f"{date} 英文軌：詞塊與跟讀",
            description="間隔複習、短文、5 個詞塊（例句附中文並停頓跟讀）、句型與輸出練習。英文為美式發音。",
            pub=pub("07:00"), queue=queues["english"], **VOICE),
    }
    lesson = os.path.join(root, "lessons", f"{date}.json")
    if os.path.exists(lesson):  # the English-lesson format replaces the page's read-aloud queue
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import lesson_to_script
        scripts[f"{date}-english"] = lesson_to_script.build_script(json.load(open(lesson, encoding="utf-8")))
        print("english episode built from", lesson)
    os.makedirs(outdir, exist_ok=True)
    for k, v in scripts.items():
        json.dump(v, open(os.path.join(outdir, k + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("wrote", k)


def from_html(path):
    s = open(path, encoding="utf-8").read()
    m = re.search(r'class="date">\s*(\d{4})\.(\d{2})\.(\d{2})', s)
    date = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    def q(sec_id):
        mm = re.search(r'<section[^>]*id="%s"[^>]*data-q="([^"]*)"' % sec_id, s)
        return json.loads(html.unescape(mm.group(1)))
    queues = {"domains": [q("sec-d1"), q("sec-d2"), q("sec-d3")], "english": q("english")}
    w = re.search(r'<section class="wrapup">.*?<p>(.*?)</p>\s*<p class="question">(.*?)</p>', s, re.S)
    return date, queues, text(w.group(1)), text(w.group(2))


if __name__ == "__main__":
    date, queues, wrap, question = from_html(sys.argv[1])
    build(date, queues, wrap, question, os.path.join(root, "scripts"))
