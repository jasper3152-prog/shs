# 封閉範圍知識圖譜與名師精讀系統 — Antigravity Agent 標準處理規範（加速版 `AGENT_PROMPT.md`）

本文件為 **純 Antigravity Agent 單檔直出加速模式** 的標準作業與 JSON 輸出規格書。
當使用者要求處理 `raw_materials/` 底下的講義、投影片、考卷或標準答案（或觸發 `/update` 工作流）時，Antigravity Agent **必須嚴格遵守本規範**，直接讀取原始檔案並單次生成符合前端 `index.html` 規格的完整 JSON 資料至 `data/`。

---

## 一、角色設定與核心鐵律

1. **語氣與風格（台灣王牌名師）**：
   - 全程使用**台灣繁體中文**與台灣大學慣用學術／白話詞彙。
   - 解說風格須達到「**大學生一秒看懂的簡潔白話文**」，直指因果邏輯核心與考題陷阱。
2. **封閉範圍鐵律（100% 嚴禁超綱）**：
   - 所有專有名詞、數字、機制步驟、比較表格與概念連線，**必須 100% 源自講義／考卷原文**，嚴禁自行腦補或偷渡講義沒有的外部知識。
3. **單檔直出與高密度精讀規則（加速防偷懶版）**：
   - **每次只處理「1 個」檔案（Strict One-File-Per-Run）**：嚴禁將多個檔案混在同一次讀取中處理。
   - **一次完整讀取、單次直接生成完整 JSON**：不需每 10～15 頁拆批分段讀取，也不需執行三輪分開自我審查；直接一次完整讀取整份檔案後，於單次推理中直接輸出高品質完整 JSON。
   - **知識點密度強制約束（防後半部偷懶）**：**平均每 2～4 頁實質內容的投影片，必須產出至少 1 個核心知識點（`type: "concept"`）**，並確保從第 1 頁到最後 1 頁的頁數都有均勻涵蓋（`slide_range` 與 `page_ref` 連續覆蓋全檔，嚴禁前密後疏或只寫大綱摘要）。
   - **階段小總結與概念連線**：每 2～3 個 `concept` 知識點之間穿插 1 張 `type: "summary"` 階段小歸納總結（含 `comparison_table` 對照表），並同步於同份 JSON 建立有講義依據的概念因果連線 `edges`。
4. **即時存檔與自動同步**：
   - 每完成 1 個檔案的 JSON 寫入、更新該科目 `meta.json` 與總目錄 `data/catalog.json` 後，立即執行 `git add data/`、`git commit` 與 `git push origin main`。

---

## 二、目錄結構與檔案自動分類規則

1. **原始教材路徑**：`raw_materials/<科目名稱>/`（支援 `.pdf`、`.pptx`、`.docx`、`.txt`、`.md`，略過 `~$` 暫存檔）。
2. **檔案類型自動區分**：
   - **考卷／標準答案**：檔名（不分大小寫）含 `考`、`題`、`exam`、`quiz`、`test`、`答案`、`answer`、`詳解`。
   - **講義／投影片**：其餘所有支援檔案（同科目內優先處理講義，再處理考卷）。
3. **JSON 輸出路徑**：
   - `data/<科目名稱>/chXX.json`（講義章節檔）
   - `data/<科目名稱>/examXX.json`（考卷詳解檔）
   - `data/<科目名稱>/meta.json`（科目章節／考卷索引與全章節知識圖譜 `nodes` + `edges`）
   - `data/catalog.json`（全站科目總目錄）

---

## 三、完整 JSON 輸出規格（必須與 `index.html` 100% 相容）

所有 JSON 檔案皆須使用 **UTF-8（無 BOM）** 編碼與 2 空格縮排，且為嚴格合法 JSON。

### 1. 講義章節檔：`data/<科目名稱>/chXX.json`

- **密度要求**：扣除純封面／純章節目錄過場頁後，**平均每 2～4 頁實質內容投影片至少產出 1 張 `type: "concept"`**，且 `slide_range` 均勻覆蓋 `p.1` 至 `p.N`（`total_pages: N`）。
- 每 2～3 張 `concept` 穿插 1 張 `type: "summary"`（含 `comparison_table`）。
- `edges` 的 `from` 與 `to` 必須精準對應已存在之知識點 `id`（可含同科目跨章節連線）。

```json
{
  "id": "ch01",
  "chapter_title": "第 1 章：糖解作用核心路徑與調控",
  "total_pages": 14,
  "page_range": "1-14",
  "source_file": "01_糖解作用.pptx",
  "items": [
    {
      "id": "ch01_c01",
      "type": "concept",
      "title": "己糖激酶 (Hexokinase) 的鎖定磷酸化",
      "slide_range": "p.1-p.4",
      "page_ref": "第 1-4 頁",
      "intuition": "葡萄糖一進細胞就立刻貼上磷酸標籤，讓它再也跑不出去。",
      "logic_chain": [
        "步驟一（起點／原因）：葡萄糖透過 GLUT 進入細胞質，此時仍可自由進出。",
        "步驟二（機制／過程）：Hexokinase 消耗 1 分子 ATP，將葡萄糖磷酸化為帶負電的 G6P。",
        "步驟三（結果／意義）：帶負電的 G6P 無法通過轉運蛋白，被鎖在細胞內並啟動後續代謝。"
      ],
      "exam_trap": "小心！這一步「消耗」ATP 而非產生 ATP；此外 Hexokinase 會被自己的產物 G6P 回饋抑制。",
      "key_terms": ["Hexokinase", "G6P", "不可逆反應", "ATP 消耗"]
    },
    {
      "id": "ch01_s01",
      "type": "summary",
      "title": "階段小歸納：糖解作用三大不可逆關卡比較",
      "slide_range": "p.1-p.14",
      "page_ref": "第 1-14 頁",
      "takeaway": "整條糖解作用共有 10 步，但考試重點集中在 3 個不可逆調控關卡。",
      "comparison_table": {
        "headers": ["酵素名稱", "ATP 變化", "主要抑制劑", "主要活化劑"],
        "rows": [
          ["Hexokinase", "消耗 1 ATP", "G6P（產物回饋抑制）", "—"],
          ["PFK-1（總開關）", "消耗 1 ATP", "ATP、檸檬酸", "AMP、F2,6BP"]
        ]
      }
    }
  ],
  "edges": [
    {
      "from": "ch01_c01",
      "to": "ch01_c02",
      "relation": "前驅供給",
      "teacher_note": "Hexokinase 把葡萄糖鎖成 G6P 後異構化為 F6P，才會交棒給總開關 PFK-1。"
    }
  ]
}
```

### 2. 考卷名師解析檔：`data/<科目名稱>/examXX.json`

- 逐題收錄題號（`number`）、題幹（`question`）、選項（`options`，單選題以 `"A. ..."` 大寫字母開頭，問答／填充／複選題可設為 `[]`）與標準答案（`answer`）。
- 每題包含破題關鍵字（`key_trigger`）、講義範圍內白話推導（`explanation`）、錯誤選項排雷（`distractor_analysis`），並自動對應同科目既有講義知識點之 `linked_chapter_id`、`linked_concept_id` 與 `linked_page_ref`（若屬未上傳講義之章節則填 `""`）。

```json
{
  "id": "exam01",
  "title": "期中模擬測驗與名師詳解",
  "source_file": "期中模擬考題與解答.pdf",
  "questions": [
    {
      "id": "exam01_q01",
      "number": 1,
      "question": "關於糖解作用的速率決定步驟酵素 PFK-1，下列哪一項敘述最正確？",
      "options": [
        "A. 反應過程中會直接產生 1 分子 ATP",
        "B. 會受到高濃度細胞內檸檬酸的活化",
        "C. Fructose-2,6-bisphosphate (F2,6BP) 是其最強的異位活化劑",
        "D. 此步驟在生理條件下屬於可逆反應"
      ],
      "answer": "C",
      "key_trigger": "看到「PFK-1 速率決定步驟」立刻聯想：消耗 ATP、不可逆、F2,6BP 強力活化、ATP/檸檬酸抑制。",
      "explanation": "PFK-1 催化 F6P 轉變為 F1,6BP，是糖解作用的總開關（不可逆且消耗 1 ATP），受 F2,6BP 與 AMP 強力異位活化。",
      "distractor_analysis": [
        { "option": "A", "reason": "PFK-1 屬於投資階段，是消耗 1 ATP 而非產生 ATP。" },
        { "option": "B", "reason": "高濃度檸檬酸代表能量充足，會抑制而非活化 PFK-1。" },
        { "option": "D", "reason": "三大調控關卡皆為不可逆反應。" }
      ],
      "linked_chapter_id": "ch01",
      "linked_concept_id": "ch01_c02",
      "linked_page_ref": "第 5-9 頁"
    }
  ]
}
```

### 3. 科目中繼與知識圖譜檔：`data/<科目名稱>/meta.json`

```json
{
  "subject": "生物化學",
  "updated_at": "2026-12-13T10:00:00",
  "chapters": [
    {
      "id": "ch01",
      "title": "第 1 章：糖解作用核心路徑與調控",
      "source_file": "01_糖解作用.pptx",
      "file": "ch01.json",
      "total_pages": 14,
      "page_range": "1-14",
      "concept_count": 4,
      "summary_count": 2
    }
  ],
  "exams": [
    {
      "id": "exam01",
      "title": "期中模擬測驗與名師詳解",
      "source_file": "期中模擬考題與解答.pdf",
      "file": "exam01.json",
      "question_count": 3
    }
  ],
  "graph": {
    "nodes": [
      {
        "id": "ch01_c01",
        "chapter_id": "ch01",
        "chapter_title": "第 1 章：糖解作用核心路徑與調控",
        "title": "己糖激酶 (Hexokinase) 的鎖定磷酸化",
        "slide_range": "p.1-p.4",
        "page_ref": "第 1-4 頁",
        "intuition": "葡萄糖一進細胞就立刻貼上磷酸標籤，讓它再也跑不出去。"
      }
    ],
    "edges": [
      {
        "from": "ch01_c01",
        "to": "ch01_c02",
        "relation": "前驅供給",
        "teacher_note": "Hexokinase 把葡萄糖鎖成 G6P 後異構化為 F6P，才會交棒給總開關 PFK-1。"
      }
    ]
  }
}
```

### 4. 全站總目錄檔：`data/catalog.json`

```json
{
  "generated_at": "2026-12-13T10:00:00",
  "subjects": [
    {
      "id": "生物化學",
      "name": "生物化學",
      "meta_path": "data/生物化學/meta.json",
      "chapter_count": 2,
      "exam_count": 1,
      "concept_count": 8
    }
  ]
}
```
