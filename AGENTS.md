# Study Hub 專案規範

本檔適用於全站與 `/update`。依使用者指定範圍完整閱讀原始教材，所有數值、機制、考點與連線均須有來源依據。

## 專案路徑與資料格式

- `index.html` 從 `data/catalog.json` 的 `subjects[].meta_path` 載入科目。沿用既有科目 ID 與目錄名，例如 `生化`、`細菌`。
- `raw_materials/<科目>/` 放原始教材，已由 Git 忽略。掃描與分類依 `.agent/workflows/update.md`。
- `data/<科目>/` 放講義 `chXX.json`、考卷 `examXX.json`、複習 `review_*.json`、精華 `essence.json` 及索引 `meta.json`。索引的 `chapters`、`exams`、`review` 分別登錄講義、考卷、複習與精華檔名。
- JSON 使用 UTF-8 無 BOM、兩格縮排。沿用同科目既有欄位與 ID，保留 `source_file` 和頁碼。章節 `items` 使用 `chXX_cNN`、`chXX_sNN`，連線包含 `from`、`to`、`relation`、`teacher_note`。
- 考卷 `questions` 逐題保留 `id`、`number`、`question`、`options`、`answer`，補齊 `key_trigger`、`explanation`、`distractor_analysis`。以 `linked_chapter_id`、`linked_concept_id`、`linked_page_ref` 連回講義，無對應資料時填空字串。

## 一、語言與專有名詞

全站一律使用臺灣繁體中文。交付前檢查並清除殘留簡體字。來源未附中文翻譯的專有名詞、作物名、基因名或縮寫，維持英文原文及大小寫，禁止擅自補譯。

## 二、筆記 JSON 與零重複原則

- 每張 `concept` 只講一個核心主題，或一組直接對比的對象，最多兩個屬。以 `slide_range`、`page_ref` 標明範圍，按主題切卡。階段歸納用 `summary`、`takeaway` 與比較表。
- `intuition` 限一句、最多 35 字，只點破核心，細節留給後文。
- `logic_chain` 每條只寫一個因果箭頭鏈或短句，最多 50 字。機制、生活史及實驗流程逐步拆條，標明關鍵條件與結果。禁止單條塞入 ①②③，禁止「圖表數據轉錄（p.xx）」「電顯圖示…」等元敘述前綴。
- `comparison_table` 用 `headers`、`rows` 集中呈現比較項目、配方與清單。表內已列的內容禁止在 `logic_chain` 重寫，只保留機制推導、流程與表格未涵蓋的補充。
- `exam_trap` 只寫反直覺陷阱、例外或易錯配對，禁止重抄內文。複習卡的 `bullets`、`traps` 沿用相同分工，重點整併後將 `transcription_notes` 設為 `[]`。

## 三、精華區橫向比對

跨章節或同屬不同種、亞種、致病型的總結，一律依下列順序呈現。

1. 該屬共同底色（`intuition`）限一句。
2. 橫向比較表只用精簡關鍵字，禁止長句。`essence.json` 沿用頂層 `headers` 與 `items[].tables[].rows`。
3. 同屬秒分口訣（`mnemonics`）最多三條，直指最容易混淆的差異。

## 四、圖片抽取與前端顯示

- 每個知識點最多三張圖，無必要時用空陣列。只留結構、機制、曲線、膠片或圖譜等文字難以取代的圖，排除純文字、裝飾圖、重複簡圖與已製成表格的頁面。
- PDF 以 `dpi=220` 渲染，用 Pillow 比對背景色、自動裁切四周純色留白，保留 12px 內距，輸出 WebP `quality=88`。全白頁或找不到內容邊界時跳過，不建立空圖或連結。
- 講義圖存於 `assets/images/<科目>/chXX_pNN.webp`，複習圖存於 `assets/images/<科目>/review/rXX_pNN.webp`。同頁多圖可加字母後綴。填入 `images[]` 的 `src`、`page`、`caption`，路徑從專案根目錄起算。
- 圖上關鍵標註與手寫小字同步轉錄到對應卡片文字或表格。檢查圖片能載入、圖例完整、窄螢幕表格可橫向捲動，空白註記區塊須隱藏。

## 五、交付驗證與原子提交

每次修改筆記 JSON 或程式後，先執行簡短 Python 驗證腳本，修正錯誤並重跑至通過。

1. 用 `json.load` 解析所有新增或修改的 JSON。
2. 彙整同科目各章 `items[].id`，逐一核對章節 `edges` 與 `meta.json` 的 `graph.edges`，確保每個 `from`、`to` 都能對應實際項目，包含跨章連線。
3. 從專案根目錄逐一用 `Path.is_file()` 確認 `images[].src` 指向現有圖檔。
4. 掃描常見簡體字並人工複核，逐條檢查 `intuition`、`logic_chain` 與 `bullets` 的字數，修正超限內容。

驗證通過後同步更新相關科目的 `meta.json` 索引、計數、時間與 `graph.nodes`、`graph.edges`。科目或總數異動時同步更新 `data/catalog.json`，再驗證更新後的檔案。

每個任務或章節獨立提交。用 `git diff` 檢查變更，只以 `git add -- <本次檔案>` 暫存相關內容與配圖，核對 `git diff --cached` 後立即執行 `git commit`、`git push origin main`。確認推送成功後才開始下一個任務。
