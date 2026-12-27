# 文件實測工具
## 頁碼有三種，不要混用
| 名稱 | 意思 | 欄位 |
|---|---|---|
| 檔案記錄 | 上次存檔留下的快取，可能過期或從未計算 | saved_in_file.pages |
| 實體頁 | 排版後的第幾張 | physical_page、page_count |
| 印出的號碼 | 頁首或頁尾實際顯示的，如 i、ii、1；封面可能沒有 | printed_number |

DOCX 不儲存頁碼，換一套排版程式或字體，分頁就可能改變。

## doc_pages.py
- `.docx`：Windows 有安裝 Word 時用 Word 排版，否則用 LibreOffice。需要 poppler 或 pypdf 讀取結果。
- certainty 為 measured：Word 排版或直接讀 PDF。estimate：LibreOffice 排版，與 Word 可能不同；回答時要說是估計。
- 要確定 Word 中的頁碼：從 Word 匯出 PDF，再對 PDF 執行。PDF 的 page_count 精確；印出的號碼是從首行或末行判讀，欄位名為 printed_numbers_guess。
- page_references 比對目錄與交互參照：matches 為 false 代表檔內的號碼與這次排版不符。certainty 為 measured 時才可斷定目錄過期；estimate 時請使用者在 Word 更新目錄後確認。
- `--find` 會列出所有出現的頁面，包括目錄頁。圖片中的文字找不到。
- 讀取印出的號碼時會在暫存副本加入極小的標記再排版一次，並確認內容沒有移位；移位就不回報號碼。原檔不會被修改。

## text_count.py
total 接近 Word 的字數，但不保證完全相同。有正式字數限制時，先確認是否計入參考文獻、圖表與註腳。

## docx_leftovers.py
exit 0 沒有發現、1 有發現、3 無法測量。placeholders 用關鍵字尋找，可能誤報（例如刻意匿名的 ○○）。只回報，不自動刪除；是否接受修訂由使用者決定。
