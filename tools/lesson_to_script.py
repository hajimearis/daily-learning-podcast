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
 "closing_zh": "收尾：今天的小任務與預告",
 # design v2 (2026-12-23), write these every day:
 "story": {"en": "60-90 word monologue that reuses ALL chunks in a new situation",
           "zh": "一兩句中文大意", "questions": [{"q_en": "comprehension question", "a_en": "short model answer"}],   # 2 questions
           "retell_en": "25-35 word model retelling, for the 20/15/10-second retelling rounds"},
 # on each chunk also: "cue_en": "English paraphrase or situation that elicits the chunk" (used in the last recall round)
}
"""
import json
import os
import sys

NUM = "一二三四五六七八九十"
VOICE = {"voices": {"zh": "zh-TW-YunJheNeural", "en": "en-US-ChristopherNeural", "en2": "en-US-JennyNeural"},
         "pitch": {"zh": "-13Hz", "en": "-5Hz", "en2": "+0Hz"},
         "rate": {"zh": "+5%", "en": "+3%", "en-slow": "-40%", "en2": "+3%", "en2-slow": "-40%"},
         "fx": "warm", "rev": 4}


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
    return max(3000, int(len(text.split()) * 520 + 2000))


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
    need(3 <= len(L["chunks"]) <= 6, "need 3-6 chunks")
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
    st = L.get("story")
    if st:  # optional, but the daily routine should always write it (see PLAYBOOK, design v2)
        need(st.get("en") and st.get("zh") and st.get("retell_en"), "story needs en, zh, retell_en")
        need(1 <= len(st.get("questions", [])) <= 3, "story needs 1-3 questions")
        for q_ in st["questions"]:
            need(q_.get("q_en") and q_.get("a_en"), f"bad story question {q_}")
        sw = st["en"].lower()
        for c in L["chunks"]:
            if c["en"].lower() not in sw:
                print(f"warning: chunk '{c['en']}' not found verbatim in the story", file=sys.stderr)
    words = " ".join(line["en"] for line in L["passage"]).lower()
    for c in L["chunks"]:
        # only a warning: inflected forms ("shifts the focus") and placeholders (A, B) are fine
        key = [w for w in c["en"].lower().split() if len(w) > 1][:2]
        if key and not all(w.rstrip("s") in words for w in key):
            print(f"warning: chunk '{c['en']}' may not appear in the dialogue", file=sys.stderr)


GAP = 3500  # silence between the normal / slow / normal readings, so the ear can reset (Chen 2026-12-22)


def build_queue(L):
    """Commute-listening design (eyes on the road, nothing to write or look at):
    * few new items (3-5 chunks) but each one met many times, spaced inside the episode;
    * meaning first in Chinese, then sound: normal -> very slow -> normal, with real gaps;
    * long chunks are built from the end ("backward build-up") so the learner can hear and say them;
    * recall always asks first (Chinese cue, silence), answers second (Pimsleur-style anticipation);
    * three recall rounds (right after teaching, after the dialogue work, at the very end);
    * the dialogue is heard whole, then line by line with meaning, then whole again;
    * one take-away sentence to say aloud later in the day.
    """
    q = []
    Z = lambda t: q.append(["zh", t])
    P = lambda ms: q.append(["pause", ms])
    E = lambda t, kind="en": q.append([kind, t])

    def tri(text, kind="en", gap=GAP):
        """normal -> pause -> very slow -> pause -> normal -> long pause to repeat."""
        base = kind[:-5] if kind.endswith("-slow") else kind
        q.append([base, text]); q.append(["pause", gap])
        q.append([base + "-slow", text]); q.append(["pause", gap])
        q.append([base, text]); q.append(["pause", shadow(text)])
    voice_of = lambda spk: "en2" if spk == "B" else "en"
    chunks = L["chunks"]
    n = len(chunks)

    def recall(order, cue_ms=6000):
        for i in order:
            c = chunks[i]
            Z(c["zh"])
            P(cue_ms)
            E(c["en"])
            P(3200)

    # 0. opening
    Z(f"早安，陳老師。這裡是通勤英文課，今天是{zh_date(L['date'])}。")
    Z(f"今天的主題：{L['theme_zh']}。")
    Z("今天的目標：" + L["goal_zh"])
    Z(f"今天只學{zh_num(n)}個詞塊和一個句型，但每一個都會聽很多次。開車不用看、不用記，專心聽，聽到停頓就出聲說。")
    P(1000)

    # 1. warm-up retrieval of earlier chunks
    rev = L.get("review") or []
    if rev:
        Z("第一段，暖身。我說中文，停六秒，你先試著說英文，再聽答案。想不起來也沒關係，聽答案就是學習。")
        for r in rev[:3]:
            Z(r["zh"])
            P(6000)
            E(r["en"])
            P(3500)
            E(r["en"], "en-slow")
            P(2500)
        P(600)

    # 2. first listen
    Z("第二段，先聽一遍短對話，只要抓大意，不用全懂。")
    Z("帶著這個問題聽：" + L["gist_question_zh"])
    P(800)
    for line in L["passage"]:
        E(line["en"], voice_of(line["spk"]))
        P(500)
    P(1200)
    Z("答案是：" + L["gist_answer_zh"] + "沒聽懂的地方不要緊，等一下會一句一句慢慢拆開。")
    P(800)

    # 3. chunks: meaning, sound, backward build-up, one example, immediate recall
    Z(f"第三段，認識{zh_num(n)}個詞塊。每個我先說中文意思，再讓你聽三遍，慢速那一遍會特別慢。")
    for i, c in enumerate(chunks, 1):
        Z(f"第{zh_num(i)}個詞塊。意思是，{c['zh']}。")
        P(500)
        Z(c["note_zh"])
        P(500)
        words = c["en"].split()
        if len(words) >= 4:
            Z("這個詞塊比較長，我們從尾巴開始，一段一段加長。")
            for k in range(2, len(words)):
                E(" ".join(words[-k:]))
                P(2600)
        Z("現在聽整個詞塊，正常、很慢、再正常，每一次中間都有停頓，聽完就跟著念。")
        tri(c["en"])
        ex = c["examples"][0]
        Z("來看它怎麼用。")
        E(ex["en"])
        P(1500)
        Z(ex["zh"])
        P(600)
        E(ex["en"], "en-slow")
        P(shadow(ex["en"]))
        Z("換你說。" + c["drill"]["cue_zh"])
        P(7000)
        E(c["drill"]["answer_en"])
        P(3500)

    # 4. recall round 1 (reverse order)
    Z("第四段，第一次回想。我說中文，停六秒，你先說英文。")
    recall(list(reversed(range(n))))
    P(600)

    # 5. dialogue shadowing, meaning first
    Z("第五段，回到對話。每一句我先說中文意思，再念：正常、很慢、再正常，中間有停頓，你跟著念。跟的時候注意節奏和重音，快的地方連在一起，不要一個字一個字念。")
    for line in L["passage"]:
        Z(line["zh"])
        P(500)
        if len(line["en"].split()) >= 7:
            tri(line["en"], voice_of(line["spk"]))
        else:  # very short lines: one clear reading and a pause to repeat
            E(line["en"], voice_of(line["spk"]))
            P(shadow(line["en"]))

    # 6. pattern
    pat = L["pattern"]
    Z("第六段，今天的句型。")
    Z(pat["explain_zh"])
    tri(pat["frame_en"])
    ex = pat["examples"][0]
    E(ex["en"])
    P(1500)
    Z(ex["zh"])
    P(500)
    E(ex["en"], "en-slow")
    P(shadow(ex["en"]))
    Z("接下來換你替換，我說中文，停八秒，你說英文。")
    for d in pat["drills"]:
        Z(d["cue_zh"])
        P(8000)
        E(d["answer_en"])
        P(3500)

    # 7. recall round 2 (rotated order) before speaking
    if not L.get("story"):  # with a story, the story questions are the second retrieval round (keeps the episode near 25 min)
        Z("第七段，第二次回想，順序換一下。")
        recall([(i + 2) % n for i in range(n)], 6000)
    P(600)

    # 8. speaking
    st = L.get("story")
    if st:
        # new context, same chunks: input + comprehension questions answered in English (meaning-focused strands)
        Z("第七段，新的情境，同樣的詞塊。這是一小段短獨白，今天的詞塊會再出現一次。只要聽大意。")
        P(600)
        E(st["en"], "en2")
        P(1500)
        Z("接下來我用英文問你兩三個問題，停六秒，你用英文回答，說關鍵詞就可以，再聽示範答案。")
        for qa in st["questions"]:
            E(qa["q_en"])
            P(5500)
            E(qa["a_en"], "en2")
            P(3000)
        Z("中文大意是：" + st["zh"])
        P(800)
    Z("第八段，換你開口。我給你一個情境，停十秒，你用英文說一說，說得不完整也沒關係。")
    for sp in L["speak"][:2]:
        Z(sp["situation_zh"])
        P(10000)
        Z("我的示範。")
        E(sp["model_en"])
        P(1500)
        Z(sp["model_zh"])
        E(sp["model_en"], "en-slow")
        P(shadow(sp["model_en"]))

    # 8b. timed retelling, 4/3/2 style: same content, less time each round, so fluency rises
    if st:
        Z("第九段，限時複述。把剛才那段短獨白，用英文，用自己的話說出來，同一個內容說三次，時間一次比一次短。第一次，二十秒，開始。")
        P(20000)
        Z("第二次，十五秒，說得更順一點。")
        P(15000)
        Z("最後一次，十秒，只說最重要的。")
        P(10000)
        Z("聽我的示範。")
        E(st["retell_en"])
        P(shadow(st["retell_en"]))

    # 9. payoff: the dialogue once more at natural speed
    Z(f"第{zh_num(10 if st else 9)}段，最後再聽一次整段對話，正常速度。注意，你是不是比一開始聽懂更多。")
    P(800)
    for line in L["passage"]:
        E(line["en"], voice_of(line["spk"]))
        P(500)
    P(1500)

    # 10. final recall + take-away sentence + close
    if all(c.get("cue_en") for c in chunks):
        # last round: English-only cues, so the learner stops translating from Chinese
        Z("最後一次回想。這次我用英文給你提示，聽懂意思，停六秒，直接說出詞塊。")
        for i in [(i + 1) % n for i in range(n)]:
            E(chunks[i]["cue_en"], "en2")
            P(6000)
            E(chunks[i]["en"])
            P(3200)
    else:
        Z("最後一次回想，我說中文，停六秒，你說英文。")
        recall([(i + 1) % n for i in range(n)], 6000)
    take = pat["examples"][0]
    Z("今天帶走這一句。今天任何時候，走路、等紅燈，大聲說三次。")
    tri(take["en"])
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
            t += len(v.split()) * (0.85 if kind.endswith("slow") else 0.4)
    return t


def build_script(L):
    validate(L)
    chunks = L["chunks"]
    return dict(
        title=f"{L['date']} 英文課：{L['theme_zh']}",
        description=("通勤英文課。" + L["goal_zh"] + " 今日詞塊：" + "、".join(c["en"] for c in chunks)
                     + "。流程：間隔複習、聽對話、拆解詞塊、跟讀、回想、句型替換、新情境短獨白與英文問答、開口練習、限時複述、再聽一遍、英文提示回想。"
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
