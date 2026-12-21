#!/usr/bin/env python3
"""Turn a lesson (lessons/YYYY-MM-DD.json) into the English-lesson audio script
scripts/YYYY-MM-DD-english.json that the make-audio workflow turns into an mp3.

Usage:  python3 tools/lesson_to_script.py lessons/2026-12-18.json [--out scripts]

The episode is a commute English class built the way successful English-learning audio shows are:
  * a fixed, predictable structure every day (like EnglishPod / ESLPod);
  * listen first with only a gist question, explain, then replay the same dialogue at natural
    speed at the end so the learner hears how much more they understand (ESLPod);
  * prompt -> pause -> answer, so the learner tries before hearing the answer (Pimsleur's
    principle of anticipation), with the same chunks coming back several times in one episode
    and again on later days (graduated interval recall);
  * pause-and-repeat shadowing for chunks and dialogue lines;
  * a short speaking round with situations from the learner's own life.

Lesson JSON (all strings; zh = Traditional Chinese for the Taiwanese teacher voice):
{
 "date": "2026-12-18",
 "theme_zh": "一句話主題",
 "goal_zh": "這堂課結束時你能說出的一句話（中文）",
 "gist_question_zh": "先帶著這個問題聽",   "gist_answer_zh": "答案",
 "passage": [ {"spk": "A", "en": "...", "zh": "..."}, {"spk": "B", ...}, ... ],   # 6-10 lines, A/B
 "chunks": [ {"en": "give voice to", "zh": "讓…發聲", "note_zh": "用法提醒 1-2 句",
              "examples": [ {"en": "...", "zh": "..."}, {"en": "...", "zh": "..."} ],
              "drill": {"cue_zh": "中文提示（用到這個詞塊的一句話）", "answer_en": "..."}  }, ... ],   # 4-6
 "review": [ {"zh": "...", "en": "..."} ],    # 0-5 earlier chunks that are due
 "pattern": {"frame_en": "...", "explain_zh": "...", "examples": [ {"en": "...", "zh": "..."} ],
             "drills": [ {"cue_zh": "...", "answer_en": "..."} ]},                  # 2-4 drills
 "speak": [ {"situation_zh": "...", "model_en": "...", "model_zh": "..."} ],       # 2-3
 "closing_zh": "收尾：今天的小任務與預告"
}
"""
import json
import os
import sys

NUM = "一二三四五六七八九十"
VOICE = {"voices": {"zh": "zh-TW-YunJheNeural", "en": "en-US-ChristopherNeural", "en2": "en-US-JennyNeural"},
         "pitch": {"zh": "-13Hz", "en": "-5Hz", "en2": "+0Hz"},
         "rate": {"zh": "+5%", "en": "+3%", "en-slow": "-22%", "en2": "+3%", "en2-slow": "-22%"},
         "fx": "warm", "rev": 3}


def zh_num(n):
    if n <= 10:
        return NUM[n - 1]
    if n < 20:
        return "十" + NUM[n - 11]
    return NUM[n // 10 - 1] + "十" + (NUM[n % 10 - 1] if n % 10 else "")


def zh_date(date):
    _, m, d = map(int, date.split("-"))
    return f"{zh_num(m)}月{zh_num(d)}日"


def shadow(text):
    """Pause long enough to repeat a phrase aloud."""
    return max(2200, int(len(text.split()) * 430 + 1400))


def need(cond, msg):
    if not cond:
        raise ValueError(msg)


def validate(L):
    for k in ("date", "theme_zh", "goal_zh", "gist_question_zh", "gist_answer_zh", "passage", "chunks",
              "pattern", "speak", "closing_zh"):
        need(L.get(k), f"missing {k}")
    need(6 <= len(L["passage"]) <= 10, "passage should have 6-10 lines")
    for line in L["passage"]:
        need(line.get("spk") in ("A", "B", "N") and line.get("en") and line.get("zh"), f"bad passage line {line}")
    need(4 <= len(L["chunks"]) <= 6, "need 4-6 chunks")
    for c in L["chunks"]:
        need(c.get("en") and c.get("zh") and c.get("note_zh") and c.get("examples") and c.get("drill"),
             f"incomplete chunk {c.get('en')}")
        need(c["drill"].get("cue_zh") and c["drill"].get("answer_en"), f"bad drill {c.get('en')}")
    p = L["pattern"]
    need(p.get("frame_en") and p.get("explain_zh") and p.get("examples") and 2 <= len(p.get("drills", [])) <= 4,
         "pattern needs frame_en, explain_zh, examples and 2-4 drills")
    need(2 <= len(L["speak"]) <= 3, "need 2-3 speak prompts")
    for s in L["speak"]:
        need(s.get("situation_zh") and s.get("model_en") and s.get("model_zh"), f"bad speak {s}")
    words = " ".join(line["en"] for line in L["passage"]).lower()
    for c in L["chunks"]:
        # only a warning: inflected forms ("shifts the focus") and placeholders (A, B) are fine
        key = [w for w in c["en"].lower().split() if len(w) > 1][:2]
        if key and not all(w.rstrip("s") in words for w in key):
            print(f"warning: chunk '{c['en']}' may not appear in the dialogue", file=sys.stderr)


def build_queue(L):
    q = []
    Z = lambda t: q.append(["zh", t])
    P = lambda ms: q.append(["pause", ms])
    E = lambda t, kind="en": q.append([kind, t])
    def tri(text, kind="en"):
        """Say a sentence normal -> slow -> normal, then pause so the learner can repeat it."""
        slow = kind + "-slow" if not kind.endswith("-slow") else kind
        base = kind[:-5] if kind.endswith("-slow") else kind
        q.append([base, text]); q.append(["pause", 500])
        q.append([base + "-slow", text]); q.append(["pause", 500])
        q.append([base, text]); q.append(["pause", shadow(text)])
    voice_of = lambda spk, slow=False: ("en2" if spk == "B" else "en") + ("-slow" if slow else "")

    # 0. opening: goal and map of the lesson
    Z(f"早安，陳老師。這裡是通勤英文課，今天是{zh_date(L['date'])}。")
    Z(f"今天的主題：{L['theme_zh']}。")
    Z(f"這堂課結束的時候，你會說：{L['goal_zh']}")
    Z("流程每天一樣：先暖身複習，聽一遍對話，拆解詞塊，跟著念，最後換你開口。聽到停頓，就出聲說，不用看任何東西。")
    P(1000)

    # 1. warm-up: retrieval of earlier chunks (anticipation)
    if L.get("review"):
        Z("第一段，暖身複習。我說中文，停四秒，你先試著說英文，然後聽答案。")
        for r in L["review"]:
            Z(r["zh"])
            P(4000)
            E(r["en"], "en-slow")
            P(1200)
        P(600)

    # 2. first listen, gist only
    Z("第二段，先聽一遍對話，不用全懂。")
    Z("帶著這個問題聽：" + L["gist_question_zh"])
    P(800)
    for line in L["passage"]:
        E(line["en"], voice_of(line["spk"]))
        P(450)
    P(1200)
    Z("你抓到了嗎？答案是：" + L["gist_answer_zh"] + "沒聽懂的地方不要緊，等一下一句一句拆開。")
    P(800)

    # 3. take-away: chunks taught, shadowed, and tried at once
    Z(f"第三段，拆解{zh_num(len(L['chunks']))}個詞塊。每個我會說意思、用法、兩個例句，然後請你跟著念。")
    for i, c in enumerate(L["chunks"], 1):
        Z(f"第{zh_num(i)}個詞塊。")
        E(c["en"])
        P(900)
        Z(f"意思是，{c['zh']}。{c['note_zh']}")
        for ex in c["examples"][:1]:  # audio keeps one example (the page shows both) to leave room for normal-slow-normal repeats
            E(ex["en"])
            P(600)
            Z(ex["zh"])
            P(400)
        Z("跟我念，正常、慢速、再正常。")
        tri(c["en"])
        Z("現在換你：" + c["drill"]["cue_zh"])
        P(5000)
        E(c["drill"]["answer_en"], "en-slow")
        P(1300)

    # 4. back to the dialogue: line-by-line shadowing with meaning
    Z("第四段，回到對話。每一句我念三次：正常速度、慢速、再一次正常速度。念完停一下，你跟著念，然後我說中文意思。")
    for line in L["passage"]:
        tri(line["en"], voice_of(line["spk"]))
        Z(line["zh"])
        P(500)

    # 5. second retrieval round on today's chunks
    Z("第五段，重點回想。我說中文，停四秒，你先說英文。")
    for c in L["chunks"]:
        Z(c["zh"])
        P(4000)
        E(c["en"], "en-slow")
        P(1200)
    P(600)

    # 6. sentence pattern with substitution drills
    pat = L["pattern"]
    Z("第六段，今天的句型。")
    E(pat["frame_en"])
    P(800)
    Z(pat["explain_zh"])
    for ex in pat["examples"]:
        E(ex["en"])
        P(600)
        Z(ex["zh"])
        P(400)
    Z("跟我念，正常、慢速、再正常。")
    tri(pat["frame_en"])
    Z("接下來換你替換，我說中文，停五秒，你說英文。")
    for d in pat["drills"]:
        Z(d["cue_zh"])
        P(5500)
        E(d["answer_en"], "en-slow")
        P(1500)

    # 7. speaking round
    Z("第七段，換你開口。我給你一個情境，停八秒，你用英文說。")
    for s in L["speak"]:
        Z(s["situation_zh"])
        P(8000)
        Z("我的示範。")
        E(s["model_en"])
        P(700)
        Z(s["model_zh"])
        Z("跟我念，正常、慢速、再正常。")
        tri(s["model_en"])

    # 8. payoff: the same dialogue at natural speed
    Z("第八段，最後再聽一次整段對話，這次是正常速度。注意，你是不是比一開始聽得懂更多。")
    P(800)
    for line in L["passage"]:
        E(line["en"], voice_of(line["spk"]))
        P(450)
    P(1500)

    # 9. close: quick recap, today's micro-task
    Z("收個尾。")
    Z(L["closing_zh"])
    Z("謝謝你的收聽。祝你今天教學順利，路上平安。")
    return q


def estimate_seconds(q):
    t = 0.0
    for kind, v in q:
        if kind == "pause":
            t += v / 1000
        elif kind == "zh":
            t += len(v) * 0.27
        else:
            t += len(v.split()) * (0.55 if kind.endswith("slow") else 0.4)
    return t


def build_script(L):
    validate(L)
    chunks = L["chunks"]
    return dict(
        title=f"{L['date']} 英文課：{L['theme_zh']}",
        description=("通勤英文課。" + L["goal_zh"] + " 今日詞塊：" + "、".join(c["en"] for c in chunks)
                     + "。流程：複習、聽對話、拆解詞塊、跟讀、回想、句型替換、開口練習、再聽一遍。"
                     "英文為美式發音，聽到停頓請出聲練習。"),
        pub=f"{L['date']}T07:00:00+08:00", queue=build_queue(L), **VOICE)


def main(argv):
    path = argv[1]
    out = argv[argv.index("--out") + 1] if "--out" in argv else os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
    L = json.load(open(path, encoding="utf-8"))
    script = build_script(L)
    os.makedirs(out, exist_ok=True)
    target = os.path.join(out, f"{L['date']}-english.json")
    json.dump(script, open(target, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("wrote", target, "| about", round(estimate_seconds(script["queue"]) / 60, 1), "minutes")


if __name__ == "__main__":
    main(sys.argv)
