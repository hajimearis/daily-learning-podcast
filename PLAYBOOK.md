# 每日學習 Podcast：每日作業手冊（給排程任務讀）

## 流程
1. 排程任務先寫英文課 `lessons/YYYY-MM-DD.json`（格式見下方「英文課 lesson」，範例 `lessons/2026-12-18.json`），
   再執行 `python3 tools/page_to_scripts.py <page.html>`：知識軌腳本由頁面的 data-q 產生；英文軌腳本在 lessons 檔存在時
   改由 lesson 產生（也可單獨執行 `python3 tools/lesson_to_script.py lessons/YYYY-MM-DD.json`）。
2. 把 `lessons/`、`scripts/` 的新檔 commit 並 push 到 main。push 會自動觸發 GitHub Actions（make-audio）合成 mp3。
3. **合成會自己做完，不需要人工，也不需要排程任務等它**：
   - 每個語音片段都有快取，中斷、被取消或服務暫時拒絕都不會白做；
   - 台北 06:35–11:35 每 30 分鐘有排程補跑，直到缺的 mp3 都出現；
   - 只處理最近 3 天的腳本，舊腳本不會卡住今天的；
   - 工作本身有 30 分鐘預算，用完會乾淨結束，由下一次補跑接手。
4. 不要取消正在跑的 make-audio，也不要為了「重跑」而改 scripts 內容。若想立刻再補一次：
   `gh api -X POST repos/hajimearis/daily-learning-podcast/actions/workflows/make-audio.yml/dispatches -f ref=main`
   （不要用 `gh workflow run`，GraphQL 被擋）。要強制重建才把 script 的 `rev` 加 1。
5. 排程任務最後可以查一次 `origin/main` 有沒有 `episodes/YYYY-MM-DD-*.mp3`，沒有就在訊息裡說「音檔由自動補跑完成，稍後可聽」即可。
   本機（排程沙盒）連不到語音服務，合成只能在 GitHub Actions 上進行。

## scripts JSON 格式
```
{"title": "...", "description": "...", "pub": "YYYY-MM-DDT07:00:00+08:00",
 "queue": [["zh","中文句子"],["en","English sentence"],["en-slow","slow English"],["pause",4000]],
 "voices": {"zh":"zh-TW-YunJheNeural","en":"en-US-ChristopherNeural"},
 "pitch": {"zh":"-13Hz","en":"-5Hz"},
 "rate": {"zh":"+5%","en":"+3%","en-slow":"-22%"},
 "fx": "warm", "rev": 1}
```
voices / pitch / rate / fx 請每天原樣照抄上面這組（Chen 已確認：台灣腔低沉男聲、美式英文）。
zh 片段每句不超過約 40 字，句末用全形標點；數字寫成口語（「百分之三點一」），縮寫如 IMF 可直接寫。

## 圖像頁
`tools/page/build_page.py` + `page_template.html`：複製到工作目錄，替換其中的內容資料
（DOMAINS、REVIEW、CHUNKS、PATTERN、PASSAGE_*、OUTPUT_EX、開場與共通思考的文字、scripts 的 title/description/pub），
執行 `python3 build_page.py out.html page_template.html scriptsdir/` 即可同時產出頁面與兩份 scripts JSON，
頁面與音檔使用同一份 queue。頁面發佈到既有 artifact（網址見排程提示，更新前先 read），capabilities 維持 `db`，
卡片進度存在 db 的 `cards` 集合（文件 id = 詞塊 slug；欄位 streak, n, last, due, status）。

## 英文課 lesson（英文軌的唯一內容來源）
英文軌是「通勤線上英文課」，約 16–18 分鐘，結構每天固定（參考 ESLPod、EnglishPod、BBC 6 Minute English、Pimsleur 的做法）：
暖身複習（中文提示、停頓、答案）→ 先聽一遍對話只抓大意 → 拆解 4–6 個詞塊（意思、用法、兩個例句、跟讀、立刻試說）
→ 回到對話逐句跟讀並講中文意思 → 詞塊回想第二輪 → 句型與替換練習 → 開口練習（情境，停八秒）→ 正常速度再聽一遍對話 → 收尾與小任務。
lesson 的欄位與限制寫在 `tools/lesson_to_script.py` 開頭，範例見 `lessons/2026-12-18.json`。寫作原則：
- 對話 6–10 行，A、B 兩人（兩個美式英文聲音），自然口語，必須含今天所有詞塊與句型；內容取材當天三個領域的新聞，但說法要像人在聊天；
- 詞塊 4–6 個，來自今天對話；每個附 `note_zh`（用法、搭配或常見錯誤，一兩句）、兩個例句、一個 `drill`；
- 中文旁白（zh）裡盡量不要夾英文單字或片語，英文留給英文聲音念；中文每段不超過約 90 字；
- `review` 放間隔複習到期的舊詞塊（最多 5 個），`speak` 的情境要貼近陳老師的教學與生活；
- 頁面的英文區塊用同一份 lesson 的內容，頁面與音檔才一致。

## 英文跟讀語速（Chen 2026-12-21 要求，之後每天照做）
詞塊、對話逐句、句型、開口示範，每個要跟讀的英文都念三次：正常速度、慢速、再一次正常速度，然後停頓讓他跟讀（tools/lesson_to_script.py 的 tri()）。
為了時間，詞塊的例句在音檔只念第一個（頁面兩個都有）；第一次聽對話改用正常速度。英文課估計約 20 分鐘上下，不要再多加段落。


## 通勤聽說設計（Chen 2026-12-22 要求，取代上面的流程與跟讀速度說明）
目標：開車時只用耳朵，也能聽懂、記住。設計原則（tools/lesson_to_script.py 的 build_queue 開頭有說明）：
- 每天只教 3 個詞塊（最多 4）加 1 個句型；對話 5–6 行；複習最多 3 個；開口情境 2 個。少而重複多次。
- 每個詞塊：先中文意思與用法，再「從尾巴一段段加長」（4 個字以上），再正常、很慢（-40%）、正常三次，三次之間停 3.5 秒；再一個例句、立刻回想。
- 回想一律先給中文、停 6 秒、再給答案；每天三輪（教完後、句型後、結尾）。
- 對話：先聽一遍抓大意，再逐句「中文意思、三次朗讀」，最後正常速度再聽一次。短句（少於 7 個字）只念一次。
- 結尾「今天帶走這一句」，請他當天大聲說三次。估計總長約 20–24 分鐘。


## 英文課設計 v2（Chen 2026-12-23 要求：依英語教學專家的有效學習方式設計；以此段為最新，與上面衝突時以此為準）
依據：Nation 的四股設計（有意義的輸入、有意義的輸出、語言形式的學習、流暢度練習，四者要平衡）、Pimsleur 的間隔回想與先猜再聽答案、
shadowing 跟讀、4/3/2 限時複述（同一內容、時間越來越短）、可理解的輸入（比現有程度稍難一點）、詞塊在新情境中的重複出現。
每天的 lesson 在原有欄位之外，**必須再寫**：
- `story`：60–90 字的短獨白，把今天全部詞塊（逐字原樣）放進一個新情境；`zh` 一兩句中文大意；`questions` 2 題英文理解問答（q_en、短答案 a_en）；`retell_en` 25–35 字的複述示範。
- 每個 chunk 加 `cue_en`：用英文描述意思或情境，讓最後一輪回想不靠中文翻譯（結尾用英文提示回想）。
- `review`：不要再從卡片資料庫挑最舊的。執行 `python3 tools/pick_review.py YYYY-MM-DD`，它會依 1、3、7、14 天的間隔，從過去的 lessons 挑詞塊（最多 4 個，音檔只念前 3 個）；不依賴 Chen 有沒有在頁面上按「記得／不熟」。
流程（tools/lesson_to_script.py 已實作）：間隔複習 → 先聽對話只抓大意 → 詞塊（中文意思、尾巴加長、正常／很慢／正常、一個例句、立刻回想）→ 第一次回想 → 對話逐句跟讀（注意重音與連音）→ 句型與替換 → **新情境短獨白＋英文問答（取代第二次回想）** → 開口練習 → **限時複述 20／15／10 秒** → 再聽一遍對話 → **英文提示的最後回想** → 今天帶走這一句。
估計長度約 24–27 分鐘；`lesson_to_script.py` 會印出。頁面的英文區加一段「新情境短獨白」（原文、問答、中文大意）。
