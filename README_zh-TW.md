# 日文 EPUB 小說翻譯工具

這是一個專門用於翻譯日文 EPUB 小說的 Claude 技能，能夠在保留所有格式、結構和樣式的情況下，將日文小說翻譯成目標語言（預設為繁體中文）。

## 功能特點

- **完整保留格式**：保留原書的排版、樣式、CSS 和圖片
- **批次翻譯**：使用高效的批次處理方式，大幅減少翻譯時間
- **術語一致性**：透過詞彙表功能確保角色名、地名等翻譯一致
- **進度追蹤**：支援中斷後繼續翻譯
- **多卷處理**：適用於系列小說的翻譯，保持跨卷一致性

## 快速開始

### 1. 安裝相依套件

```bash
pip install beautifulsoup4 lxml
```

### 2. 驗證安裝

```bash
python -c "import bs4; import lxml; print('相依套件安裝成功')"
```

### 3. 基本使用流程

```bash
# 分析 EPUB 結構
python .claude/skills/epub-translator/scripts/epub_extractor.py --analyze "書籍路徑.epub"

# 解壓縮 EPUB
python .claude/skills/epub-translator/scripts/epub_extractor.py "書籍路徑.epub" --output-dir ./epub_work

# 提取詞彙表
python .claude/skills/epub-translator/scripts/glossary_extractor.py ./epub_work --output glossary.json

# 批次翻譯（詳見下方）
# ...

# 組裝最終 EPUB
python .claude/skills/epub-translator/scripts/epub_assembler.py ./epub_work --output "翻譯完成.epub"
```

## 完整翻譯工作流程

### 階段 1：設定與分析

1. **分析 EPUB 結構**
   ```bash
   python .claude/skills/epub-translator/scripts/epub_extractor.py --analyze "書籍.epub"
   ```
   這會顯示：檔案數量、文字總量、章節結構、元資料等資訊

2. **解壓縮 EPUB 到工作目錄**
   ```bash
   python .claude/skills/epub-translator/scripts/epub_extractor.py "書籍.epub" --output-dir ./epub_work
   ```
   這會建立：
   - `./epub_work/` - EPUB 解壓縮內容
   - `./epub_work/manifest.json` - 翻譯進度追蹤檔

### 階段 2：詞彙表建立（重要！）

3. **提取詞彙表候選詞**（角色名、地名、術語）
   ```bash
   python .claude/skills/epub-translator/scripts/glossary_extractor.py ./epub_work --output glossary.json
   ```

4. **審閱並填寫詞彙表翻譯**
   - 開啟 `glossary.json`
   - 由 Claude 翻譯角色名、地名和關鍵術語
   - 這能確保整本書的翻譯一致性
   - 儲存完成的詞彙表

### 階段 3：批次翻譯

**針對每個 XHTML 檔案，使用以下其中一種翻譯模式：**

#### 模式 A：小檔案（<50 段落）- 行內模式（最快）

```bash
# 輸出清理後的 HTML（移除注音）
python .claude/skills/epub-translator/scripts/batch_translator.py inline \
  "./epub_work/OEBPS/chapter.xhtml" -o chapter_clean.html

# Claude 讀取 HTML，直接翻譯所有文字
# 然後使用 Write 工具直接儲存翻譯後的 HTML
```

#### 模式 B：中型檔案（50-100 段落）- 標準批次模式

```bash
# 1. 提取所有段落（含詞彙表）
python .claude/skills/epub-translator/scripts/batch_translator.py extract \
  "./epub_work/OEBPS/chapter1.xhtml" \
  -g glossary.json \
  -o ch1_batch.json

# 2. Claude 翻譯 JSON 中的所有段落（修改 'tr' 欄位）

# 3. 一次套用所有翻譯
python .claude/skills/epub-translator/scripts/batch_translator.py apply \
  "./epub_work/OEBPS/chapter1.xhtml" \
  -t ch1_translated.json
```

#### 模式 C：大型檔案（>100 段落）- 分塊批次模式

```bash
# 1. 建立分塊模板（每塊 50 段落）
python .claude/skills/epub-translator/scripts/batch_translator.py template \
  "./epub_work/OEBPS/large_chapter.xhtml" \
  --chunk-size 50 \
  -g glossary.json \
  -o chapter_template.json

# 2. 翻譯每個分塊，然後合併
python .claude/skills/epub-translator/scripts/batch_translator.py merge \
  chapter_template.json chunk1.json chunk2.json \
  -o all_translations.json

# 3. 套用合併後的翻譯
python .claude/skills/epub-translator/scripts/batch_translator.py apply \
  "./epub_work/OEBPS/large_chapter.xhtml" \
  -t all_translations.json
```

### 階段 4：元資料與組裝

5. **更新元資料**
   - 編輯 OPF 檔案，將 `<dc:language>` 改為目標語言
   - 可選：翻譯 `<dc:title>` 和其他元資料

6. **組裝最終 EPUB**
   ```bash
   python .claude/skills/epub-translator/scripts/epub_assembler.py ./epub_work --output "翻譯完成.epub"
   ```

7. **驗證**（建議執行）
   ```bash
   python .claude/skills/epub-translator/scripts/epub_assembler.py ./epub_work --validate-only
   ```

## 為什麼批次翻譯更快？

傳統的逐段翻譯方式每個檔案需要數百次的編輯工具呼叫，非常緩慢。批次方式：
1. 一次將所有文字提取到 JSON
2. Claude 一次翻譯所有段落
3. 一次寫回整個檔案

這將每個檔案的工具呼叫從約 500 次減少到約 3 次。

## 上下文管理

批次翻譯工作流程會自動處理上下文：

1. **詞彙表整合**：透過詞彙表檔案確保角色名、地名和術語的一致性
2. **分塊上下文**：使用大檔案分塊模板時，每個分塊的最後 3 段會作為下一個分塊的上下文
3. **手動上下文**：對於跨章節的敘事連續性，可以在檔案之間的筆記中追蹤重要的情節點或角色發展

## 系列小說翻譯

翻譯系列小說時，透過以下方式保持跨卷一致性：

1. **保留詞彙表**：完成第一卷後，儲存包含所有角色名、地名和術語的完整詞彙表
2. **使用第一卷詞彙表開始第二卷**：對第二卷使用相同的詞彙表檔案以保持命名一致性
3. **新增新條目**：當後續卷中出現新角色或術語時，將其新增到現有詞彙表
4. **故事筆記**：在卷與卷之間保留重要情節點的筆記，以保持敘事連續性

## 設定選項

### 預設設定
- **目標語言**：繁體中文（`zh-Hant`）
- **注音處理**：完全移除，只保留基本文字
- **敬語處理**：保留羅馬拼音形式（例如：-san、-kun）

### 自訂選項
使用者可以指定不同的偏好：
- 目標語言（例如：`en` 英文、`zh-Hans` 簡體中文）
- 注音處理（移除、保留或轉換為括號形式）
- 敬語處理（保留、翻譯或移除）

## 進度追蹤

`manifest.json` 檔案會追蹤翻譯進度：

```json
{
  "source_epub": "書籍.epub",
  "target_language": "zh-Hant",
  "files": {
    "OEBPS/chapter1.xhtml": {
      "status": "completed",
      "segments": 150,
      "translated": 150
    },
    "OEBPS/chapter2.xhtml": {
      "status": "pending",
      "segments": 200,
      "translated": 0
    }
  }
}
```

這允許在中斷後繼續翻譯。

## 腳本說明

- **epub_extractor.py** - 分析和解壓縮 EPUB 檔案
- **glossary_extractor.py** - 提取詞彙表候選詞以確保翻譯一致性
- **batch_translator.py** - 處理批次翻譯（extract、apply、template、merge、inline 模式）
  - 內建文字正規化功能，自動處理 CJK 字元變體（如繁簡體差異）
  - 支援模糊比對作為備援機制，確保翻譯能正確套用
- **epub_assembler.py** - 組裝最終的 EPUB 檔案

## 常見問題

### 缺少相依套件
```bash
pip install beautifulsoup4 lxml
```

### 無效的 EPUB
確保來源檔案是有效的 EPUB（具有特定結構的 ZIP 檔案）

### 編碼問題
腳本處理 UTF-8；如果需要其他編碼，請回報

### 大型檔案
對於段落很多的檔案，使用 `batch_translator.py template` 建立分塊翻譯

### CJK 字元變體
翻譯過程中可能出現字元變體問題（例如 `辭`/`辞`、`說`/`説`），這會導致翻譯無法正確比對原文。`batch_translator.py` 已內建正規化功能自動處理這些情況：
- Unicode NFKC 正規化
- 常見 CJK 繁簡體字元對應
- 模糊簽名比對作為備援機制

如果仍有段落未被翻譯，可檢查 apply 指令的輸出訊息，確認是否有比對失敗的情況。

### 驗證錯誤
如果組裝失敗驗證：
1. 檢查工作目錄中是否存在所有必需的檔案
2. 確保 OPF 檔案具有有效的 XML 語法
3. 驗證 mimetype 檔案是否正確包含 "application/epub+zip"

## 參考文件

- **EPUB_FORMAT.md** - EPUB 3.0 結構和格式參考
- **TRANSLATION_GUIDE.md** - 日文特定的翻譯指南
- **SKILL.md** - 完整的英文技能文件

## 授權

此技能是 Claude Code 專案的一部分，用於展示 Claude 的程式碼協作能力。
