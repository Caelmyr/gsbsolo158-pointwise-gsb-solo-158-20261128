# GSB-158-19 低速齿轮教具装相试车 · 结论

## 1. 原齿存单（三只完整实轮，缺拍轮未用）
| 轮 | 齿数 | 起零 | 刻带 |
|----|------|------|------|
| A | 12 | 0 齿起，每响进一齿 | original-a.png |
| B | 16（偶数，两口相差半圈 8 齿） | b0 起，两边每响回退一齿 | original-b.png |
| C | 10 | c0 起，每响进一齿 | original-c.png |

第 t 响啮合口原齿号（都按本轮齿数绕回）：
- A(t) = (a0 + t) mod 12，a0 固定 0
- B左(t) = (b0 − t) mod 16
- B右(t) = (b0 + 8 − t) mod 16
- C(t) = (c0 + t) mod 10

## 2. 工卡
- 本趟限位：最多走到第 11 响（共 12 响 t=0..11）
- 起齿允许范围：B左 b0 ∈ [6,10]，C c0 ∈ [0,6]
- 补齿（两侧补齿不得在任一响对上）：
  - 左口 A{0,4,8} ／ B左{5,9,12}
  - 右口 B右{1,5,9} ／ C{3,6,7}
- 希望看到的原对齿：
  - 左口 **A4 对 B左6**
  - 右口 **B右14 对 C6**

## 3. 25 个装相枚举结果（solver.json）
- 安全可走完 13 个；撞补不安全 22 个中含唯一“兼得”装相。
- 安全装相分类：只保左 3 个、只保右 3 个、两对都不见 7 个；**安全兼得 0 个**。
- 唯一能同时看到两对的装相是 (b0=10, c0=2)，但它在第 1 响右口 B右1 对 C3 补齿相撞，**不能采用**。

## 4. 采用的实装相（已 Save finding：gear-assembly-plan，已 Verify）
- 起齿 **a0=0，b0=10，c0=0**
- 限位 11 响；全程 12 响逐响核对，两口均无补齿相撞。
- 左口目标对 **A4–B左6 在第 4 响兑现**；右口目标对本装相不可见。
- 即：两对无法兼得，本次**保左对齿**。

### 改采另一种保法
- 保右对齿：改用 **b0=6，c0=6**（安全），右口 **B右14–C6 在第 0 响**即对上，左对齿不可见。
- 想两对都看到只有 (10,2)，但补齿相撞，必须先处理补齿才能再谈。

## 5. 返件印条的独立返照（只认实印，反推装相，不看预计响次）
| 返件 | 实印反推 | 结论 |
|------|----------|------|
| step0/1/2 | (0,10,0)，安全，左对第4响可兑现 | Verify finding 签收 |
| step3 | B左刻带缺扫，留待补；其余反推一致、安全 | note 待补 |
| bad-step4 | 反推为兼得装相 (10,2)，第1响补齿相撞 | 退件 retake |
| conflict-step4 | B左右实印不满足半圈（差 8 齿），实印对不上 | 退件 retake |
| fixed-step4（返工后） | (0,10,0)，安全且第4响兑现左对 A4–B6 | Verify finding 签收 |

- 每条刻带实测至多一枚红印；缺扫格无探测器支持、无印，留待补，不破坏“一只 B、同一次装相”的一致性。
- 同批常规返件跨条反推装相全部为 (0,10,0) 同一装相，cross-strip consistent = true。
- 全部 31 个标准 finding 经 operations.reproduce 复现，零偏差；原单 3 个 ledger 与装相 finding 均已 Verify。

## 6. 复现命令
```
python3 -I task/scripts/solve.py            # 工卡枚举
python3 -I task/scripts/build_frames.py     # 生成原单/返件光栅
python3 -I task/scripts/pipeline_store.py   # 入库并 Save finding
python3 -I task/scripts/review_witness.py   # 独立返照并 Verify/retake/note
```
数据存储：task/gp_store（GearProof WorkspaceStore，sqlite + 内容寻址 blob）。
