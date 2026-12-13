---
description: 掃描 raw_materials/ 並採「單檔完整直讀、每 2～4 頁高密度精讀直出 JSON、即時同步 GitHub」加速模式更新知識圖譜資料
---

# `/update` — 封閉範圍知識圖譜單檔直出與自動同步工作流（加速版）

當使用者輸入 `/update`（或指定進入自動連續處理模式）時，Antigravity Agent 請依序執行以下加速版標準流程：

## 步驟一：載入規範與掃描待處理檔案
1. 參照 `AGENT_PROMPT.md` 的 JSON Schema 與封閉範圍防超綱鐵律（不可腦補講義沒有的外部內容）。
2. 掃描 `raw_materials/<科目名稱>/` 底下的支援檔案（`.pdf`、`.pptx`、`.docx`、`.txt`、`.md`，略過 `~$` 暫存檔），比對 `data/<科目名稱>/meta.json` 篩選出尚未處理的檔案（同科目優先排講義、再排考卷）。
3. **每次處理只鎖定「1 個」檔案**（Strict One-File-Per-Run），嚴禁同時混讀多份教材。

## 步驟二：單次完整讀取與高密度直出 JSON
1. **一次完整讀取整份目標檔案**（不需拆成 10～15 頁批次分段讀取，亦不需拆成三輪分開自我審查）。
2. **單次直接生成完整 JSON**：
   - **講義（`chXX.json`）**：嚴格遵守**密度約束**——**平均每 2～4 頁實質內容的投影片，必須產出至少 1 個核心知識點（`type: "concept"`）**，確保從頭到尾頁數均勻涵蓋無漏頁；每 2～3 個知識點穿插 1 張 `type: "summary"` 對照表，並同步建立概念連線 `edges`。
   - **考卷（`examXX.json`）**：逐題完整收錄並撰寫白話 `key_trigger`、`explanation`、`distractor_analysis`，自動對應同科目既有知識點的 `linked_chapter_id`、`linked_concept_id` 與 `linked_page_ref`。

## 步驟三：更新目錄與即時推送 GitHub
1. 寫入 `data/<科目名稱>/chXX.json`（或 `examXX.json`），同步更新 `data/<科目名稱>/meta.json` 與 `data/catalog.json`，並驗證 JSON 語法合法與 ID 參照無誤。
2. 立即執行存檔點推送：
   - `git add data/`
   - `git commit -m "data(<科目名稱>): 新增《<檔名>》精讀資料與知識圖譜"`
   - `git push origin main`
3. 一般單次 `/update` 模式下，完成 1 檔後回報剩餘待處理數並提示輸入 `繼續` 或 `/update`；若使用者指定**無人值守全自動模式（Auto-Batch Mode）**，則不需等待回覆，自動進入下一個未處理檔案直到全部完成為止。
