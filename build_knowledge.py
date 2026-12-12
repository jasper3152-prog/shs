#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
封閉範圍知識圖譜與名師精讀學習系統 — 本機自動化資料處理腳本
功能：
1. 掃描 raw_materials/ 底下的各科目子資料夾。
2. 自動讀取 .pdf, .pptx, .docx, .txt, .md 並保留 [第 X 頁] 頁碼標記。
3. 自動區分「講義/投影片」與「考卷/標準答案」。
4. 講義執行 3 輪深度精煉（Pass 1 微粒切分與小總結 -> Pass 2 概念連線圖譜 -> Pass 3 防超綱審查）。
5. 考卷執行名師解題解析並自動對應到講義章節與知識點 ID。
6. 支援增量快取（比對檔案修改時間 mtime），未變動則跳過。
7. 自動更新各科目 meta.json 與總目錄 data/catalog.json。
"""

import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv
from google import genai
from google.genai import types

# 檔案讀取套件
from pypdf import PdfReader
from pptx import Presentation
from docx import Document

# ---------------------------------------------------------------------------
# 路徑與常數設定
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "raw_materials"
DATA_DIR = BASE_DIR / "data"

SUPPORTED_EXTENSIONS = {".pdf", ".pptx", ".docx", ".txt", ".md"}
EXAM_KEYWORDS = ("考", "題", "exam", "quiz", "test", "答案", "answer", "詳解")

# ---------------------------------------------------------------------------
# 工具函式
# ---------------------------------------------------------------------------

def load_config() -> Tuple[str, str]:
    """載入 .env 設定並檢查 API Key。"""
    load_dotenv(BASE_DIR / ".env")
    api_key = os.getenv("PRO_API_KEY", "").strip()
    model_name = os.getenv("MODEL_NAME", "gemini-2.5-pro").strip() or "gemini-2.5-pro"

    if not api_key or api_key == "你的AQ開頭API金鑰":
        print("❌ 錯誤：找不到有效的 PRO_API_KEY。")
        print("   請先將 .env.example 複製為 .env，並填入您的 Google GenAI API Key。")
        sys.exit(1)

    return api_key, model_name


def is_exam_file(filename: str) -> bool:
    """根據檔名關鍵字判斷是否為考卷或解答。"""
    lower_name = filename.lower()
    return any(kw in lower_name for kw in EXAM_KEYWORDS)


def extract_text_with_pages(file_path: Path) -> str:
    """讀取不同格式檔案並保留 [第 X 頁] 頁碼標記。"""
    ext = file_path.suffix.lower()
    pages: List[str] = []

    if ext == ".pdf":
        reader = PdfReader(str(file_path))
        for idx, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                pages.append(f"[第 {idx} 頁]\n{text}")

    elif ext == ".pptx":
        prs = Presentation(str(file_path))
        for idx, slide in enumerate(prs.slides, start=1):
            chunks: List[str] = []
            for shape in slide.shapes:
                if shape.has_text_frame:
                    txt = shape.text_frame.text.strip()
                    if txt:
                        chunks.append(txt)
                if shape.has_table:
                    for row in shape.table.rows:
                        row_cells = [c.text.strip() for c in row.cells if c.text.strip()]
                        if row_cells:
                            chunks.append(" | ".join(row_cells))
            # 也讀取講者備忘稿（若有）
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
                notes = slide.notes_slide.notes_text_frame.text.strip()
                if notes:
                    chunks.append(f"[講者備忘] {notes}")
            if chunks:
                pages.append(f"[第 {idx} 頁]\n" + "\n".join(chunks))

    elif ext == ".docx":
        doc = Document(str(file_path))
        current_page = 1
        current_lines: List[str] = []

        for para in doc.paragraphs:
            # 偵測手動分頁符號
            has_page_break = False
            for run in para.runs:
                if "w:br" in run._element.xml and 'w:type="page"' in run._element.xml:
                    has_page_break = True
                    break

            text = para.text.strip()
            if text:
                current_lines.append(text)

            if has_page_break or len(current_lines) >= 25:
                if current_lines:
                    pages.append(f"[第 {current_page} 頁]\n" + "\n".join(current_lines))
                    current_lines = []
                    current_page += 1

        for table in doc.tables:
            for row in table.rows:
                row_cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if row_cells:
                    current_lines.append(" | ".join(row_cells))

        if current_lines:
            pages.append(f"[第 {current_page} 頁]\n" + "\n".join(current_lines))

    elif ext in (".txt", ".md"):
        content = file_path.read_text(encoding="utf-8", errors="ignore").strip()
        if not content:
            return ""
        # 若原本已有 [第 X 頁] 標記就直接沿用
        if re.search(r"\[第\s*\d+\s*頁\]", content):
            return content
        lines = content.splitlines()
        chunk_size = 40
        for idx in range(0, len(lines), chunk_size):
            page_num = idx // chunk_size + 1
            block = "\n".join(lines[idx : idx + chunk_size]).strip()
            if block:
                pages.append(f"[第 {page_num} 頁]\n{block}")

    return "\n\n".join(pages)


def clean_json_response(raw_text: str) -> Any:
    """清理模型回傳的 JSON 字串並解析。"""
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


def call_gemini_json(
    client: genai.Client,
    model_name: str,
    prompt: str,
    step_label: str,
    max_retries: int = 2,
) -> Any:
    """呼叫 Gemini API 並強制輸出 application/json（temperature=0.2）。"""
    last_err: Optional[Exception] = None
    for attempt in range(1, max_retries + 1):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.2,
                    response_mime_type="application/json",
                ),
            )
            if not response.text:
                raise ValueError("模型回傳空內容")
            return clean_json_response(response.text)
        except Exception as exc:
            last_err = exc
            print(f"   ⚠️ [{step_label}] 第 {attempt} 次嘗試失敗：{exc}")
            if attempt < max_retries:
                time.sleep(2)
    raise RuntimeError(f"[{step_label}] 連續失敗：{last_err}")


# ---------------------------------------------------------------------------
# 講義 3 輪深度精煉 (Pass 1 -> Pass 2 -> Pass 3)
# ---------------------------------------------------------------------------

def refine_lecture_3_passes(
    client: genai.Client,
    model_name: str,
    subject_name: str,
    chapter_id: str,
    source_filename: str,
    raw_text: str,
) -> Dict[str, Any]:
    """對單一講義檔案執行 3 輪深度精煉。"""

    # --- Pass 1：微粒切分與階段小總結 ---
    print(f"   🔹 Pass 1/3：微粒切分與名師白話精煉...")
    pass1_prompt = f"""
你是一位台灣頂尖大學的王牌名師，擅長用「大學生一秒看懂的簡潔白話文」講解複雜觀念。
請將以下【{subject_name}】講義內容（檔名：{source_filename}）進行微粒切分與階段小總結。

【嚴格規則】
1. 只能使用下方提供的講義原文內容，嚴禁自行腦補或加入講義沒有的外部知識。
2. 按投影片／講義頁碼（每 3～5 頁為一個單位）切分為 `type: "concept"` 的知識點。
3. 每 2～3 個 `concept` 知識點之間，穿插一張 `type: "summary"` 的「階段小歸納總結」（必須包含 `comparison_table` 對照表）。
4. 知識點 ID 依序命名為 `{chapter_id}_c01`, `{chapter_id}_c02`...；總結 ID 依序命名為 `{chapter_id}_s01`, `{chapter_id}_s02`...。
5. 全程使用台灣繁體中文與台灣慣用學術／白話詞彙。

【輸出 JSON 格式】
{{
  "chapter_title": "簡潔明確的章節名稱（依據講義內容命名）",
  "page_range": "例如 1-18",
  "items": [
    {{
      "id": "{chapter_id}_c01",
      "type": "concept",
      "title": "知識點標題",
      "page_ref": "第 1-4 頁",
      "intuition": "一句話白話破題：讓大學生一秒聽懂這個觀念在幹嘛",
      "logic_chain": [
        "步驟一（原因/起點）...",
        "步驟二（機制/過程）...",
        "步驟三（結果/意義）..."
      ],
      "exam_trap": "老師劃重點與考題常見陷阱（若講義未提及陷阱，寫出最容易搞混的細節）",
      "key_terms": ["關鍵詞1", "關鍵詞2"]
    }},
    {{
      "id": "{chapter_id}_s01",
      "type": "summary",
      "title": "階段小歸納：XXX 核心比較",
      "page_ref": "第 1-8 頁",
      "takeaway": "一句話總結這幾頁的核心脈絡",
      "comparison_table": {{
        "headers": ["比較項目", "概念 A", "概念 B"],
        "rows": [
          ["核心差異", "...", "..."],
          ["關鍵條件/位置", "...", "..."]
        ]
      }}
    }}
  ]
}}

【講義原文】
{raw_text}
"""
    pass1_data = call_gemini_json(client, model_name, pass1_prompt, "Pass 1 微粒切分")

    # --- Pass 2：概念連線圖譜 ---
    print(f"   🔹 Pass 2/3：建立概念連線圖譜...")
    concepts_only = [
        item for item in pass1_data.get("items", []) if item.get("type") == "concept"
    ]
    pass2_prompt = f"""
你是一位台灣頂尖大學的王牌名師，正在為學生建立「知識點因果關係圖譜」。
請分析以下【{subject_name}】章節的知識點清單，找出知識點之間明確的邏輯關係（例如：因果推動、異位調控、前驅供給、條件對比、抑制回饋等）。

【嚴格規則】
1. `from` 與 `to` 必須完全吻合下方知識點的 `id`。
2. 只能建立講義原文有根據的關聯，不要硬湊無關的連線。
3. `teacher_note` 請用老師的白話口吻，一句話講清楚「為什麼 A 會影響/連到 B」。

【輸出 JSON 格式】
{{
  "edges": [
    {{
      "from": "{chapter_id}_c01",
      "to": "{chapter_id}_c02",
      "relation": "因果推動 / 前驅供給 / 負回饋抑制 / 對比",
      "teacher_note": "老師白話連線解說..."
    }}
  ]
}}

【知識點清單】
{json.dumps(concepts_only, ensure_ascii=False, indent=2)}
"""
    pass2_data = call_gemini_json(client, model_name, pass2_prompt, "Pass 2 概念連線")

    # --- Pass 3：防超綱審查 ---
    print(f"   🔹 Pass 3/3：執行防超綱審查（100% 鎖定考試範圍）...")
    combined_draft = {
        "chapter_title": pass1_data.get("chapter_title", source_filename),
        "page_range": pass1_data.get("page_range", ""),
        "items": pass1_data.get("items", []),
        "edges": pass2_data.get("edges", []),
    }
    pass3_prompt = f"""
你是一位極度嚴謹的「封閉範圍防超綱審查官」。
你的任務是比對【草稿 JSON】與【原始講義內容】，刪除或改寫任何「講義原文沒提到、屬於網路外部知識或延伸補充」的內容，確保 100% 鎖定考試範圍！

【審查原則】
1. 保留王牌名師的白話語氣與結構，但所有「專有名詞、數字、機制步驟、比較項目、連線關係」都必須在原始講義找得到依據。
2. 若發現草稿偷渡了講義以外的知識，請直接刪除該句或改寫為符合講義的描述。
3. 維持與輸入完全相同的 JSON 結構輸出（包含 `chapter_title`, `page_range`, `items`, `edges`）。

【草稿 JSON】
{json.dumps(combined_draft, ensure_ascii=False, indent=2)}

【原始講義內容】
{raw_text}
"""
    final_data = call_gemini_json(client, model_name, pass3_prompt, "Pass 3 防超綱審查")
    final_data["id"] = chapter_id
    final_data["source_file"] = source_filename
    return final_data


# ---------------------------------------------------------------------------
# 考卷與標準答案：名師解題解析
# ---------------------------------------------------------------------------

def refine_exam(
    client: genai.Client,
    model_name: str,
    subject_name: str,
    exam_id: str,
    source_filename: str,
    raw_text: str,
    all_concepts: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """針對考卷與標準答案生成名師解題解析，並對應至講義知識點。"""
    print(f"   📝 解析考卷與標準答案：{source_filename}...")

    concept_index = [
        {
            "chapter_id": c["chapter_id"],
            "concept_id": c["id"],
            "title": c["title"],
            "page_ref": c.get("page_ref", ""),
            "key_terms": c.get("key_terms", []),
        }
        for c in all_concepts
    ]

    exam_prompt = f"""
你是一位台灣頂尖大學的王牌名師，正在為學生撰寫【{subject_name}】考卷逐題詳解。
請讀取下方【考卷／解答原文】，並參考【已建立的講義知識點索引】，輸出結構化 JSON。

【嚴格規則】
1. 逐題整理題目、選項（若為問答/計算題，options 可為空陣列 `[]`）、標準答案。
2. 每題必須包含：
   - `key_trigger`：破題關鍵字（看到題目哪幾個字就要立刻反應什麼觀念）。
   - `explanation`：完全依據講義範圍內的推導過程（白話好懂）。
   - `distractor_analysis`：錯誤選項排雷（說明每個錯誤選項為什麼錯、陷阱在哪；若無選項則留空陣列 `[]`）。
3. 請從【講義知識點索引】中找出最相關的考點，填入 `linked_chapter_id`、`linked_concept_id` 與 `linked_page_ref`（若索引為空或無對應，填 `""`）。
4. 全程使用台灣繁體中文。

【輸出 JSON 格式】
{{
  "title": "考卷名稱（依據檔名或內容命名）",
  "questions": [
    {{
      "id": "{exam_id}_q01",
      "number": 1,
      "question": "題目完整敘述...",
      "options": ["A. ...", "B. ...", "C. ...", "D. ..."],
      "answer": "B",
      "key_trigger": "破題關鍵字...",
      "explanation": "講義範圍內推導...",
      "distractor_analysis": [
        {{"option": "A", "reason": "錯誤原因..."}},
        {{"option": "C", "reason": "錯誤原因..."}}
      ],
      "linked_chapter_id": "ch01",
      "linked_concept_id": "ch01_c01",
      "linked_page_ref": "第 1-4 頁"
    }}
  ]
}}

【講義知識點索引】
{json.dumps(concept_index, ensure_ascii=False, indent=2)}

【考卷／解答原文】
{raw_text}
"""
    exam_data = call_gemini_json(client, model_name, exam_prompt, "考卷名師解析")
    exam_data["id"] = exam_id
    exam_data["source_file"] = source_filename
    return exam_data


# ---------------------------------------------------------------------------
# 主流程：掃描科目、增量快取、更新 meta.json 與 catalog.json
# ---------------------------------------------------------------------------

def process_subject(
    client: genai.Client,
    model_name: str,
    subject_dir: Path,
) -> Optional[Dict[str, Any]]:
    """處理單一科目資料夾，回傳該科目的目錄摘要。"""
    subject_name = subject_dir.name
    files = sorted(
        [
            f
            for f in subject_dir.iterdir()
            if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS and not f.name.startswith("~$")
        ],
        key=lambda p: p.name,
    )

    if not files:
        print(f"⏭️  科目「{subject_name}」資料夾內尚無支援的檔案，跳過。")
        return None

    print(f"\n📚 開始處理科目：【{subject_name}】（共 {len(files)} 個檔案）")
    out_dir = DATA_DIR / subject_name
    out_dir.mkdir(parents=True, exist_ok=True)

    cache_path = out_dir / ".cache_manifest.json"
    cache: Dict[str, Any] = {}
    if cache_path.exists():
        try:
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
        except Exception:
            cache = {}

    lecture_files = [f for f in files if not is_exam_file(f.name)]
    exam_files = [f for f in files if is_exam_file(f.name)]

    chapters_meta: List[Dict[str, Any]] = []
    all_concepts: List[Dict[str, Any]] = []
    all_nodes: List[Dict[str, Any]] = []
    all_edges: List[Dict[str, Any]] = []

    # 1. 處理所有講義檔案
    for idx, fpath in enumerate(lecture_files, start=1):
        ch_id = f"ch{idx:02d}"
        out_file = f"{ch_id}.json"
        out_path = out_dir / out_file
        stat = fpath.stat()
        cache_entry = cache.get(fpath.name)

        if (
            cache_entry
            and cache_entry.get("mtime") == stat.st_mtime
            and cache_entry.get("size") == stat.st_size
            and cache_entry.get("output_file") == out_file
            and out_path.exists()
        ):
            print(f"   ⚡ 快取命中（未變動），跳過：{fpath.name}")
            ch_data = json.loads(out_path.read_text(encoding="utf-8"))
        else:
            print(f"   📖 讀取講義：{fpath.name}")
            raw_text = extract_text_with_pages(fpath)
            if not raw_text.strip():
                print(f"   ⚠️ 檔案內容為空，跳過：{fpath.name}")
                continue
            ch_data = refine_lecture_3_passes(
                client, model_name, subject_name, ch_id, fpath.name, raw_text
            )
            out_path.write_text(
                json.dumps(ch_data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            cache[fpath.name] = {
                "mtime": stat.st_mtime,
                "size": stat.st_size,
                "kind": "lecture",
                "output_file": out_file,
            }

        items = ch_data.get("items", [])
        concepts = [it for it in items if it.get("type") == "concept"]
        summaries = [it for it in items if it.get("type") == "summary"]
        ch_title = ch_data.get("chapter_title", fpath.stem)

        chapters_meta.append(
            {
                "id": ch_id,
                "title": ch_title,
                "source_file": fpath.name,
                "file": out_file,
                "page_range": ch_data.get("page_range", ""),
                "concept_count": len(concepts),
                "summary_count": len(summaries),
            }
        )

        for c in concepts:
            c_copy = dict(c)
            c_copy["chapter_id"] = ch_id
            all_concepts.append(c_copy)
            all_nodes.append(
                {
                    "id": c["id"],
                    "chapter_id": ch_id,
                    "chapter_title": ch_title,
                    "title": c.get("title", ""),
                    "page_ref": c.get("page_ref", ""),
                    "intuition": c.get("intuition", ""),
                }
            )

        all_edges.extend(ch_data.get("edges", []))

    # 2. 處理所有考卷檔案
    exams_meta: List[Dict[str, Any]] = []
    for idx, fpath in enumerate(exam_files, start=1):
        ex_id = f"exam{idx:02d}"
        out_file = f"{ex_id}.json"
        out_path = out_dir / out_file
        stat = fpath.stat()
        cache_entry = cache.get(fpath.name)

        if (
            cache_entry
            and cache_entry.get("mtime") == stat.st_mtime
            and cache_entry.get("size") == stat.st_size
            and cache_entry.get("output_file") == out_file
            and out_path.exists()
        ):
            print(f"   ⚡ 快取命中（未變動），跳過：{fpath.name}")
            ex_data = json.loads(out_path.read_text(encoding="utf-8"))
        else:
            raw_text = extract_text_with_pages(fpath)
            if not raw_text.strip():
                print(f"   ⚠️ 考卷內容為空，跳過：{fpath.name}")
                continue
            ex_data = refine_exam(
                client, model_name, subject_name, ex_id, fpath.name, raw_text, all_concepts
            )
            out_path.write_text(
                json.dumps(ex_data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            cache[fpath.name] = {
                "mtime": stat.st_mtime,
                "size": stat.st_size,
                "kind": "exam",
                "output_file": out_file,
            }

        exams_meta.append(
            {
                "id": ex_id,
                "title": ex_data.get("title", fpath.stem),
                "source_file": fpath.name,
                "file": out_file,
                "question_count": len(ex_data.get("questions", [])),
            }
        )

    # 儲存快取清單與科目 meta.json
    cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")

    meta_data = {
        "subject": subject_name,
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "chapters": chapters_meta,
        "exams": exams_meta,
        "graph": {
            "nodes": all_nodes,
            "edges": all_edges,
        },
    }
    (out_dir / "meta.json").write_text(
        json.dumps(meta_data, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(
        f"✅ 完成【{subject_name}】：{len(chapters_meta)} 份講義（{len(all_nodes)} 個知識點）、{len(exams_meta)} 份考卷。"
    )

    return {
        "id": subject_name,
        "name": subject_name,
        "meta_path": f"data/{subject_name}/meta.json",
        "chapter_count": len(chapters_meta),
        "exam_count": len(exams_meta),
        "concept_count": len(all_nodes),
    }


def main() -> None:
    print("🚀 啟動封閉範圍知識圖譜自動化建置腳本...")
    if not RAW_DIR.exists():
        RAW_DIR.mkdir(parents=True, exist_ok=True)
        print(f"📁 已建立 {RAW_DIR}，請放入各科目資料夾與講義/考卷後再執行。")
        return

    subject_dirs = sorted([d for d in RAW_DIR.iterdir() if d.is_dir()], key=lambda p: p.name)
    if not subject_dirs:
        print("ℹ️  raw_materials/ 底下尚無任何科目資料夾。")
        return

    api_key, model_name = load_config()
    client = genai.Client(api_key=api_key)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    catalog_subjects: List[Dict[str, Any]] = []
    for s_dir in subject_dirs:
        summary = process_subject(client, model_name, s_dir)
        if summary:
            catalog_subjects.append(summary)

    catalog = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "subjects": catalog_subjects,
    }
    (DATA_DIR / "catalog.json").write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\n🎉 全部處理完成！總目錄已更新至：{DATA_DIR / 'catalog.json'}")


if __name__ == "__main__":
    main()
