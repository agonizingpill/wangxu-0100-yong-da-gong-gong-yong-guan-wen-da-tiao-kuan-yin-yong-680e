# 泳答 · 公共泳馆问答与条款引用

栖原运动服务中心的 8 位接线和前台同事共用两家公共泳馆的通知。他们原先在共享盘里按场馆查营业或票务，得同时注意口头别名撞名、通知版本和学生/会员等适用对象。泳答从场馆台账、公示文件和条款版本读资料，把服务台多轮追问连成会话，再按适用条件生成带条款引用的答案。会话留给交接同事核对。

| 角色 | 演示账号 / 密码 | 权限 |
|---|---|---|
| viewer | viewer / `viewer-wangxu-demo` | 浏览场馆档案、形成的对话和引用 |
| operator | operator / `operator-wangxu-demo` | 发起会话、录入问答和条款草案 |
| admin | admin / `admin-wangxu-demo` | 同时可发布草案并检查有效日期冲突 |

## 服务台一天

1. 08:45，接线员确认《河西夏季服务公告-2026.07.pdf》自 7 月 1 日生效，学生票条号 T2。
2. 09:00，来电只问票价。会话先追问场馆；回复“滨水馆”时提供两个场馆全称用于确认。
3. 09:01，来电确认“河西馆”，再补充“学生”，Worker 找到有效学生票条款并引用 18 元说明。
4. 09:15，另一份《河西服务窗口公示条-2026.07B.pdf》送达，A3 写的是 22 元。草案保存在编辑台，当前检索仍按已发布条款。
5. 09:35，管理员发布窗口公示条。同级来源发生冲突，下次来电追问只收到核实提示和两段引用。
6. 10:00，接线员查榆台馆七月营业，只有六月试运行资料，答复给出缺少有效依据而不报时刻。
7. 10:10，交班同事能复核冲突前后的对话、条号和原文，确认当时引用的来源。

以上文件、场馆、价格和材料均是合成数据。演示数据创建两家场馆、三个来源和五条已发布的条款，不包含会话及新增草案。

## 检索口径

- 用词典的加权命中分识别开放时段、票价与购票、入场凭证；场馆用最长覆盖的别名，支持“滨水馆”匹配到两馆并继续澄清。会话继承省略的场馆、主题和对象，开放时段未指明对象时按普通访客。日期固定在会话创建时。
- 用半开日期区间 `[生效日, 失效日)` 找到该日的已发布条款。检索先选对象精确匹配，再以普通条款兜底，同范围按来源权级比较。同一文档的主题与适用对象在发版时拒绝重叠。不同来源签发的同权级条文可并存，措辞（Unicode 兼容字符和空白规范化后）不一致便展示冲突来源。
- 文本用已匹配条款原文、条号和会话条件生成。采用小词典和抽取式模板，复杂比较、任意文件问答及近义改写对齐未纳入。引用保存到独立的条款版本外键，后续发版时不会重写旧会话。新请求针对指定业务日期使用当前档案版本，允许补录过去生效的通知。
- 找不到有效条文或同级冲突时保留明确状态。词表、已发版本和会话序列相同，候选与答案可重现。

## 场馆更正与重答

接线员记错来电人说的场馆时，可对已答复的问句发起更正（澄清问句没有场馆，不能更正）：

- `POST /sessions/{id}/venue-corrections` 提交 `target_turn_id` 与 `correct_venue_code`。更正受理时记录会话快照，重答目标句以及后续沿用错馆的答复；后续问句一旦自己明说了场馆，重答链在该句之前停止，明说场馆的问答原样保留。同一会话同时只允许一条进行中的更正；同内容重复提交直接返回原记录，不重复登记。
- 每句重答都按该句**收问时已经发布**、且在会话查询日有效的条款生成（`published_at` 不晚于原问句 `created_at`），原答和原引用不删改，可通过 `GET /sessions/{id}/original` 或 `GET /sessions/{id}?include_original=true` 随时查回。
- 更正与追问可同时提交。更正未完成期间受理的追问任务进入延迟队列，Worker 自动延后到更正完成再答；补齐前 `GET /sessions/{id}` 仍返回原答，全部补齐后更正稿一起生效，答复带 `answer_version`（`original`/`corrected`）和 `correction_id` 标记。
- 重答逐句独立提交，中断后从第一条缺失更正稿的问句恢复，不产生重复登记；失败的更正可经 `POST /sessions/venue-corrections/{id}/retry` 重新入队。更正记录见 `GET /sessions/venue-corrections` 与 `GET /sessions/{id}/venue-corrections`。

## 运行

```bash
cp .env.example .env
docker compose up --build -d --wait
docker compose exec -T backend python -m scripts.seed_demo
curl http://127.0.0.1:18399/health
```

网关监听 18399，FastAPI 直连 19399，PostgreSQL 监听 17899。使用 `POST /auth/login` 获得令牌后发送 `Authorization: Bearer <token>`，接口定义为 `GET /openapi.json`。在 `backend/` 下可用 Python 3.11.2 安装 `requirements.txt`，设置 `DATABASE_URL`、`REDIS_URL` 和 `JWT_SECRET` 后分别启动 `uvicorn main:app` 和 `python -m core.queue_worker` 做本地开发。

| 用途 | 入口 | 领域实现 |
|---|---|---|
| 核对场馆与生效档案 | `GET /venues`、`GET /venues/{code}/policies?as_of=2026-07-20`、`GET /policy-documents` | `domain/venues.py`、`archive.py` |
| 录入版本和发布 | `POST /policy-revisions`、`GET /policy-revisions/drafts`、`POST /policy-revisions/{id}/publish` | `domain/editorial.py`、`policy_routes.py` |
| 登记咨询与读取历史 | `POST /sessions`、`POST /sessions/{id}/messages`、`GET /sessions/{id}`、`GET /sessions/{id}/original` | `domain/conversations.py`、`context.py`、`retrieval.py`、`synthesis.py` |
| 场馆更正与重答 | `POST /sessions/{id}/venue-corrections`、`GET /sessions/venue-corrections`、`POST /sessions/venue-corrections/{id}/retry` | `domain/corrections.py`、`dialogue_routes.py` |

集成测试位于 `backend/tests/`，需提供 `DATABASE_URL`（自动建用 `wangxu_test` 库）；无数据库环境时整组跳过：`cd backend && python -m pytest tests/`。

Compose 由 API、独立 Worker、PostgreSQL 16、Redis 7 和 Nginx 网关组成。任务与引用在 PostgreSQL，Redis 提供健康心跳。配置项涵盖端口、数据库、JWT 和演示开关及密码，详见 `.env.example`。主题 `Topic` 和对象 `Audience` 在 `backend/domain/contracts.py`、两个业务 SQL 迁移、`context.py` 和 `intents.py` 对齐。发布状态和答复状态由迁移约束并分别在 `editorial.py`、`conversations.py` 使用。

许可见 [LICENSE](LICENSE)。
