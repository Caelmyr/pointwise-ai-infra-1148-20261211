# ProofPress 展签压纹工作台

```sh
PYTHONPATH=src python3 -m unittest
PYTHONPATH=src python3 -m proofpress demo
PYTHONPATH=src python3 -m proofpress bench --runs 4
PYTHONPATH=src python3 -m proofpress fuzz --seed 303 --cases 24
```

使用 Python 3.11 标准库。`demo` 在独立临时库完整运行送样、审核、装头、冲孔、验片和交接。`bench` 报告满宽试验的出货数与用时，`fuzz` 检查采集重排和物理字往返。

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
