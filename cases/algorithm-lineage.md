# 同分與生成鏈：簡易算法例證
輸入 [1,2,3]，A 排列 [1,2,3]，B 排列 [3,2,1]，兩者 sum=6。若輸出為 graph=A、layout=B，單一指令複製兩檔仍可能通過 same_run，但不證明 layout 由 graph 生成。
對這個簡化算法，指定 layout=reverse(graph)，保存 graph 的 SHA-256 與 layout 的 parent digest，並重新計算 reverse(graph) 比較實際 layout。父雜湊只證明聲明的引用，重算才檢查指定轉換。若真實演算法無法重現，保留 UNKNOWN 或重做完整流程，不把本例當成 Spiral 實作。
執行 `python3 scripts/example_lineage.py` 可重現同分但混合生成鏈失敗的例子。
