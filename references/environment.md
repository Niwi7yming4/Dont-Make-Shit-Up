# 環境與字體
Requested、Declared、Available、Rendered 是四個不同概念。
DOCX 設定 Times New Roman 或標楷體（DFKai-SB）不代表 Linux 已安裝或渲染器真的使用。
1. 用 fc-list 查實際字體；fc-match 查匹配結果，注意它會回傳替代字體。可執行 python3 scripts/font_probe.py "Times New Roman" "DFKai-SB"。
2. 缺少時尋找合法可用來源，確認授權與環境允許安裝；不能取得就保留 DOCX 指定設定，清楚說明預覽替代與分頁風險。PDF 若必須使用指定字體，缺失時標為未符合。
3. 渲染後用 scripts/gate.py 的 pdf_font 檢查（見 gate.md）：它用 pdftohtml 讀每段文字實際使用的字體，再用 pdffonts 查是否嵌入。單看 pdffonts 不夠，它列出的是 PDF 宣告的字體資源，不代表有文字使用。fontconfig 結果也不是渲染證據。
例：DOCX 已設定標楷體，但 Linux 缺少該字體，預覽採替代字體，Windows 分頁可能不同。
同理：本機成功不代表正式部署成功；套件宣告不代表已安裝；檔案存在不代表內容完整。定位真正執行環境，修復依賴或說明限制。
