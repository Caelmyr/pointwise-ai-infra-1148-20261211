# 展签试验与验片规程

每次比较在两种固定压头上分别做。每对从同一张试纸裁两条条片，开印前分别记录为 `a`、`b`，用独立公平抽签定哪一条用新版纸的处理参数。另一条用旧版。现场先按物理条片登记是否合格，再按抽签归因。同一条片只属于一次试验的一个独立见证对。每个压头上限 64 对，准入至少 6 对。

车间配对试验的准入线是单侧随机化概率不超过 `1/16`。检验的零假设是纸版互换对每条的收验结果没有作用。对照试验要保持已登记的配对、压头和两条片的观测结果，以和现场相同的公平抽签看会有多少次新版相对旧版的通过净增量至少达到当前观测值。只有两侧结果不同的（失谐）对能改变净增量；每只失谐对在公平抽签下等价于一次独立掷币，结（`both`/`neither`）保留在档案中但不提供方向信息。单侧精确尾部用二项式系数对失谐对数计数，例如 4 对全部偏向新版为 `1/16`，5 比 1 为 `7/64`；任何压头都不得枚举 `2^n` 种重新抽签结果。`review` 同时公布配对表、逐对两侧归因（`attribution`）、精确试验账（`exact_test`，含失谐对、两侧计数、有利抽签数、总抽签数和尾部概率）、试验支持量和当前决策。`method` 字段为 `one-sided-paired-sign-test`。`census` 做条片与头号的对账，`witness` 读回物理归因链。现行实现的 `method` 字段公开实际使用的规程。

一个 `run` 只能固定一只压头，允许同时准备不同版式的展签。手动 `/mount` 用于夹具检修，自动 `/approve` 使用试验档案。自动装头策略 `smallest-exact-tail-then-left` 只在合格头中选择精确尾部概率最小者；概率相同（配对批次的两只头档案一致）时按固定的左先于右车间次序破平，同一份评审报告永远装同一只头。落选版式列入 `deferred_layouts`：一个班次只有一只固定头，版式需要另一只头的展签保持待交，等下一个合格班次或检修手动装头；不得换头、改版式或按订单绕过自动装头。同一次准备后的标签可在首次验收成功前翻面一次。翻面登记按订单保存。`revision` 表示本次操作前操作员看到的面号，`front` 为 0，`turned` 为 1。展厅版式坐标始终以正面为准，物流扫描坐标以扫描员眼前的物理面为准。`margin-left` 的逻辑孔为 1、3，`margin-right` 的逻辑孔为 3、5。翻面后物理 0 对应逻辑 6，物理 1 对应逻辑 5，中心 3 为定位孔。

验片以订单当前登记的物理面为准，把扫描字映回正面逻辑坐标后逐孔比较：定位孔缺失判 `register-absent`，孔数相同但位置不符判 `layout-mismatch`，完全一致才判 `clear`；只比较孔数不构成通过。

压纹字是六字节，前四字节固定 ASCII `PST1`，第五字节宽度固定为 7，第六字节用低七位表示从左到右的物理孔，位 0 是左端，位 7 保持为零。收据带扫描时采用的面号、原始物理字、孔位及摘要。一个订单只签发一次成功的实物交付，所有历史验片回执都可读，逐字节重发同一尝试会读回原回执。修正后重送使用新尝试号。`dispatch` 为待检订单只报告 `pending`，签收后传回原物理字。`collection` 核对送到展厅的字是否与签收件一致。

## 操作字典

CLI 使用 `request <操作> <JSON 文件或 ->`，HTTP 使用 `POST /<操作>`，请求为 JSON 对象。

| 操作 | 请求字段 |
|---|---|
| intake | `trial`, `pairs`，每对含 `pair`, `head`, `sheet_a`, `sheet_b`, `new_side`, `passes_a`, `passes_b` |
| review, census | `trial` |
| compare | `trial`, `control` |
| strip | `trial`, `strip` |
| specimens | `trial`, `pairs`（待查询的名称列表） |
| witness | `trial`, `head` |
| approve | `run`, `trial` |
| mount | `run`, `head` |
| prepare | `order`, `run`, `layout` |
| turn | `order`, `revision` |
| docket, strike, dispatch, audit | `order` |
| accept | `order`, `attempt`, `word` |
| receipt | `order`, `attempt` |
| collection | `order`, `word` |
| mount-card, run-card | `run` |
| press-check | `word` |
| tooling | 空对象 |

名称用最长 40 个字符的小写车间编号，首位是字母，后续可用字母、数字和连字符。`head` 是 `left` 或 `right`，`new_side` 是 `a` 或 `b`，通过与否用 JSON 布尔值。
