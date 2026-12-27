# Don't Make Shit Up — 不要瞎掰好嗎

孔雀不是羽毛，分數不是解，設定字體不代表真的使用了該字體。

A lightweight agent skill for correcting semantic drift, logical mistakes, source confusion and silent substitutions.

起因是一次演算法作業：遺失原始運算證據後，AI 用重跑結果補齊文件，其他 AI 認同答案，助教卻指出來源關係錯誤。這個案例依使用者敘述整理，不公開私人作業。

## 使用
將本 repository 放入支援 Agent Skills 的客戶端技能目錄，資料夾命名為 `dont-make-shit-up`，或直接要求代理閱讀 [SKILL.md](SKILL.md)。依 [ROADMAP.md](ROADMAP.md) 按需讀取。GitHub MCP 已連接時可依 [更新 SOP](mcp/github-sync.md) 取得新案例；不需要常駐服務。

這不是形式化證明器，也不保證模型不犯錯。目的是少做不合理的決定，不是多寫驗證報告。

找不到就找，找不回來就重做，換了東西就說換了東西。

## v2.0：從提醒變成關卡
| 內容 | 形式 |
|---|---|
| 目的、判斷、取捨 | 自然語言（SKILL.md、references/） |
| 狀態、必要條件、依賴 | JSON 加 schema（kernel/） |
| 字體、雜湊、來源、修改範圍 | 腳本實測（scripts/gate.py） |
| 能否交付 | 腳本回傳 pass、fail 或 unknown |

```
python3 scripts/gate.py lock     # 動工前
python3 scripts/gate.py check    # 交付前
```
合約只寫條件，沒有欄位可以自填「已通過」。用法與限制見 [gate](references/gate.md)。

需要 Python 3.9 以上；字體檢查另需 poppler（pdftohtml、pdffonts），缺少時回傳 unknown。

## v2.1：文件實測
DOCX 屬性寫的頁數，不是真的頁數。
```
python3 scripts/doc_pages.py report.docx --find "第三章"
python3 scripts/text_count.py report.docx
python3 scripts/docx_leftovers.py report.docx
```
見 [doc-tools](references/doc-tools.md)。

修改 kernel 或腳本後執行：
```
python3 scripts/check_kernel.py
python3 -m unittest discover -s tests
```
測試證明關卡會擋下列出的錯誤，不證明模型因此少犯錯；後者仍需對照測試。
