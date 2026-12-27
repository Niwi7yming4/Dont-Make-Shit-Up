# Changelog
## 2.1.0 — 2026-12-23
- 新增 scripts/doc_pages.py：實際排版後回報頁數、每頁印出的號碼、文字所在頁、過期的目錄頁碼。
- 新增 scripts/text_count.py、scripts/docx_leftovers.py，共用 scripts/doc_lib.py。
- gate.py 新增 page_count 檢查；LibreOffice 估計的頁數一律為 unknown。
- Windows 上的 Word 排版路徑尚未實測。

## 2.0.1
- 按需 MCP 同步、補齊原子關係反例、補充 same_run 因果限制及簡易算法例證。

## 2.0.0 — 2026-12-22
- 新增 scripts/gate.py：lock、run、check，實測字體、原始檔、同次運算、檔案範圍、JSON 內部範圍。
- 新增 scripts/check_kernel.py：kernel 的答案全部重新計算；取代把資料寫死的 test_relations.py。
- 修正 models.json：false AND null 為 not_satisfied。向量值改用 true/false/null。
- 反例統一為 bindings、premise、conclusion，並有 schema；LF-032 的特徵寫明為 [長度, 總和]。
- 恢復流程只留 transitions.json，交付前必經 check。
- 移除沒有程式使用的 judgment、presentation、representation、semantic-delta JSON；內容由 references/ 承擔。
- 更正：pdffonts 只列出宣告的字體資源，不能單獨當渲染證據。
- 修正 LF-025、028、031、032、033 的指向。
- 新增 Claude Code Stop hook 與 CI 範本。尚無模型效果評估。

## 1.2.0 — 2026-12-22
Atomic non-entailment relations, concrete counterexamples, semantic delta, three-valued logic and recovery transitions. Optional executable examples; no claim of model improvement. Consolidation release.

## 1.1.0 — 2026-12-22
Domain-independent JSON models, explicit feature vectors, result-first learning, judgment/relevance, encoding and integrity SOP, local encoding probe, LF-019–033. No model-effectiveness claim.

## 1.0.0 — 2026-12-22
初版：核心 SOP、邏輯抽象、來源辨識、環境字體、任務範圍、案例索引、GitHub MCP 唯讀更新流程與字體探測腳本。尚無跨模型效果評估。
