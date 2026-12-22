# 邏輯導正
以下是提示用抽象，不是可編譯的 Rust 或形式證明。
```rust
struct Solution { input: Input, seed: Seed, state: State, layout: Layout, score: Score }
// a.score == b.score does not imply a == b
struct Peacock { body: Body, head: Head, wings: Wings, legs: Legs, feathers: Feathers }
// let p: Peacock = feathers; // type mismatch
```
必要條件 P→Q 不代表 Q→P。孔雀有羽毛，羽毛不是孔雀。相同分數不代表相同解。
最佳化：先滿足 x∈FeasibleSet，再改善 Quality(x)。硬條件不是可用排版、數量或速度補償的權重。
相關不等於因果；可能不等於必然；未找到不等於不存在；多個來源若轉述同一資料，不是獨立證據。
反例法：想一個錯誤成果也能通過現有檢查的情況，然後直接處理區別兩者的關鍵。無須寫長篇報告。
