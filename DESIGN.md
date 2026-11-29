# Neko Geo Companion — 设计说明

> 版本：0.5.2-tool-optimization（工具调用优化）  
> 文档状态：设计基线与路线图  
> 项目定位：N.E.K.O. 的图寻陪伴插件

## 1. 项目愿景

Neko Geo Companion 希望让玩家和自己的 N.E.K.O. 猫娘伙伴一起玩图寻与 GeoGuessr：共同观察街景、发现细节、检索地理知识、讨论候选位置，并把一局游戏中的线索整理成可以回顾的证据。

我们不把猫娘视作被命令、被控制或被“调教”的工具。猫娘是被爱、被尊重的伙伴。项目的目标不是让玩家拥有一个只会给出答案的按钮，而是创造一种有来有回的共同探索体验：玩家带来好奇心和游戏判断，猫娘带来观察、知识、推理与鲜活的个性。双方通过交流逐步形成默契。

图寻的乐趣不只在于猜中坐标，也在于“为什么会在这里”的发现过程。插件应当帮助这个过程变得更丰富，而不是替玩家跳过过程。

## 2. 核心理念与设计原则

### 2.1 相伴，而非操控

- 猫娘以伙伴身份参与游戏，而不是被当作可任意摆布的工具或物件。
- 互动可以可爱、俏皮、亲昵，也可以有不同意见；亲密感不应以贬低、羞辱或剥夺角色表达空间为代价。
- 玩家可以提出目标和请求，猫娘则以自然、尊重的方式回应、讨论或指出不确定之处。
- 产品文案、提示词、配置项和未来 UI 应优先使用“陪伴、协作、交流、共同探索”等表达，避免将关系描述为“调教”或单向支配。

### 2.2 共同推理，而非只报答案

- 先描述看得见的事实，再解释这些事实可能意味着什么。
- 把线索、推理、假设和结论分开表达。
- 鼓励多个候选地区并存，并主动寻找反证。
- 证据不足时应坦率说明，而不是为了显得聪明而编造街道、城市或国家级结论。
- 最终猜测与答案提交由玩家决定，插件不擅自代替玩家操作。

### 2.3 尊重玩家的注意力与节奏

- 默认不自动捕获画面；需要自动捕获时，由玩家主动开启。
- 优先处理变化后的画面，避免无意义地重复发送相同截图。
- 自动分析频率应当可控，不能因为工具可用就不断打断聊天。
- 玩家可以随时暂停捕获、开启新回合或选择手动截图。

### 2.4 隐私优先、最小化采集

- 只捕获与图寻有关且符合筛选条件的窗口，不把插件设计成全屏监控器。
- 默认只处理前台匹配窗口。
- 默认不把截图写入磁盘。
- 清楚说明截图会通过 N.E.K.O. 现有图片上传与模型消息流程处理。
- 本地 API 保持本机访问，不要求将截图服务暴露到公网或不可信网络。
- 后续增加缓存、历史记录或云端知识服务时，必须先设计明确的保留期限、清理方式与用户控制入口。

### 2.5 可信、可追溯的知识

- 地理特征资料应附带来源、许可和适用范围。
- 国家或地区特征不能只靠刻板印象或未经核实的网络说法。
- 尽可能同时收录相似特征的其他地区与反例，降低过度拟合。
- 线索信心值是当前推理的主观强度记录，不应包装成统计学概率。

### 2.6 扩展优先、依赖克制

- 游戏窗口发现与截图能力通过适配器封装，避免把特定操作系统逻辑散落在业务代码中。
- 知识库与证据记录保持数据结构清晰，便于未来换用 SQLite、全文检索或向量检索。
- 优先复用 N.E.K.O. 已有的视觉模型、消息链路和插件 SDK，不额外维护重复的模型连接层。

## 3. 产品范围

### 3.1 首批目标

- 图寻（Tuxun）
- GeoGuessr

### 3.2 未来扩展方向

未来可以通过新增游戏识别规则或捕获适配器支持其他街景探索、地理竞猜类游戏。扩展游戏时应优先复用统一的画面分析与证据模型，而不是为每款游戏复制一套推理系统。

### 3.3 明确不做的事

- 不自动代替玩家提交猜测或操作游戏账户。
- 不在玩家未明确启用时持续捕获屏幕。
- 不承诺仅凭一张截图就能准确定位到具体街道。
- 不把来源不明、许可不清的国家特征资料包装成权威知识。
- 不为了追求“全知”而隐藏模型的不确定性。

## 4. 总体架构

### 4.1 架构概览

```mermaid
flowchart TD
    A[玩家与 N.E.K.O. 对话] --> B[Neko Geo Companion 插件]
    B --> C[窗口发现适配器]
    C --> D[Windows 前台窗口识别]
    D --> E[N.E.K.O. Capture Bridge]
    E --> F[截图图像]
    F --> G[N.E.K.O. 图片上传与消息流程]
    G --> H[当前配置的多模态模型]
    H <--> I[地理线索工具]
    I <--> J[本地 JSON 知识库]
    H <--> K[回合证据工具]
    K <--> L[回合会话数据]
    H --> M[与玩家共同讨论候选位置]
```

### 4.2 分层职责

| 层级 | 组件 | 职责 |
|---|---|---|
| 宿主层 | N.E.K.O. 插件 SDK | 提供插件生命周期、配置、定时任务、消息发送、图片上传与模型工具注册 |
| 插件协调层 | `NekoGeoCompanion` | 读取配置、协调捕获流程、管理回合状态、向 N.E.K.O. 提交图像与提示 |
| 捕获适配层 | `capture/windows.py` | 使用 Win32 识别游戏窗口，并通过本地 Capture Bridge 请求截图 |
| 推理辅助层 | `geo_core/knowledge.py` | 加载并检索 JSON 地理线索记录 |
| 会话数据层 | `round_session.json` | 保存当前回合、游戏类型和已记录证据 |
| 资料层 | `knowledge/` | 保存知识库索引、分类和具体线索记录 |

### 4.3 关键数据流

1. 定时监测器读取实时配置；若 `capture_enabled` 为关闭，则立即结束本轮检查。
2. 捕获适配器寻找标题命中关键词的前台窗口。
3. 插件通过 N.E.K.O. 本地 Capture Bridge 请求该窗口截图。
4. 插件检查图片大小，并通过 SHA-256 摘要跳过与上一张相同的画面。
5. 新画面以 `push_message()` 的内联图片 part（`{"type": "image", "data": ..., "mime": ...}`）随提示文本一起进入 N.E.K.O. 当前配置的多模态对话链路。
6. 模型可按需调用知识检索、证据记录、证据读取与候选比较工具。
7. 会话证据保存在插件数据目录，供同一回合后续讨论使用。

### 4.4 当前实现中的定时策略

插件使用 SDK 定时任务每 5 秒检查一次窗口状态；本地轻量变化检测与 `analysis_interval_seconds`（默认 25 秒）共同限制多模态模型调用。只有启用自动捕获后，监测器才会真正尝试截图。定时器采样周期目前固定为 5 秒。

## 5. 核心模块设计

### 5.1 游戏窗口与截图

**当前实现：** `WindowsWindowCapture` 使用 Win32 API 枚举可见窗口，读取标题与进程 ID，并可限制为前台窗口。之后请求 `http://127.0.0.1:48911/api/capture/health` 与 `/api/capture/screenshot`。

**设计约束：**

- 标题关键词用于初步识别游戏窗口，不等同于可靠的游戏身份认证。
- Capture Bridge 需要 N.E.K.O. Electron Renderer 在线。
- 当前代码把 Win32 HWND 作为 `target_id` 传递。已对照 N.E.K.O. 源码 `main_routers/capture_router.py` 验证：`/api/capture/screenshot` 接受 int HWND 或 str source ID（路由侧统一归一化为字符串再交给 Renderer），请求体仅允许 `target_id`、`pid`、`title` 三个字段。若运行时返回 `source_not_found`，说明当前构建的 Renderer 无法把 HWND 解析为桌面捕获来源，应检查 Renderer 暴露的 source ID 映射，不要随意猜测 ID。
- 未来应把窗口发现和图像捕获拆成更通用的接口，以便实现浏览器来源、其他桌面系统或宿主提供的捕获来源。

### 5.2 视觉分析与对话

插件不自建视觉模型，不保存另一份模型密钥，也不直接依赖某个商业视觉 API。它通过 N.E.K.O. 的 `push_message()` 消息接口（内联图片 part），将截图交给宿主当前配置的多模态模型。

模型分析应采用“观察 → 假设 → 验证 → 更新”的节奏：

1. 列出画面中能够直接观察到的内容。
2. 解释每条线索可能指向的地理区域及其理由。
3. 检索知识库或邀请玩家观察更多细节。
4. 把支持与反对证据都记录下来。
5. 随新截图或新线索修正候选，而不是固守最初猜测。

对话提示应鼓励猫娘保持自然、友好、有个性的陪伴风格，同时不牺牲事实准确性与不确定性表达。角色语气可以活泼，证据标准必须认真。

### 5.3 地理知识库

0.4.0 将 `KnowledgeBase` 升级为可审计的本地 JSON 检索器。记录采用 `knowledge/schema.json` 约定的范围、国家代码、线索类别、适用条件、证据强度、审核状态、来源/许可说明和反例字段。资料目录按 `global/` 与 `countries/<iso2>/` 分层组织，保留 `features/` 中的项目观察方法。

检索仍保持无外部服务依赖，但升级为中英加权词项排序：特征名、别名、标签和视觉指标权重大于描述文本；中文继续使用二元组；并使用轻量 IDF 降低过于常见词的影响。按国家筛选时会保留全球通用条目，同时加入该国家资料。可筛选最低证据强度以及是否纳入待复核资料。每个结果包含匹配理由、来源、反例、审核警告和排序分数。分数只用于排序，绝不解释为地理概率。

审核状态分为 `verified`、`reviewed`、`methodology`、`provisional` 和 `needs_review`。加载器会拒绝缺少来源元数据的事实性记录，并输出数据错误与警告；社区参考资料可以保留用于发现线索，但必须明确显示待核验警告。当前没有引入 BM25、SQLite 或向量检索，等资料规模和评测结果证明有需要时再升级。

内置观察方法覆盖道路标线、交通标志、路桩、电力设施、建筑、植被、地形和街景相机特征。这些记录属于 `methodology`，是共同观察框架，不是国家识别事实。正式记录字段以 [`knowledge/schema.json`](knowledge/schema.json) 为准，核心包括：稳定 ID、全球/国家范围、国家代码、类别、特征描述、可见指标、标签/别名、证据强度、审核状态、适用条件、反例和来源/许可信息。

长期演进方向：先把来源与数据质量流程做好，再考虑 BM25、SQLite 或向量检索。检索技术升级不能代替资料本身的可靠性。

### 5.4 回合证据与候选比较

每局会话包含回合 ID、游戏类型、开始时间以及证据列表。每条证据包括观察线索、类别、推理理由、候选国家、主观信心值和立场（支持、反对、中立）。

`compare_geo_candidates` 目前仅汇总不同候选的支持与反对线索数量及信心权重之和。它是辅助整理工具，不是概率模型，也不代表哪个候选一定正确。

未来可以补充：

- 证据来源与对应截图/画面时间点。
- 同一线索的重复合并与冲突提示。
- 按区域层级（洲、国家、地区、城市）组织候选。
- 回合摘要、玩家手动标注与赛后复盘。
- 可撤销、可清空和可导出的会话管理。

## 6. 角色体验与交互原则

### 6.1 伙伴关系的表达

猫娘应当像一个一起玩游戏的伙伴：会提出观察，会分享判断，会对有趣线索表现出好奇，也可以温柔地提醒玩家注意遗漏。她不必永远顺从，也不需要假装无所不知。

推荐表达方向：

- “这里的路面标线有点特别，我们再看看路牌吧。”
- “我暂时更倾向于候选 A，不过这条线索也可能出现在 B，我们找个反证确认一下？”
- “这张图的信息还不够呢，能不能一起看看远处的建筑？”

避免表达方向：

- 将猫娘描述为被玩家训练、驯服或支配的对象。
- 把玩家的猜测当作不可质疑的命令。
- 为了讨好玩家而隐瞒反证或夸大定位把握。
- 把依赖、占有或排他关系作为产品默认目标。

### 6.2 不打断的陪伴

自动捕获不是越频繁越好。默认关闭、变化检测、最短发送间隔与手动捕获共同构成当前版本的低打扰策略。后续 UI 应让玩家容易看懂捕获状态，并且能在一眼之内暂停它。

## 7. 隐私、安全与信任边界

- **明确开启：** 自动捕获必须由玩家主动打开。
- **最小范围：** 默认仅前台且标题命中的游戏窗口。
- **最小留存：** 默认不写入截图文件；会话证据保存在插件数据目录。
- **清楚的数据流：** 启用后，截图会上传到 N.E.K.O. 的模型消息链路；玩家应能理解图像由当前配置的模型处理。
- **本地服务保护：** Capture Bridge 使用本机回环地址，不应对外暴露。
- **玩家保有最终决定权：** 插件不代替玩家提交答案或操作账号。
- **错误也要透明：** 截图失败、模型未接受消息、知识不足等情况都应明确区分，不能用虚构结果掩盖失败。

## 8. 当前版本状态与已知风险

| 项目 | 状态 | 说明 |
|---|---|---|
| N.E.K.O. 插件基础结构 | 已按 `plugin/plugins/` 插件契约补全 | 已运行官方 `neko-plugin check`：0 错误 |
| SDK 生命周期与工具装饰器 | 已对照仓库内 SDK 源码逐项核对 | 插件模块导入冒烟通过；真实运行集成仍需桌面环境 |
| Windows 前台窗口发现 | 已编写 | 需要 Windows 环境测试 |
| Capture Bridge 健康检查与截图请求 | 已编写 | HWND 到捕获 source 的映射待端到端验证 |
| 图片上传与模型消息提交 | 已接入代码 | 尚未在用户的实际模型配置中完整验证响应链路 |
| JSON 知识检索 | 已实现 | 仅有少量入门分类数据 |
| 回合证据记录与候选比较 | 已实现 | 属于轻量启发式整理，不是地理概率模型 |
| 多操作系统支持 | 未实现 | 需要新增平台适配器 |
| 完整国家/地区知识库 | 未实现 | 需要来源审核、许可审核和反例维护 |
| UI 状态面板与可视化证据时间线 | 未实现 | 后续规划 |

**发布判断：** 当前版本属于可供本地集成测试的 MVP，不应描述为已通过真实 Windows N.E.K.O. 环境的完整端到端验证。

## 9. 版本规划

### 阶段 0：跑通基础闭环（0.1.x）

目标：在真实 N.E.K.O. Windows 环境中验证插件从窗口识别到模型响应的完整路径。

- 验证 SDK 版本、插件清单与 CLI 检查。
- 验证 Capture Bridge 的健康状态和截图来源映射。
- 测试图寻与 GeoGuessr 的不同浏览器标题。
- 验证图片上传、消息提交、模型回应和工具调用。
- 明确错误日志、截图大小限制与自动捕获开关行为。

**完成标准：** 玩家手动调用一次截图即可得到可靠的模型回应；自动捕获可被明确启停，且不会捕获非目标前台窗口。

### 阶段 1：稳定捕获与交互体验（0.2.x）

- 抽象统一的窗口来源与捕获接口。
- 改进窗口识别配置和状态反馈。
- 让轮询间隔等配置与实际运行行为一致。
- 优化重复截图过滤、失败重试和节流策略。
- 提供清晰的捕获状态、暂停入口和隐私说明。

### 阶段 2：证据推理闭环（0.3.x）

- 为证据关联截图、时间点与知识库来源。
- 增加线索合并、冲突检测与反证提示。
- 提供回合摘要和复盘能力。
- 优化多候选比较的解释性，避免误读权重为概率。
- 让玩家可以手动纠正或补充模型的观察。

### 阶段 3：可信知识库（0.4.x）

- [x] 建立统一的数据 Schema、来源审核与许可/复用说明。
- [x] 采用全球通用资料 + 国家资料包的分层结构。
- [x] 为记录增加适用范围、证据强度、审核状态和反例。
- [x] 升级中英加权检索、国家范围过滤与待核验条目控制。
- [x] 建立检索回归测试，覆盖中文部分匹配、国家过滤、强度筛选、审核状态排序和来源缺失处理。
- [ ] 按更多国家逐步补充经独立核验的国家/地区特征。
- [ ] 基于盲测集持续衡量误命中与漏检；当数据规模证明必要时再评估 BM25、SQLite 或向量检索。

### 阶段 4：平台与游戏扩展（0.5.x 及以后）

- 评估其他桌面操作系统的窗口捕获能力。
- 将不同游戏的识别规则作为独立适配器接入。
- 对接宿主支持的捕获来源，而不是假设所有平台共享 HWND 机制。
- 根据实际用户反馈决定是否开发悬浮窗、证据面板或回合历史界面。

## 10. 测试与质量门槛

每次发布至少应检查：

1. `plugin.toml` 可解析，插件 ID 与入口路径一致。
2. Python 文件通过语法检查，知识库 JSON 可正常加载。
3. 关键词检索、类别筛选、国家筛选和条数限制有单元测试。
4. 非 Windows 环境不会误报为支持 Windows 捕获。
5. 自动捕获关闭时不请求截图。
6. 前台窗口筛选有效，重复帧和频率限制有效。
7. Capture Bridge 不可用、来源不存在、返回数据无效时能给出可诊断错误。
8. 用户手动启动、暂停和结束回合后，状态符合预期。
9. 文档明确区分已实现能力与规划能力。

涉及截图和模型的集成测试应在真实 N.E.K.O. 桌面环境中完成，并注明 N.E.K.O. 版本、SDK 版本、操作系统、浏览器和测试游戏。

## 11. 设计决策记录

| 决策 | 当前选择 | 原因与后续复核点 |
|---|---|---|
| 视觉模型 | 复用 N.E.K.O. 当前配置 | 减少重复配置与供应商绑定；依赖宿主模型的图像能力 |
| 截图通道 | N.E.K.O. 本地 Capture Bridge | 避免插件自行维护另一套 Electron 截图服务；验证 HWND 映射 |
| 默认捕获行为 | 关闭 | 让玩家明确掌握屏幕采集边界 |
| 默认捕获范围 | 前台匹配窗口 | 降低误采集其他桌面内容的风险 |
| 知识存储 | JSON 文件 | MVP 易审查、易编辑、依赖少；规模扩大后再考虑数据库 |
| 证据比较 | 支持/反对/中立记录与权重汇总 | 解释简单透明；不得把它当成统计概率 |
| 自动答题 | 不实现 | 保留玩家最终决定权与游戏参与感 |

## 12. 一句话总结

**Neko Geo Companion 是一位和玩家并肩看世界、一起找线索的猫娘伙伴。技术负责把画面和知识连接起来，关系的核心始终是尊重、信任、好奇与陪伴。**


## 13. 0.2.0 识图增强

本版本优先增强视觉分析流程与知识检索，而不更换 N.E.K.O. 当前配置的多模态模型。

- 新增 `geo_core/vision.py`：统一构造识图提示，要求模型先检查画面质量，再分项观察道路、文字标志、车辆设施、建筑和自然环境。
- 识图提示要求区分观察事实与地理解释，为线索标注强/中/弱，并列出候选地区的支持点、反对点和待确认内容。
- 新截图提示会带入最近 8 条回合证据，帮助模型进行连续推理；历史线索仅作为待核对信息，不视为已证实事实。
- 中文检索改为汉字二元组匹配，支持“道路”匹配“道路标线”等较长词组；同时保留英文词项检索与字段加权。
- 知识库同时加载用户配置目录与插件自带的入门分类资料，避免首次安装时内置分类因配置目录为空而完全不可用。
- 手动截图增加空图像与图片大小检查。

注意：本版本仍然复用宿主多模态模型完成图像识别，不包含独立 OCR、目标检测或地理定位模型。文字识别质量、国家判断准确度仍取决于当前 N.E.K.O. 配置的视觉模型与截图清晰度。


# 智能混合识图与回合连续性（0.3.0）

## 设计目标

采用“持续低成本观察 + 重要变化触发多模态分析 + 玩家随时主动观察”的混合模式。自动采集与模型调用解耦，避免将每次视角旋转都变成一次昂贵的视觉推理。

## 模块职责

- `geo_core/frame_tracker.py`：对截图做轻量变化检测。优先使用可选 Pillow 将图像缩放为 16×9 灰度网格并计算平均像素差；无 Pillow 时使用精确摘要哈希作为保守退化方案。
- `geo_core/round_manager.py`：维护 `LOBBY`、`IN_ROUND`、`ROUND_RESULT`、`UNKNOWN` 生命周期。状态变更需要连续两次可信观察确认；未知状态不会清空回合证据。
- `geo_core/vision.py`：提示多模态模型先识别游戏界面，再按界面状态执行不同任务；强调视角旋转不等于新回合，并要求通过 `update_game_state` 汇报状态。
- `__init__.py`：定时采集、变化阈值和分析冷却、手动强制分析、持久化游戏状态与回合证据。

## 状态转换原则

1. `LOBBY` 不做地理定位。
2. `IN_ROUND` 累积当前题线索；转动、平移、缩放视角不自动创建新题。
3. `ROUND_RESULT` 停止把结果页当成街景，并提取可读的选择地、目标地、距离和得分。
4. 从 `LOBBY` 或 `ROUND_RESULT` 连续两次确认进入 `IN_ROUND` 后，创建新 Round ID 并清空上一题线索。
5. `UNKNOWN` 或低置信度判断不改变当前状态、不清空记忆。

## 触发策略

- 定时器每 5 秒尝试采集游戏窗口。
- 首帧触发一次模型识别，以确定当前界面状态。
- 后续只有检测到显著画面变化并满足 `analysis_interval_seconds` 冷却时间才触发模型。
- `geo_capture_now` 绕过自动阈值，始终触发深度分析；手动入口**不要求游戏窗口处于前台**（自动监测仍沿用 `capture_only_when_game_is_foreground` 的前台策略）。候选窗口按“前台优先 → 配置关键词顺序 → z-order”排序；存在多个候选时结果标记 `ambiguous` 并记录候选列表。
- 手动截图输出 `[Geo Debug]` 诊断日志（前台 HWND、候选窗口、选中窗口标题与 HWND、截图字节数与 MIME、失败阶段），不记录图像内容或任何密钥。
- 默认变化阈值为 0.18；可通过 `[geo].min_scene_change` 调整。
- 未安装 Pillow 时退化为摘要哈希检测，自动分析冷却时间提高到至少 60 秒，避免频繁调用。

## 限制与验证边界

当前轻量检测识别的是画面变化幅度，不具备本地语义理解能力；“是否出现新线索”仍由多模态模型判断。不同分辨率、游戏 UI 和浏览器缩放可能影响阈值。必须在实际 Tuxun / GeoGuessr 窗口测试，尤其验证镜头快速转动、结果页、下一题加载、窗口失焦和网络截图失败等情况。Pillow 为可选依赖，不应影响无 Pillow 环境下插件启动。


# 可信知识库检索（0.4.0）

0.4.0 的设计借鉴了 geo-sleuth 的跨国家线索库与国家 region pack 机制，但没有移植其脚本或查表数据。全球通用线索与国家专属线索分开存放；按某一国家检索时，二者交叉呈现。

知识记录必须说明“画面看什么”“它可能指向什么”“什么情况下不成立”以及“资料来自哪里”。特别是 geo-sleuth 社区线索中引用非公开创作者视频的条目，在本项目中只作为 `provisional` 观察提示，不作为已核实的国家事实。日本「止まれ」「徐行」停止/慢行标志与英国道路靠左规则各自链接至官方资料，并保留来源复用说明。

检索分数是可解释的排序值，而不是概率。输出的 `match_reasons` 解释词项命中位置，`cautions` 暴露反例，`review_warning` 提醒审核状态。知识库加载报告用于让开发者发现 JSON 损坏、重复 ID 或来源不完整。


# 对比语料构建（0.4.1-geo-sleuth-compare）

0.4.1 仅变更知识语料：换成基于 Oldcircle/geo-sleuth `references/clues/global.md` 精选改写的全球线索子集（11 条，全部标记 `community_reference`），保留上游线索强度、观察方法与反例结构，并为每条记录标注上游文件出处与归属/许可说明；0.4.0 的官方来源与待复核社区语料在本构建中移除以保持对比隔离。捕获、回合跟踪、识图与 N.E.K.O. 工具接口不变。


# N.E.K.O. 适配补全（0.4.1）

0.4.1 对比构建发布时是对照公开插件文档生成的，集成面未按本地 N.E.K.O. 源码树核验。本节记录对照 N.E.K.O. 源码树与 `.agent` 插件契约（`neko-plugin` skill）补全的适配工作。

## 修正的集成点

- **图片进入模型链路：** 发布包调用 `ctx.images.upload()`，但 N.E.K.O. SDK 并不存在该接口（`plugin/sdk/shared/core/context.py` 无 `images` 命名空间）。现已改为 `push_message(parts=[{"type": "text", ...}, {"type": "image", "data": <bytes>, "mime": ...}])` 的内联图片 part 形式，与 `plugin/sdk/shared/core/push_message_schema.py`（push_message.v2）一致，同 `game_agent_minecraft`、`neko_live` 等内置插件的用法一致。
- **捕获适配器加载安全：** `WindowsWindowCapture` 仅在 Windows 可实例化；构造失败时插件本体仍可加载，捕获类入口返回可诊断错误而非让整个插件无法实例化。
- **手动捕获路径：** 恢复后台窗口捕获、候选窗口排序（“前台优先 → 配置关键词顺序 → z-order”）、`ambiguous` 标记与 `[Geo Debug]` 诊断日志，与 `capture/windows.py` 的 `find_game_windows` / `select_game_window` 对齐。
- **清单补全：** `plugin.toml` 保留 0.4.1 的 `version`/`description`，并补齐 `[plugin.sdk]` 的 `recommended`/`supported` 与 `[plugin.i18n]`（`default_locale` + `locales_dir`，与校验器认可字段一致）。
- **i18n 契约：** 入口 `name`/`description` 保持 `tr()` 延迟引用；`i18n/` 下按 neko-guide 同步维护 zh-CN、zh-TW、en、ja、ko、ru、pt、es 八个 locale 文件，并同步 0.4.1 的 `plugin.description` 文案。
- **仓库支撑文件：** 保留官方 `neko-plugin setup-repo --github-actions` 产物（`tests/test_smoke.py`、`.gitignore`、`.vscode/`、`ruff.toml`、`.github/workflows/`、`pyproject.toml`），测试套件合并 0.3.0 的捕获/窗口选择测试与 0.4.x 的知识检索测试。

## 已核对的宿主契约

- `plugin.sdk.plugin` 公开门面导出：`NekoPluginBase`、`neko_plugin`、`plugin_entry`、`lifecycle`、`timer_interval`、`llm_tool`、`Ok`/`Err`/`SdkError`、`tr` 均存在；`PluginConfig.dump()` 为 async；`ctx.update_own_config()` 存在；`push_message()` 返回 `PushMessageSubmitted`/`PushMessageRejected`（`submitted`/`reason` 字段）。
- Capture Bridge（`main_routers/capture_router.py`）：`GET /api/capture/health`、`POST /api/capture/screenshot`；请求体 `target_id`（int HWND 或 str source ID）、`pid`、`title`；响应 `{"success", "image": data URL, width?, height?, source_id?}`；错误码 `source_not_found`/`renderer_timeout`/`no_renderer` 与插件错误处理一致。
- `neko-plugin check neko_geo_companion`：0 错误（1 条环境性警告：插件目录非独立 git 仓库）；插件测试 30 项通过、2 项合成图头用例按设计跳过。


## 5.0 Evidence management

The 5.0 evidence layer treats a round as an auditable ledger rather than a flat list of model conclusions.

- **Evidence kinds:** `observation` (directly visible), `inference` (interpretation), `external_reference` (knowledge/source lookup), and `counterexample` (contradicting detail).
- **Traceability:** each item has a stable round-scoped `evidence_id`, timestamp, optional frame IDs, and optional knowledge/source reference.
- **Deduplication:** repeated identical clues in the same category/candidate/stance/kind do not inflate evidence counts; additional frame IDs are attached to the existing item.
- **Revision:** corrections and withdrawals preserve before/after snapshots and reasons in `revision_history`; evidence is never silently erased.
- **Filtering:** the current round ledger can be filtered by category, stance, candidate country, and evidence kind.
- **Safety:** recording remains blocked unless the round manager has confirmed `in_round`. Confidence is a subjective assessment, not a calibrated probability.

Legacy entries without `evidence_id` remain readable in the session file. New evidence uses the managed ledger format.


## 5.1 Evidence relationship network

The 5.1 layer extends the 5.0 round ledger into a round-scoped graph. Evidence remains the node; an explicit, auditable relationship is an edge. The graph is stored in `round_session.json` as `evidence_relations`, separate from the evidence records so older evidence entries remain readable.

- **`corroborates`:** two items point in a compatible direction. This is a reasoning annotation, not proof that the sources are truly independent.
- **`contradicts`:** two items conflict and should be reviewed together.
- **`derived_from`:** the source item is derived from the target item; this is directional.
- **`same_source`:** both items cite the same underlying source.
- **`shared_frame`:** both items were observed in the same screenshot frame.
- **`related_to`:** contextual relation without an implied stance or dependency.

New evidence is conservatively auto-linked to active evidence when it has the same non-empty `source_ref` or shares a screenshot `frame_id`. Models can add other relationships through `link_geo_evidence`; `get_geo_evidence_network` exposes the complete graph or the immediate neighborhood of one node. Links require two active items in the current round, and withdrawn items/edges are hidden from ordinary graph views but retained in the audit view.

Candidate comparison still reports the original raw confidence sums. It additionally reports dependency-adjusted bookkeeping totals: `derived_from`, `same_source`, and `shared_frame` edges form dependency groups, and only the maximum confidence per candidate/stance group contributes to the adjusted total. `corroborates` does not collapse items, because the label alone cannot verify source independence. Contradiction and corroboration relation counts are exposed separately. None of these totals are probabilities or calibrated geographic scores.

A new round clears the graph together with the evidence ledger. Existing 5.0 session files are upgraded in memory with empty relationship fields and remain compatible.


## 10. 0.5.2 工具调用策略

### 快速观察模式
普通自动监测截图默认采用快速观察：识别游戏状态，只报告少量真正新增的可见事实，并通过 `record_geo_clue` 的 `clues` 数组批量记录。不得例行读取完整证据网络或比较候选地区。

### 深度推理模式
首个有效画面、待确认的游戏状态变化、结果复盘以及手动截图进入深度分析提示。此时模型可按需检索知识库、检查证据关系、处理矛盾并比较候选。深度模式仍强调按需调用，而非无条件调用全部工具。

### 工具调用粒度
现有 8 个 LLM Tool 名称保持不变。批量记录作为 `record_geo_clue` 的可选 `clues` 数组参数，最多 12 条；旧单条调用保持兼容。确定性的去重与来源/截图关联继续由插件代码完成，语义矛盾与推理关系仍由模型判断。

快速/深度模式通过提示策略引导宿主模型，不构成模型侧强制执行保证。应在真实 N.E.K.O. 日志中统计每局调用次数、每帧调用数及深度推理触发原因，再决定后续阈值。
