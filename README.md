# 藻签 · 海藻标本压片复核谱

鹭汀海岸档案馆四位馆藏员为早年已制作并稳定封装的干标本双份档提供光学质量检查和馆际交换凭证。馆员从既有 TIFF 扫描与捐赠账册读取数据，把馆内留样和拟交换副本配成一组。对方馆据已签署的凭证核对来源与交接去向。

人工台账曾把正反颠倒的扫描当成同一套合格记录，曾在仅一片有人工复核时开出交换凭证，也曾遗漏捐赠者对馆际交换的限制。藻签分别保留两片带标签的扫描，用历史光学记录筛查，并在签发时再次核对双片签认及捐赠限制。

## 一次档案交接

1. 09:05，馆藏员从 `LEDGER-41` 登记可交换的 `ALGA-1129`，对应 3 号柜 `CABS-3`。
2. 馆藏员登记留存片 `alga-1129-r.tif` 的 450 dpi 扫描，标签朝上，纸边空余 13.5 mm，折痕面积 2.4%。
3. 副本 `alga-1129-e.tif` 上传的标签方向相反。系统拒绝队列请求，馆藏员纠正方向后重送。
4. 评分进程使用五个历史档案册的 80 个光学质量记录计算两片的各自质量概率。
5. 复核员查看留存片、交换片的标签和纸边，按片写入两份独立光学记录。扫描登记人提交同一片的签认会被拒绝。
6. 馆长核对两份放行签认、评分和捐赠许可，为「盐埠海岸馆」签馆际交换凭证。限制交换的 `ALGA-KEEP` 继续留馆。

## 启动与使用

```bash
cp .env.example .env
docker compose up --build --wait
docker compose exec -T backend python -m scripts.seed_demo
curl http://localhost:18426/health
docker compose down
```

网关为 `http://localhost:18426`，直连 API 为 `http://localhost:19426`，接口规范为 `/openapi.json`。本机 PostgreSQL 映射端口是 `17926`。五个服务分别是 HTTP 网关、API、计算进程、PostgreSQL 和 Redis。

| 账号 | 演示密码 | 权限 |
|---|---|---|
| `admin` | `admin-wangxu-demo` | 建参考光学卡，进行与登记人分离的复核，签证 |
| `operator` | `operator-wangxu-demo` | 接档、登记或纠正扫描、送审，独立复核其他人登记的片 |
| `viewer` | `viewer-wangxu-demo` | 查看档案卡、模型输出、人工复核和凭证 |

`POST /auth/login` 的 JSON 入参为 `username`、`password`，后续使用 `Authorization: Bearer <access_token>`。

| HTTP 请求 | 馆藏动作 |
|---|---|
| `GET/POST /accessions`、`GET /accessions/{accession}` | 查入藏、登记柜位和交换权限 |
| `GET /accessions/{accession}/sheets`、`PUT /accessions/{accession}/sheets/{side}` | 分别登记馆内留存和交换副本，纠正副本方向 |
| `GET /optical-benchmarks/portfolios`、`POST /optical-benchmarks` | 核实标定覆盖和登记历史参考 |
| `POST /optical-benchmarks/errata`、`GET /optical-benchmarks/versions[/active\|/{version_no}]` | 报参考卡勘误、查候选版与生效版 |
| `POST /optical-benchmarks/versions`、`…/{version_no}/submit`、`…/release`、`…/rebase` | 起稿候选、送审、发布、把落选候选合入新生效版 |
| `GET/POST /accessions/{accession}/inspection`、`GET /jobs/{id}` | 发起光学检查、查等待状态和完成证据 |
| `GET /accessions/{accession}/attestations`、`POST /accessions/{accession}/attestations/{side}` | 逐份完成独立签认 |
| `POST /accessions/{accession}/exchange`、`GET /exchange/certificates` | 签发并查阅馆际凭证 |

## 光学检查口径

将分辨率、边缘余量、折痕比例、反光比例、标签可读性和背景类型的一次独热编码输入模型。互信息按固定种子 27 选前四项，使用高斯朴素贝叶斯分类历史可交换性。每折只用训练档案册选择特征，再按档案册分组留出三折评估。至少三个既有通过又有拒绝样本的档案册方可拟合。三折中任一份平衡准确率低于 0.75 即不得发布；两片质量概率任一低于 0.72 时，现场签发条件不满足。任务证据包含两片概率、留出档案册、选中特征和历史记录 SHA-256。演示数据是合成扫描记录。

## 参考卡订正版本

参考卡偶有通过/拒绝记反。`POST /optical-benchmarks/errata` 把勘误记入候选版：未指定 `version_no` 时进当前接稿的草稿版，候选送审后再报的勘误自动开下一版，不改动送审中的快照。`POST /optical-benchmarks/versions` 可从生效版另起并行候选，供同版起稿的两份候选先后提交。`submit` 冻结卡面并算出验证证据；`release` 只在三折全部达 0.75 且该候选仍起稿于现行生效版时生效，先发布者生效。同版另一份候选此时发布会被拒，须用 `rebase` 合入新的生效版再送审。发布把原生效版标为被取代，全程只保留一个生效版。

光学检查在送审时把当时的生效版号写入任务，评分与恢复后的重跑都按该版冻结快照计算，因此换版或中断恢复都不会改用新模型；检查记录与模型证据都带 `calibration_version`，可直接查到实算版本。

## 本地开发和目录

Python 3.11 与 FastAPI 提供接口，scikit-learn 提供估计，PostgreSQL 保存档案和任务，Redis 提供运行心跳，Nginx 转发请求。`backend/domain` 管理业务模块和种子，`backend/migrations` 中分别定义入档、质量卡、复核凭证与订正版本，`backend/core` 管理认证、报错、队列和审计。

`retained`、`exchange` 表示留存与拟交换两侧，`label_up`、`label_down` 表示归档标签方向。枚举在 `domain/contracts.py`、`migrations/010_accession.sql` 及配对检查中使用。环境变量见 `.env.example`。本地可启动 PostgreSQL 和 Redis 后，在 `backend` 安装 `requirements.txt`，设置 `DATABASE_URL`、`REDIS_URL`、`JWT_SECRET`、`PROJECT_ID` 后分别运行 `uvicorn main:app` 和 `python -m core.queue_worker`。种子命令按自然键重复执行。

MIT 许可，详见 `LICENSE`。
