# The AnkiWeb listing ／ AnkiWeb 上架文案

**Live at <https://ankiweb.net/shared/info/1431217778>** — add-on code
`1431217778`. Edit it at
<https://ankiweb.net/shared/upload?id=1431217778>, which loads the current
values into the same form.

**已上架：<https://ankiweb.net/shared/info/1431217778>**，附加元件代碼
`1431217778`。要修改就開
<https://ankiweb.net/shared/upload?id=1431217778>，同一個表單會帶出目前的值。

What to put in the form at <https://ankiweb.net/shared/addons> → **Upload**.
Kept here so an update does not mean rewriting it from memory — nothing on
that page is stored anywhere you can diff.

<https://ankiweb.net/shared/addons> 的 **Upload** 表單要填的東西。放在這裡是
因為那個頁面上的內容沒有任何地方可以 diff，下次更新才不必憑記憶重寫。

Build the file to upload first ／ 先打包要上傳的檔案：

```
python tools/build.py
```

That writes `dist/AnkiPop.ankiaddon`. Its contents sit at the zip root with
no wrapping folder and no `__pycache__`, which is what AnkiWeb requires.

這會產生 `dist/AnkiPop.ankiaddon`。內容在 zip 的根目錄、沒有外層資料夾、
沒有 `__pycache__` —— 這是 AnkiWeb 的硬性規定。

---

## Title ／ 標題

Under 80 characters. ／ 上限 80 字元。

```
AnkiPop - double-click any word to make a Merriam-Webster card (Windows)
```

## Tags ／ 標籤

```
vocabulary english dictionary merriam-webster lookup windows
```

## Support Page ／ 支援頁

```
https://github.com/shhschen/AnkiPop-Addon/issues
```

## Branches ／ 分支

One branch, minimum **23.10**. That is the first release whose standard
builds are Qt6-only, and the window uses Qt6 enum syntax
(`Qt.WindowType.X`), which a Qt5 build rejects. Developed and tested on
**26.9.5** — 23.10 is reasoning, not measurement, so raise it if you would
rather not guess.

一個分支，最低版本 **23.10**。那是標準版開始只有 Qt6 的第一個版本，而視窗用
了 Qt6 的列舉寫法（`Qt.WindowType.X`），Qt5 版會直接錯。實際開發與測試的版本
是 **26.9.5** —— 23.10 是推論不是實測，不想用猜的就往上填。

**The maximum is the trap here.** Adding a branch pre-fills *both* boxes
with `2.1.1`, and those are real values, not placeholder text. Set the
minimum to `23.10`, leave the maximum alone, and the range reads `23.10.0`
to `2.1.1` — backwards. Save then fails with an alert saying `invalid
version range`, which a browser that does not show pop-ups never displays,
so it reads as nothing happening at all.

Clearing the maximum does not work either: the field normalises an empty
value back to `2.1.0`.

**And the month has to be a real month.** Anki versions are `year.month.patch`
— 23.10, 24.06, 26.09. Typing `99.99.99` gets you `26.99.99`, because the
page clamps only the *year* part, and `99` is not a month. The form accepts
it; the server does not, and answers `400` with a body of exactly
`Bad Request` and nothing else. The Anki forums have several threads of
people stuck on that bare 400, including one who reduced their add-on to a
537-byte single file and still could not upload; the resolution in the end
was "it was related to version number".

**`26.12.0` works.** The listing then reads `23.10-26.12+` — the trailing
`+` is AnkiWeb saying the final branch has no upper bound, which confirms a
positive maximum is not a cap.

**最高版本那一格是陷阱。** 按下新增分支之後，**兩格都會預填 `2.1.1`**，而且
那是真的值不是提示文字。把最低改成 `23.10`、最高不動的話，範圍就變成
`23.10.0` 到 `2.1.1` —— 倒過來了。按 Save 會跳出 `invalid version range`，
而不顯示彈出訊息的瀏覽器根本看不到，看起來就像什麼都沒發生。

清空也沒有用：那一格會把空值正規化回 `2.1.0`。要打一個刻意很高的版本 ——
`99.99.99` 會被夾成 **`26.99.99`**，也就是目前 Anki 主版本的上限，那是這個
表單能表達的最大值。真的要擋住新版 Anki 下載，得用說明裡講的 `-` 前綴，所以
不加前綴的最高版本不是硬上限。

---

## Description ／ 說明

Paste everything between the rules. Markdown and basic HTML are supported.
The listing is public and international, so the body is English with a
short Chinese summary at the end.

**No tables.** Headings, bold, links, ordered and unordered lists all
render; a GitHub-style pipe table does not. It comes out as one line of
raw `|` and `---`, because single newlines are folded into spaces the way
plain Markdown does. Use a list.

貼兩條分隔線之間的全部內容。支援 Markdown 和基本 HTML。這個頁面是公開而且
面向國際的，所以主體用英文，結尾附一段中文摘要。

**不支援表格。** 標題、粗體、連結、有序和無序清單都正常，但 GitHub 式的
管線表格不行 —— 會變成一整行原始的 `|` 和 `---`，因為單行換行會照一般
Markdown 的規則被併成空白。改用清單。

**Images do work**, as `![alt](url)`, at their natural size — AnkiWeb
hosts nothing itself, so the file has to live somewhere else. This listing
points at `raw.githubusercontent.com/.../main/docs/lookup.png`: because it
tracks the branch rather than a commit, re-cropping the screenshot and
pushing it updates the page without touching the listing at all.

**圖片可以用**，寫成 `![alt](url)`，照原尺寸顯示 —— AnkiWeb 自己不存檔案，
所以圖得放在別的地方。這個頁面指向 `raw.githubusercontent.com/.../main/
docs/lookup.png`：因為指的是分支不是某個 commit，之後重新裁切截圖推上去，
頁面就跟著更新，不用再改這裡的說明。

---

**Windows only.** The part that catches words uses a Windows mouse hook.
On macOS and Linux the add-on loads and the manual lookup works, but
double-clicking will not do anything.

Double-click a word anywhere on screen — a browser, a PDF, an editor — and
a window appears with what Merriam-Webster says about it. Tick the senses
worth keeping and up to two of M-W's example sentences, press Enter, and it
is a card. A word that is several parts of speech, like *sail*, offers a row
of choices rather than guessing which one you meant.

Several senses become a numbered list on the card; the two sentences sit one
under the other, each with its own play button.

![The AnkiPop lookup window inside Anki: the word toroidal, its one definition ticked, and a scrolling list of example sentences with the first ticked and a note that two sentences is the limit](https://raw.githubusercontent.com/shhschen/AnkiPop-Addon/main/docs/lookup.png)

No AnkiConnect needed: cards are added through Anki's own collection API,
so **Ctrl+Z undoes one** the way it undoes anything else.

### How it catches words, and what that means

Windows has no API for "what is selected right now". So, like every
scan-popup dictionary on Windows, this installs a **low-level mouse hook**,
notices a double-click, synthesises **Ctrl+C** to the focused window, reads
the clipboard, and puts back whatever the clipboard held before.

You should know that before installing it. The hook runs inside Anki's own
process, because Anki ships an embedded interpreter with no `python.exe` to
launch a helper with. The hook callback does nothing but compare two
timestamps and two coordinates; Ctrl+C, the clipboard and the network all
run on other threads, and the collection is only ever touched from Anki's
main thread.

There is a `listen_on_start` setting that stops the hook being armed, but
be clear about what that leaves: the double-click capture *is* the point of
this add-on, and without it you have a manual lookup box. **If a global
mouse hook inside Anki is not something you want, the honest answer is not
to turn it off here but to use the standalone version**, which runs the
same hook from its own process: <https://github.com/shhschen/AnkiPop>

To be exact about that difference, because it is easy to oversell: the hook
is the same code in both, literally the same file. What differs is the
process it runs in, so what differs is the blast radius, not the chance of
a fault. A fault in the standalone tool costs you the tool; the same fault
here takes Anki down with it. Anki survives being killed — SQLite with a
write-ahead log — so the realistic worst case is reopening it rather than a
damaged collection, but it is still your session. Security software also
attributes the behaviour differently: a small script it does not recognise,
against Anki itself. And the standalone is not simply safer, because it
needs AnkiConnect, which leaves an HTTP server listening on localhost that
anything on your machine can drive your collection through.

Two things stop the capture being obnoxious: Windows' clipboard sequence
number says whether Ctrl+C actually produced anything, so double-clicking a
desktop icon or a toolbar button stays silent; and the selection has to
look like a word, so `foo()` in an editor is rejected rather than quietly
trimmed.

### Before it will make a card

1. **A free Merriam-Webster API key.** Register at
   [dictionaryapi.com](https://dictionaryapi.com/register/index) and ask for
   the **Collegiate Dictionary with Audio**, then paste it into Tools ›
   AnkiPop › Settings. Without a key it parses the website instead, which
   Cloudflare stops after a handful of lookups.
2. **A deck and a note type with the right fields.** Tools › AnkiPop ›
   Create the deck and note type makes both, from a copy that ships with
   the add-on. It never touches a note type you already have: one by that
   name is left exactly as it is, and Check setup says whether its fields
   fit.

### Using it

- **Double-click a word, anywhere** — the lookup window appears
- **Ctrl+Shift+P** — pause or resume catching
- **Ctrl+Shift+L** — type a word instead
- **Ctrl+** `+` / `-` / `0` — size the lookup window, 80%–220%

### Source, bugs, licence

Source and issues: **<https://github.com/shhschen/AnkiPop-Addon>**

MIT licensed. Definitions, example sentences and pronunciation audio are
Merriam-Webster's and are fetched when you look a word up; none of it is
bundled. Using the Developer API means agreeing to
[their terms](https://dictionaryapi.com/info/terms-of-service).

### 中文簡介

**只能在 Windows 上用。** 抓字的部分靠 Windows 的滑鼠鉤子，macOS 和 Linux 上
附加元件載入得了、手動查詢也能用，但雙擊不會有反應。

在任何地方雙擊一個字 —— 瀏覽器、PDF、編輯器都行 —— 就會跳出 Merriam-Webster
的解釋。選一個義項，要的話再選一句 M-W 的例句，按 Enter 就成卡。像 *sail*
這種身兼多個詞性的字會列出來讓你選，不會替你猜。

不需要 AnkiConnect：卡片是透過 Anki 自己的 collection API 加的，所以
**Ctrl+Z 可以復原**。

**抓字的原理你該知道**：Windows 沒有「現在選起來的是什麼」這種 API，所以這個
附加元件會裝一個**低階滑鼠鉤子**、發現雙擊、模擬 **Ctrl+C** 送給當前視窗、讀
剪貼簿，然後把剪貼簿還原。鉤子跑在 Anki 自己的行程裡，因為 Anki 內嵌直譯器、
沒有附 `python.exe` 可以拿來啟動輔助行程。設定裡的 `listen_on_start` 可以不
啟用鉤子，但那等於只剩手動查詢 —— **不能接受這個鉤子的話，該用的是
[獨立版](https://github.com/shhschen/AnkiPop)**。

把這個差別講準確：鉤子兩邊是同一份程式碼，差的是跑在哪個行程裡，所以差的是
**出事時波及的範圍**，不是出事的機率。獨立版出事是那支工具掛掉，同樣的錯誤
在這裡會把 Anki 一起帶走（Anki 被強制結束活得下來，最壞是重開，不是資料壞
掉）。而且獨立版也不是單純比較安全 —— 它需要 AnkiConnect，那會在 localhost
留一個 HTTP 伺服器。

要做得出卡片還需要一把免費的
[Merriam-Webster API key](https://dictionaryapi.com/register/index)（選
Collegiate Dictionary with Audio）。牌組和筆記類型用 **工具 › AnkiPop ›
Create the deck and note type** 一鍵建立，用的是附加元件自帶的那一份；已經有
同名筆記類型的話它不會動，Check setup 會告訴你欄位合不合用。

---
