# AnkiPop for Anki

> Double-click any word on screen, read what Merriam-Webster says, press
> Enter to file it in Anki — without leaving Anki, and without AnkiConnect.
>
> 看到不認識的字，雙擊它，看完 Merriam-Webster 怎麼說，按 Enter 就進 Anki ——
> 不必離開 Anki，也不必裝 AnkiConnect。

An Anki add-on. Windows only, for the part that catches words; everything
else works anywhere.

Anki 的附加元件。抓字那部分只能在 Windows 上跑，其餘功能不限平台。

This is the add-on form of [AnkiPop](https://github.com/shhschen/AnkiPop),
which is a standalone program that drives Anki through AnkiConnect. Same
lookups, same cards — see [Which one should I use?](#which-one--該用哪一個)

這是 [AnkiPop](https://github.com/shhschen/AnkiPop) 的附加元件版本；那一個是
獨立程式，透過 AnkiConnect 操作 Anki。查詢和卡片完全一樣 ——
見[該用哪一個](#which-one--該用哪一個)。

<p align="center">
  <img src="docs/lookup.png" alt="The lookup window inside Anki: the word 'toroidal', its one definition ticked, and a scrolling list of example sentences with the first ticked and a note that two sentences is the limit" width="440">
</p>

---

## Install ／ 安裝

Not on AnkiWeb yet. Build the package and drag it onto Anki:

還沒上 AnkiWeb。自己打包，然後把檔案拖進 Anki：

```
python tools/build.py
```

That writes `dist/AnkiPop.ankiaddon`. Or, while working on it, skip the zip
entirely:

這會產生 `dist/AnkiPop.ankiaddon`。開發時可以跳過打包直接裝：

```
python tools/build.py --install
```

which copies the add-on into Anki's add-ons folder — restart Anki to pick it
up. It keeps your `meta.json`, so your settings survive a reinstall.

這會把附加元件複製進 Anki 的附加元件資料夾，重開 Anki 就生效。它會保留
`meta.json`，所以重裝不會清掉你的設定。

Then **Tools › AnkiPop › Settings** and paste a free
[Merriam-Webster API key](https://dictionaryapi.com/register/index)
(ask for the **Collegiate Dictionary with Audio**). Without one the add-on
parses the website, which works until Cloudflare starts refusing — a handful
of lookups.

然後開 **工具 › AnkiPop › Settings**，貼上免費的
[Merriam-Webster API key](https://dictionaryapi.com/register/index)（要
**Collegiate Dictionary with Audio**）。沒有的話會改去解析網頁，查幾個字之後
就會被 Cloudflare 擋下來。

You also need a deck and a note type with the right fields. **Tools ›
AnkiPop › Create the deck and note type** makes both, from the copy in
[`src/ankipop_addon/notetype/`](src/ankipop_addon/notetype) that ships with
the add-on. It never touches a note type you already have — if one by that
name exists it is left exactly as it is, and **Check setup** will tell you
whether its fields fit.

你還需要一個牌組和一個欄位對得上的筆記類型。**工具 › AnkiPop › Create the
deck and note type** 會用附加元件自帶的那一份
（[`src/ankipop_addon/notetype/`](src/ankipop_addon/notetype)）建好兩個。
它不會動你已經有的筆記類型 —— 同名的話原封不動，**Check setup** 會告訴你
它的欄位合不合用。

---

## Use ／ 用法

| | |
| --- | --- |
| Double-click a word, anywhere ／ 在任何地方雙擊一個字 | the lookup window appears ／ 跳出查詢視窗 |
| **Ctrl+Shift+P** | pause or resume catching ／ 暫停或恢復抓字 |
| **Ctrl+Shift+L** | type a word instead ／ 改用打字查 |

In the lookup window: tick the senses you want — several is fine, they
become a numbered list on the card — and up to two example sentences, or
type your own. Enter to add, Esc to close. Adding goes through Anki's own
undo, so Ctrl+Z works.

查詢視窗裡：釋義可以複選（會變成卡片上的編號清單），例句最多勾兩句，也可以
自己打一句。Enter 加入，Esc 關閉。加入走的是 Anki 自己的復原機制，
所以 Ctrl+Z 有效。

---

## The mouse hook ／ 關於滑鼠鉤子

Windows has no API for "what is selected right now", and nothing like X11's
PRIMARY selection. So, like every scan-popup dictionary on Windows: a
low-level mouse hook (`WH_MOUSE_LL`) notices the double-click, Ctrl+C is
synthesised to the focused window, the clipboard is read, and whatever it
held before is put back.

Windows 沒有「現在選起來的是什麼」這種 API，也沒有 X11 那種 PRIMARY selection。
所以和 Windows 上每一個劃詞取詞字典一樣：用低階滑鼠鉤子（`WH_MOUSE_LL`）發現
雙擊，模擬 Ctrl+C 送給當前視窗，讀剪貼簿，然後把剪貼簿還原。

**In this version that hook lives inside Anki's own process**, which is worth
knowing. The standalone tool is a separate program, so a fault in its hook
can only take down the tool; here there is no such separation. Anki ships an
embedded interpreter and no `python.exe`, so there is nothing to launch a
helper process with.

**這一版的鉤子是跑在 Anki 自己的行程裡的**，這點你該知道。獨立版是另一支程式，
鉤子出事頂多那支程式掛掉；這裡沒有這層隔離。Anki 內嵌直譯器，沒有附
`python.exe`，所以沒有東西可以拿來啟動輔助行程。

What that thread is allowed to do is kept small on purpose. The hook
callback compares two timestamps and two coordinates and puts a tuple on a
queue — no I/O, no Qt, no allocation to speak of. Windows silently removes a
low-level hook whose callback overruns `LowLevelHooksTimeout`, so a slow
callback would not crash anything, it would quietly stop working; the
callback is short so that does not happen. Ctrl+C, the clipboard and the
network all run on other threads. The collection is only ever touched from
Anki's main thread.

那個執行緒被允許做的事刻意壓到最小。鉤子回呼只比較兩個時間戳和兩組座標，然後把
一個 tuple 丟進佇列 —— 不做 I/O、不碰 Qt、幾乎不配置記憶體。回呼超過
`LowLevelHooksTimeout` 的話 Windows 會默默移除那個鉤子，也就是說慢的回呼不會讓
任何東西崩潰，只會悄悄失效；回呼寫得短就是為了不走到那一步。Ctrl+C、剪貼簿和
網路全都在別的執行緒。collection 只會從 Anki 的主執行緒碰。

There is a `listen_on_start` setting that stops the hook being armed, but be
clear about what it leaves: catching double-clicks *is* the point of this
add-on, and without it you have a manual lookup box. **If a global mouse
hook inside Anki is not something you want, the honest answer is not to
switch it off here but to use the
[standalone version](https://github.com/shhschen/AnkiPop)**, which does the
same job from its own process.

設定裡的 `listen_on_start` 可以不啟用鉤子，但要講清楚那剩下什麼：**抓雙擊
就是這個附加元件存在的理由**，關掉之後只剩一個手動查詢框。**不能接受 Anki
裡面有全域滑鼠鉤子的話，誠實的答案不是把它關掉，而是改用
[獨立版](https://github.com/shhschen/AnkiPop)** —— 它在自己的行程裡做同樣的事。

### Same hook, different blast radius ／ 同一個鉤子，不同的波及範圍

The hook is the same code in both: literally the same file. What differs
is the process it runs in, so what differs is the blast radius, not the
chance of a fault. A fault in the standalone tool costs you the tool; the
same fault here takes Anki down with it. Anki survives being killed --
SQLite with a write-ahead log -- so the realistic worst case is reopening
it rather than a damaged collection, but it is still your session. Security
software also attributes the behaviour differently: a small script it does
not recognise, against Anki itself. And the standalone is not simply safer:
it needs AnkiConnect, which leaves an HTTP server listening on localhost
that anything on your machine can drive your collection through.

鉤子本身兩邊是同一份程式碼 —— 字面上同一個檔案。差的是它跑在哪個行程裡，
所以差的是**出事時波及的範圍**，不是出事的機率。獨立版出事就是那支工具掛掉；
同樣的錯誤在這裡會把 Anki 一起帶走。Anki 被強制結束是活得下來的（SQLite 加
預寫日誌），實際最壞的情況是重開，不是 collection 壞掉 —— 但那仍然是你的
Anki。防毒軟體歸咎的對象也不一樣：一支它不認識的小腳本，和 Anki 本身。而且
獨立版不是單純比較安全：它需要 AnkiConnect，那會在 localhost 留一個 HTTP
伺服器，機器上任何東西都能透過它操作你的 collection。

Two things keep the capture from being obnoxious: Windows' clipboard
**sequence number** says whether Ctrl+C actually produced anything, so
double-clicking a desktop icon or a toolbar button stays silent; and the
selection has to look like a word — letters, up to three of them, no
newlines, no brackets or slashes, so `foo()` in an editor is rejected rather
than quietly trimmed to `foo`.

有兩個設計讓抓字不會煩人：剪貼簿的**序號**會說明 Ctrl+C 到底有沒有抓到東西，
所以雙擊桌面圖示或工具列按鈕不會有反應；而且選到的東西要像一個字才查 ——
只能是字母、最多三個詞、不能有換行括號斜線，所以編輯器裡的 `foo()` 會被整個
退掉，而不是默默修成 `foo`。

---

## Which one? ／ 該用哪一個

| | [AnkiPop](https://github.com/shhschen/AnkiPop) | this add-on ／ 這個附加元件 |
| --- | --- | --- |
| Install ／ 安裝 | Python, clone, AnkiConnect, edit a config file | one add-on ／ 一個附加元件 |
| Needs AnkiConnect ／ 需要 AnkiConnect | yes ／ 要 | no ／ 不用 |
| The hook runs ／ 鉤子跑在 | in its own process ／ 自己的行程 | in Anki's ／ Anki 的行程 |
| Interface ／ 介面 | tkinter, with its own zoom ／ 自帶縮放 | Qt, follows Anki's scaling ／ 跟著 Anki 縮放 |
| Undo ／ 復原 | no ／ 沒有 | Anki's own ／ Anki 自己的 |
| Anki must be open ／ Anki 要開著 | yes, for AnkiConnect ／ 要，AnkiConnect 需要 | yes, obviously ／ 當然要 |

The add-on is the better experience; the standalone keeps the hook away from
your collection. Neither does anything the other cannot.

附加元件體驗比較好；獨立版的好處是鉤子離你的學習資料遠一點。兩邊功能一樣。

---

## Development ／ 開發

```
python -m unittest discover -s tests
```

Those cover the parts that touch neither Anki nor the network: selection
filtering, Merriam-Webster's curly markup, the audio URL rule, the
sense-sequence walk and the card fields. They load the add-on's modules
without running its `__init__.py`, which imports `aqt` and therefore only
works inside Anki.

測的是既不碰 Anki 也不碰網路的部分：選取過濾、Merriam-Webster 的大括號標記、
音檔網址規則、義項樹走訪，還有卡片欄位。測試會繞過 `__init__.py` 直接載入模組
—— 那個檔案會 import `aqt`，只有在 Anki 裡才跑得動。

Three modules are copied from the standalone tool rather than imported,
because an add-on has to ship as one folder. [SYNC.md](SYNC.md) says which,
and what to do when one of them changes.

有三個模組是從獨立版複製進來而不是 import 的，因為附加元件必須是一個自足的
資料夾。[SYNC.md](SYNC.md) 寫了是哪幾個、以及其中一個改了要怎麼同步。

---

## Licence ／ 授權

MIT — see [LICENSE](LICENSE).

MIT —— 見 [LICENSE](LICENSE)。

Definitions, example sentences and pronunciation audio are Merriam-Webster's
and are fetched at lookup time; none of it is redistributed here. Using the
Developer API means agreeing to
[their terms](https://dictionaryapi.com/info/terms-of-service).

釋義、例句和發音音檔都是 Merriam-Webster 的，查的時候才去抓，這個專案裡沒有
重新散布任何一份。用 Developer API 就等於同意
[他們的條款](https://dictionaryapi.com/info/terms-of-service)。
