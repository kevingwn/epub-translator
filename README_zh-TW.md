# 日文 EPUB 小說翻譯工具

把日文 EPUB 小說翻譯成繁體中文，完整保留原書的排版、樣式、圖片與閱讀順序。

## 設計概念：一個 context 譯完整本書

**兩階段：`jp-zhtw-study`（Opus 5）通讀整本書並寫出風格卡、詞彙表、設定集；`jp-zhtw`（Sonnet 5）再依那些文件逐章翻譯。不切塊、不平行、不合併。**

一冊輕小說約 12 萬日文字：

| | |
|---|---|
| 全書原文 | ≈ 123K tokens |
| 全書譯文 | ≈ 85K tokens |
| 原文＋譯文＋指令 | ≈ 213K = **1M 上下文窗口的 21%** |

整本書連同它自己的譯文只佔窗口五分之一。既然裝得下，就沒有理由切開 ——
人名、語氣、伏筆、跑梗的一致性直接來自「模型真的讀過整本書」，而不是靠詞彙表去近似。

> 早期版本把檔案切成 100 段一塊、開多個 agent 平行翻譯再合併。那是 200K 窗口時代的
> 產物。現在切塊買不到任何東西，只會讓接縫處的一致性變差。

## 安裝

```bash
pip install beautifulsoup4 lxml
```

## 使用流程

```bash
# 1. 解壓。產生 work/source（永不修改）、work/build、各章原文、ruby 讀音索引
python scripts/run.py extract "書籍.epub"

# 2a. 通讀。啟動 jp-zhtw-study 子 agent（Opus 5）
# 2b. 翻譯。啟動 jp-zhtw 子 agent（Sonnet 5）

# 3. 驗證
python scripts/run.py qa

# 4. 修正不合格的段落，然後重跑 qa
python scripts/run.py fix -c ch05

# 5. 寫回 work/build
python scripts/run.py apply

# 6. 翻譯書名／作者／語言（譯名由 agent 通讀時決定，記在 glossary.json）
python scripts/run.py metadata --title "..." --creator "..." --lang zh-TW

# 7. 打包
python scripts/run.py assemble -o "翻譯完成.epub"

# 隨時查看進度
python scripts/run.py status
```

### 啟動翻譯 agent

`extract` 之後，用 Agent 工具啟動 `jp-zhtw`：

```
翻譯 work/ 裡的書。依照你的 agent 指示：先讀完所有 work/chapters/*.src.tsv
與 work/ruby_index.json，寫出 work/style.md、work/glossary.json、work/bible.md，
然後逐章翻譯，每譯完一章立刻寫入 work/chapters/chNN.tsv。
```

Agent 定義在 `.claude/agents/jp-zhtw-study.md` 與 `.claude/agents/jp-zhtw.md`。
**不要指定模型** —— 層級是實測後刻意寫死的，見下。

### 模型層級：實測結果

用真實的書、250 段切片、兩邊給**完全相同**的風格卡與設定集：

| | Opus 5 | Sonnet 5 |
|---|---|---|
| 機械錯誤 | 0 | 1（漏掉一個人名） |
| 對話盲測（20 題） | 6 | 11，3 平 |
| 相對額度 | 2.3× | 1× |

盲測 17 題非平手的 11–6，雙尾 p = 0.33 —— 正確讀法是**語域品質分不出高下**，不是
Sonnet 較好。既然譯文品質相當而額度便宜 2.3 倍，翻譯就交給 Sonnet。

Sonnet 殘留的兩個問題都是**跨全書**的性質：把人名換成代名詞、把鎖死的母題詞用在
兩處普通句子上（後者驗證器完全看不到）。通讀階段正是產生那些約束的地方，一本書
只跑一次，而下游每個段落都繼承它 —— 所以那一階保留強模型。

它在範例書上的發現沒有一項能從單一章節推得：**全書只有一個視點人物**，儘管三個
章節標題各是別人的名字；沒讀到最後的譯者很可能在中途切換敘事聲音。

模型改版後要重測，就重複同樣設計：同一切片、同一組參考文件、`run.py qa` 數機械錯誤、
盲測表看語域。**不要憑印象改層級。**

## 翻譯 agent 做什麼

**階段 A：通讀全書**（在翻譯任何一行之前）

讀完所有章節原文與 ruby 索引，產出三份檔案：

- `work/style.md` —— 風格卡。各敘事者的語域（僕／俺／私 到中文都是「我」，
  差異只能靠遣詞承載）、敬稱對照表、標點規範、擬聲詞策略、ruby 策略、
  允許與禁用的語氣詞與詞彙，外加 8 段親譯範例
- `work/glossary.json` —— 已填好譯名的專有名詞表
- `work/bible.md` —— 跑梗、伏筆回收、角色口癖，以及任何「前面的譯法取決於後面的資訊」的項目

`bible.md` 是這個設計的核心價值：**只有讀完整本書才寫得出來。**

**階段 B：逐章翻譯**

依 spine 順序，每譯完一章立刻寫入磁碟。那就是檢查點，也是中斷後能續跑的原因。

## 工作目錄

```
work/
  source/     原封不動的解壓結果 —— 永不作為寫入目標
  build/      由 source 播種；唯一的寫入目標
  chapters/   chNN.src.tsv（原文）、chNN.tsv（譯文）
              chNN.qa.json（報告）、chNN.fix.md（修訂請求）
  state/      progress.json
  style.md  bible.md  glossary.json  ruby_index.json
```

`apply` 永遠從 `source/` 讀、寫到 `build/`，而且**拒絕覆蓋自己的輸入**。
所以每個步驟都可以重跑，中斷的流程從 `status` 接著跑。

## QA 驗證器檢查什麼

| 代碼 | 檢查 |
|---|---|
| `E_MISSING` / `E_EXTRA` / `E_DUP` | id 集合與原文不符、空譯文 |
| `E_KANA` | 假名殘留 |
| `E_SIMPLIFIED` | 簡體字外洩 |
| `E_JPKANJI` | 日文新字體外洩（説／楽／図／気／闘） |
| `E_LEN_RATIO` | 長度比異常（疑似漏譯或暴走） |
| `E_MARKUP` | 標籤、code fence、JSON 殘渣、前言 |
| `E_GLOSSARY` | 人名／地名被漏掉 |
| `E_ECHO` | 譯文與原文完全相同 |
| `E_REPEAT` | 退化重複迴圈 |
| `W_PUNCT` | 半形標點、`...`、引號不配對 —— **可自動修** |

所有閾值都以 2683 段真實譯文校準過，不是猜的。在那份語料上整個驗證器只回報
**2 個發現，兩個都是真缺陷**（`交遊廣闘` 應為 `闊`、一處人名「優子」被漏譯）。

退出碼：`0` 乾淨、`1` 僅警告、`2` 有錯誤、`3` 結構性失敗。

標點問題不需要花模型 token：`python scripts/qa_check.py <stem> --fix-punct`。

> **報告乾淨不等於翻得好。** 機器檢查看不出僕與俺是否還像兩個人、笑點有沒有活下來、
> 語域有沒有塌掉。那正是 agent 定義裡模型層級寫在那個位置的原因。

### 簡繁判定為什麼要用生成的字表

`data/*.txt` 由 `scripts/tools/gen_charsets.py` 從 OpenCC 資料生成，**絕不手工維護**。

開發過程中曾用手打的簡體字清單掃描，回報 96 段簡體外洩 —— **全部是誤判**。
原因是把「处理」打進 `set()`，拆成單字後 `处`（簡體）和 `理`（標準正體字）都進了清單。

判定規則：
- **簡體** —— `s2tw(字) != 字`，且該字沒有多個正體來源（排除 干／台／后／里／面 這類兩邊皆合法的字）
- **新字體** —— OpenCC `JPVariants` 的值，且**無法用 Big5 編碼**。Big5 就是繁中字集的
  定義，能直接回答 OpenCC 字典答不出來的問題：`予/群/連/緒` 編得進去，`楽/図/気/闘/説` 編不進去

## 系列作品

把上一冊完成的 `glossary.json`、`style.md`、`bible.md` 複製到下一冊的 `work/` 再啟動 agent。
它會延伸既有內容，而不是替已經定案的人名重新發明譯法。

## 腳本

| 腳本 | 用途 |
|---|---|
| `run.py` | 流程主控：`extract`／`status`／`qa`／`fix`／`apply`／`metadata`／`assemble` |
| `epub_text.py` | 抽取與套用共用的**單一**走訪邏輯 |
| `batch_translator.py` | 單一 XHTML 檔的 `extract`／`apply` |
| `qa_check.py` | 單章驗證 |
| `ruby_index.py` | 索引振假名讀音，否則譯者根本看不到 |
| `metadata_translator.py` | OPF 書名／作者／語言 |
| `epub_assembler.py` | 獨立的 EPUB 驗證 |
| `epub_extractor.py` | 開工前先看一本書的規模與結構 |
| `tools/gen_charsets.py` | 從 OpenCC 重新生成 `data/*.txt`（僅開發期） |

## 測試

```bash
python tests/test_roundtrip.py    # 段落落位、TSV 編解碼、冪等性
python tests/test_qa_check.py     # 每項檢查，以及對良品保持靜默
```

兩者在 `../epub-translator_backup/` 存在時會使用該範例書，不存在則跳過相關案例。

## 疑難排解

- **`refusing to overwrite the source file`** —— `apply` 永遠不寫進 `source/`。
  請指定 `build/` 底下的路徑。這是防止流程摧毀自己輸入的護欄。
- **`N paragraph(s) had no translation`** —— `.tsv` 缺少某些 id。查 `run.py status`，重譯該章。
- **`translation id(s) not present in the source`** —— `.tsv` 含有該章沒有的 id，通常是跨章合併出錯。
- **QA 到處回報簡體字** —— `data/simp_only.txt` 遺失或過期，用 `tools/gen_charsets.py` 重新生成。

## 參考文件

- `EPUB_FORMAT.md` —— EPUB 3.0 結構

**沒有靜態的翻譯指引文件。** 一本書的翻譯規範由通讀階段逐書產出到 `work/style.md`，
並且帶著那本書自己的例句 —— 通用對照表說不出「這一位」敘事者該是什麼聲音。
每次都值得檢查的日文讀解陷阱寫在 `.claude/agents/jp-zhtw-study.md` 裡。
