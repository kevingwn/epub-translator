# Japanese Translation Guidelines

This guide provides instructions for translating Japanese novels while preserving meaning, style, and cultural context.

## Ruby/Furigana Handling

Ruby annotations (振り仮名/ふりがな) provide readings for kanji. There are several handling strategies:

### Option 1: Remove Entirely (Default)

Keep only the base text, discard the reading. Best for translations where pronunciation isn't needed.

**Before:**
```xml
<ruby>漢字<rt>かんじ</rt></ruby>を読む
```

**After:**
```
漢字を読む → [translated text]
```

### Option 2: Convert to Parenthetical

Useful when the reading provides additional meaning or is a deliberate stylistic choice.

**Before:**
```xml
<ruby>運命<rt>さだめ</rt></ruby>
```

**After:**
```
運命(さだめ) → destiny (sadame)
```

### Option 3: Preserve for Semantic Ruby

When ruby conveys meaning different from the base text (ateji), preserve both:

```xml
<ruby>本気<rt>マジ</rt></ruby>  <!-- "honki" with reading "maji" -->
```

This is a stylistic choice where the author wants both meanings. Consider:
- Translating the base meaning with the reading in parentheses
- Using a footnote or translator's note

## Honorifics

Japanese uses suffixes to indicate social relationships. The default approach:

### Preserve Common Honorifics

Keep these in romanized form:
- **-san** (さん): General polite suffix
- **-kun** (くん): Familiar, often for males or juniors
- **-chan** (ちゃん): Affectionate, cute
- **-sama** (さま): Very respectful
- **-senpai** (先輩): Senior/upperclassman
- **-sensei** (先生): Teacher/doctor/master

**Example:**
```
田中さん → Tanaka-san
佐藤先生 → Satō-sensei
```

### Handle Titles Appropriately

Some titles are better translated:
- 社長 (shachō) → President/CEO
- 部長 (buchō) → Department Manager
- 先生 (sensei) when used as "Doctor" → Dr.

## Onomatopoeia

Japanese uses extensive onomatopoeia (擬音語/擬態語). Approaches vary by type:

### Sound Effects (擬音語 - Giongo)

Represent actual sounds. Translate to equivalent or descriptive text:

| Japanese | Meaning | Translation Approach |
|----------|---------|---------------------|
| ドキドキ (dokidoki) | Heartbeat | *thump thump* or "heart pounding" |
| ザーザー (zāzā) | Heavy rain | *whoosh* or "rain pouring" |
| ガタガタ (gatagata) | Rattling | *rattle rattle* or "rattling" |

### Mimetic Words (擬態語 - Gitaigo)

Describe states or manners (no English equivalent). Translate descriptively:

| Japanese | Meaning | Translation |
|----------|---------|-------------|
| キラキラ (kirakira) | Sparkling/glittering | "sparkling" or "glittering" |
| フワフワ (fuwafuwa) | Fluffy/soft | "fluffy" or "softly" |
| ニコニコ (nikoniko) | Smiling | "with a smile" or "beaming" |

### Emotional/Psychological (擬情語 - Gijōgo)

Express feelings. Translate to emotional descriptions:

| Japanese | Meaning | Translation |
|----------|---------|-------------|
| ワクワク (wakuwaku) | Excitement | "excitedly" or "with anticipation" |
| イライラ (iraira) | Irritation | "irritated" or "frustrated" |
| ドキッ (doki') | Startled heartbeat | "heart skipped a beat" |

## Cultural References

### Food and Cuisine

Decide whether to:
1. Keep Japanese term with brief explanation: "onigiri (rice ball)"
2. Translate directly: "rice ball"
3. Transliterate only: "onigiri"

Common terms to consider:
- 弁当 (bentō) → bento / lunch box
- 味噌汁 (misoshiru) → miso soup
- おにぎり (onigiri) → rice ball / onigiri

### Seasonal References

Japanese literature often references seasons through:
- **季語 (kigo)**: Seasonal words
- **花見 (hanami)**: Cherry blossom viewing
- **紅葉 (momiji/kōyō)**: Autumn leaves

Preserve the cultural significance while making it accessible.

### Traditional Elements

- **畳 (tatami)**: Keep as "tatami" (well-known)
- **浴衣 (yukata)**: "yukata" or "light summer kimono"
- **下駄 (geta)**: "geta" or "wooden sandals"

## Sentence Structure

### Topic-Comment Structure

Japanese often omits subjects when contextually clear. When translating:
1. Identify the implicit subject from context
2. Add appropriate pronouns in the target language

**Japanese:**
```
昨日、映画を見た。面白かった。
(Yesterday, watched movie. Was interesting.)
```

**Translation:**
```
Yesterday, I watched a movie. It was interesting.
```

### Passive Voice

Japanese passive can express suffering/inconvenience (迷惑の受身). Adjust accordingly:

**Japanese:**
```
雨に降られた (Was rained on - implies inconvenience)
```

**Translation:**
```
"I got caught in the rain" (not just "It rained")
```

### Quotation Styles

Japanese uses 「」for quotes. Convert to target language conventions:
- English: "quotation marks"
- Traditional Chinese: 「」 or 『』 (can keep same)

## Politeness Levels

Japanese has multiple politeness levels. Convey the tone appropriately:

### Casual (タメ口)
```
行く？ → Going? / You coming?
```

### Polite (です/ます)
```
行きますか？ → Are you going? / Will you be going?
```

### Formal/Humble (謙譲語/尊敬語)
```
いらっしゃいますか？ → Would you be present? / Will you be attending?
```

## Numbers and Counting

### Counter Words

Japanese uses counters for different objects. Translate naturally:
- 三冊の本 (san-satsu no hon) → "three books" (not "three volumes of book")
- 二匹の猫 (ni-hiki no neko) → "two cats"

### Japanese Numerals

Consider whether to preserve:
- 一、二、三 vs 1, 2, 3
- In literary text, spelled-out numbers often read better

## Dialogue Tags

Japanese often uses specific verbs for speech. Match the tone:

| Japanese | Literal | Natural Translation |
|----------|---------|---------------------|
| 言った | said | said |
| 叫んだ | shouted | shouted |
| つぶやいた | muttered | muttered |
| 囁いた | whispered | whispered |

## Ellipses and Pauses

Japanese uses different conventions:
- **…** (three dots): Standard ellipsis
- **……** (six dots): Extended pause
- **——** (em dash): Interruption

Adapt to target language conventions while preserving the pacing and rhythm.

## Names

### Name Order

Japanese uses family name first:
- 田中太郎 = Tanaka Tarō (Family Given)

Decide whether to:
1. Keep Japanese order: Tanaka Tarō
2. Westernize: Tarō Tanaka

### Romanization

Use consistent romanization (Hepburn is standard):
- し → shi (not si)
- ち → chi (not ti)
- つ → tsu (not tu)
- Long vowels: ō, ū (or ou, uu)

## Translator's Notes

For cultural concepts that need explanation, consider:
1. **In-text clarification**: Brief parenthetical
2. **Footnotes**: For longer explanations
3. **Glossary**: End-of-book reference

Use sparingly to maintain reading flow.
