# 交付關卡
合約 `dmsu.json` 放在專案根目錄，路徑都相對於它。範本見 templates/dmsu.json。條件由需求決定；證據欄位（如 rendered、passed）會被拒絕。

| check | 實測內容 | 欄位 |
|---|---|---|
| pdf_font | PDF 每段文字實際使用的字體，以及是否嵌入 | file、text: [{script, fonts}] |
| page_count | PDF 實際頁數；DOCX 只有用 Word 排版才算實測，否則為 unknown | file、min 或 max |
| source_intact | 原始檔自 lock 後是否不變 | file、sha256（選填） |
| same_run | 所有成果是否出自同一次成功運算，且輸入未變 | inputs、outputs |
| file_scope | 資料夾內的改動是否都在允許範圍 | root、allowed、ignore（選填） |
| json_scope | 單一 JSON（含 .bbmodel）內的改動是否都在允許範圍 | file、allowed |

- script：cjk、latin、any。fonts 是 PDF 內的字體名稱，不分大小寫，可用 `*`。標楷體通常可寫 `DFKai*`，Times New Roman 可寫 `TimesNewRoman*`；以報告列出的實際名稱為準。
- allowed 的 `*` 也會跨過 `/`。
- json_scope 用路徑表示位置，例如 `/elements/<uuid>/to/0`。清單項目有唯一 uuid 或 id 時以它定位；增刪或重排項目另需允許 `/elements/#order`。

## 結果
exit 0 pass、1 fail、3 unknown、2 用法或合約錯誤。任一 fail 即 fail；沒有 fail 但有 unknown 即 unknown。unknown 不是通過。
exit 0 只代表合約列出的條件成立，不代表成果整體正確。

## 限制
- 合約漏寫的條件不會被檢查。
- source_intact 證明位元組未變，不證明內容為真。
- same_run 只證明同一受記錄指令寫出符合雜湊的成果，不證明演算法因果鏈。若指令複製舊檔也可能通過；需要因果證據時，另檢查演算法本身的中間狀態與依賴。見 cases/algorithm-lineage.md。
- 字體名稱來自 PDF；圖片中的文字讀不到。
- 有寫入權限的代理仍可能重寫 `.dmsu/`。要防這點，lock 後由使用者或 CI 保存輸出的 lock_sha256，檢查時加 `--expect-lock`。

## 強制執行
代理不執行腳本，關卡就不存在。Claude Code 可把 templates/claude-settings.json 併入 `.claude/settings.json`，並改成實際路徑：未通過時會退回一次；仍未通過就放行並通知使用者，避免無限迴圈。CI 可用 templates/ci.yml，需提交 `.dmsu/`。安裝 hook 或 CI 前先取得使用者同意。
