# ProofPress 展签压纹工作台

```sh
PYTHONPATH=src python3 -m unittest
PYTHONPATH=src python3 -m proofpress demo
PYTHONPATH=src python3 -m proofpress bench --runs 4
PYTHONPATH=src python3 -m proofpress fuzz --seed 303 --cases 24
```

使用 Python 3.11 标准库。`demo` 在独立临时库完整运行送样、审核、装头、冲孔、验片和交接。`bench` 报告满宽试验的出货数与用时，`fuzz` 检查采集重排和物理字往返。

## 验收步骤

```sh
export PYTHONPATH=src
python3 -m unittest                       # 80 个可复跑测试
rm -f /tmp/showpress.sqlite3
python3 -m proofpress --db /tmp/showpress.sqlite3 request intake examples/paired-clear.json
python3 -m proofpress --db /tmp/showpress.sqlite3 request intake examples/paired-control.json
# 清洁批：每头 4 比 0，精确尾部 1/16，两只头合格；对照批：5 比 1，尾部 7/64，全部留置
python3 -m proofpress --db /tmp/showpress.sqlite3 request review examples/review-clear.json
# 对照批不能自动装头，status=held，手动 /mount 检修通道仍可用
python3 -m proofpress --db /tmp/showpress.sqlite3 request approve - <<'EOF'
{"run":"blocked","trial":"control"}
EOF
# 清洁批按 smallest-exact-tail-then-left 固定左头，margin-right 进入 deferred_layouts
python3 -m proofpress --db /tmp/showpress.sqlite3 request approve examples/approve-show.json
python3 -m proofpress --db /tmp/showpress.sqlite3 request prepare examples/order-left.json
python3 -m proofpress --db /tmp/showpress.sqlite3 request prepare examples/order-right.json
# 左版式订单冲出 50535431070a 并交接；右版式在同一左头上判 layout-mismatch，保持 pending
# 孔数对、位置错的 50535431070c 同样判 layout-mismatch；新尝试号送正确字后交出原字
# 翻面（turn revision=0）后在另一个进程重开同一库，背面字 505354310728 真实交接，正面旧收据保留
```

单侧精确试验只在失谐对上用二项式系数计数（`review/gate.py` 的 `exact_tail`），满宽 64 对也不枚举 `2^64` 种抽签。固定头策略让需要另一只头的展签（本例为 `margin-right`）留待后续合格班次或检修手动装头。

## 车间终端

```sh
export PYTHONPATH=src
python3 -m proofpress --db /tmp/showpress.sqlite3 request intake examples/paired-clear.json
python3 -m proofpress --db /tmp/showpress.sqlite3 request review examples/review-clear.json
python3 -m proofpress --db /tmp/showpress.sqlite3 serve --port 23371
curl -fsS http://127.0.0.1:23371/healthz
curl -fsS http://127.0.0.1:23371/routes
curl -fsS -H 'Content-Type: application/json' --data @examples/review-clear.json http://127.0.0.1:23371/review
```

两种入口共用一份 SQLite 文件。`request` 的最后一个参数填 `-` 时从标准输入读 JSON。`strike`、`receipt`、`dispatch` 等返回物理字的操作，CLI 可追加 `--out label.pst` 保存二进制。`scan order attempt label.pst` 直接验本地二进制。`verify-file order attempt label.pst` 按原验片回执复查交件。HTTP 返回物理字的十六进制表示。

请求字段、压纹格式和试验规程见 [规范](docs/SPEC.md)，存储生命周期和模块入口见 [设计](docs/DESIGN.md)。

## 可选容器部署

```sh
docker compose up --build app
```
