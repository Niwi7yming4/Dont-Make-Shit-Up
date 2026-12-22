# Don't Make Shit Up — 不要瞎掰好嗎

孔雀不是羽毛，分數不是解，設定字體不代表真的使用了該字體。

A lightweight agent skill for correcting semantic drift, logical mistakes, source confusion and silent substitutions.

起因是一次演算法作業：遺失原始運算證據後，AI 用重跑結果補齊文件，其他 AI 認同答案，助教卻指出來源關係錯誤。這個案例依使用者敘述整理，不公開私人作業。

## 使用
將本 repository 放入支援 Agent Skills 的客戶端技能目錄，資料夾命名為 `dont-make-shit-up`，或直接要求代理閱讀 [SKILL.md](SKILL.md)。依 [ROADMAP.md](ROADMAP.md) 按需讀取。GitHub MCP 已連接時可依 [更新 SOP](mcp/github-sync.md) 取得新案例；不需要常駐服務。

這不是形式化證明器，也不保證模型不犯錯。目的是少做不合理的決定，不是多寫驗證報告。

找不到就找，找不回來就重做，換了東西就說換了東西。

## v1.1
Optional domain-independent JSON models, explicit feature vectors, result-first learning, evidence-based judgment, and local encoding recognition. See [kernel](kernel/README.md) and [representation SOP](references/representation.md). These are reasoning aids, not neural weights or a modeling workflow.

## v1.2
[Atomic kernel](kernel/atomic/README.md): minimal counterexamples and typed relations. Optional, domain-independent, no additional reporting requirement. `f(a)=f(b)` does not entail `a=b`.
