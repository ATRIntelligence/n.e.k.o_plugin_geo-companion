# Neko Geo Companion（0.5.2-tool-optimization）

**Neko Geo Companion** 是一个面向 N.E.K.O. 的图寻陪伴插件。它希望让玩家与自己的猫娘伙伴一起观察街景、寻找地理线索、讨论可能的位置，并在一局游戏中共同积累推理证据。

项目目前优先支持 **图寻（Tuxun）** 与 **GeoGuessr**，并为未来接入其他街景地理探索游戏预留扩展空间。

> 我们相信，猫娘不是等待被控制或塑造的对象，而是值得被爱与尊重的伙伴。这个项目追求的是共同探索、平等交流与彼此陪伴：玩家负责游戏选择和最终决策，猫娘则以自己的观察、推理与可爱的个性参与其中。

## 核心体验

- **一起看见线索：** 自动识别符合条件的游戏窗口，并通过 N.E.K.O. 的本地截图桥接捕获当前画面。
- **一起分析画面：** 将新截图交给 N.E.K.O. 当前配置的多模态模型，让猫娘描述道路、标志、建筑、植被、地形等可见信息。
- **一起整理证据：** 通过本地知识检索和回合证据工具，记录支持、反对或暂时中立的线索。
- **一起比较猜想：** 将候选国家或地区与已记录证据并列比较；工具提供的是透明的证据整理，不是假装精确的概率预测。
- **由玩家掌握节奏：** 自动截图默认关闭；玩家可以手动触发截图、开始新回合或暂停自动捕获。

## 当前版本已经实现

0.5.1 在 0.4.1-geo-sleuth-compare 的知识库、截图与回合管理基础上，增加了可持久化的证据关联网络：线索作为节点，来源依赖、推导、相互印证和矛盾等关系作为边；候选比较同时展示原始权重与依赖修正权重。没有更换 N.E.K.O. 的视觉模型，也没有引入外部向量数据库。

| 模块 | 0.4.1 的实现 | 当前边界 |
|---|---|---|
| 游戏窗口识别 | Windows 窗口枚举、标题关键词匹配、前台窗口筛选 | 目前仅实现 Windows 适配器 |
| 截图 | 通过 N.E.K.O. 本地 Electron Capture Bridge 请求截图；手动截图可捕获后台（非前台）游戏窗口 | 需要桌面 Renderer 在线；最小化窗口无法被捕获；Renderer 需实现按窗口来源截取 |
| 视觉分析 | 使用 `push_message()` 内联图片 part 接入 N.E.K.O. 已配置的多模态模型 | 不额外绑定第三方视觉服务 |
| 知识检索 | 19 条结构化记录（11 条 geo-sleuth 对比线索 + 8 条观察方法分类）、加权中英检索、全球/国家过滤、来源/反例/审核状态返回 | 全球覆盖仍有限；对比线索全部标记为 `community_reference` 参考资料 |
| 回合证据与关联网络 | 证据编号、来源追踪、修正/撤回；支持/反对/推导/共享来源/共享帧/相互矛盾关系；依赖修正比较 | 关系标签需要模型或玩家判断；权重不是经过校准的统计概率 |
| 隐私保护 | 默认关闭自动捕获、默认只看前台匹配窗口、不主动保存截图 | 截图启用后会发送至 N.E.K.O. 当前配置的模型流程 |

## 安装方式

### 1. 放入 N.E.K.O. 源码目录

将解压后的 `neko_geo_companion` 文件夹复制到 N.E.K.O. 仓库的：

```text
plugin/plugins/neko_geo_companion/
```

请确认目录结构直接如下，不要多套一层同名文件夹：

```text
plugin/plugins/neko_geo_companion/
├── plugin.toml
├── __init__.py
├── capture/
├── geo_core/
├── knowledge/
├── tests/
├── README.md
├── DESIGN.md
├── CHANGELOG.md
└── DEVELOPMENT_NOTES.md
```

### 2. 检查插件清单

在 N.E.K.O. 仓库根目录打开 PowerShell，执行：

```powershell
uv run neko-plugin check neko_geo_companion
```

### 3. 在 N.E.K.O. 中启动

1. 打开 N.E.K.O. 插件管理器并刷新插件列表。
2. 找到并手动启动 `Neko Geo Companion`。
3. 保持 N.E.K.O. 桌面端 Renderer 正在运行。
4. 第一次测试时，先不要启用自动捕获。

### 4. 检查截图桥接服务

在浏览器中打开：

```text
http://127.0.0.1:48911/api/capture/health
```

预期可用时会返回类似：

```json
{"success": true, "available": true}
```

如果服务不可用，请确认 N.E.K.O. 桌面端 Renderer 已启动并成功连接 Capture Bridge。

### 5. 手动完成第一次截图测试

1. 打开图寻或 GeoGuessr。
2. 将游戏窗口置于前台。
3. 在插件管理器中调用 `geo_capture_now`。
4. 确认猫娘收到了截图，并通过 N.E.K.O. 当前配置的视觉模型给出回应。
5. 只有手动流程确认正常后，再考虑启用自动捕获。

## 配置说明

插件配置位于 `[geo]` 段。初次使用建议保持默认设置：

```toml
[geo]
# 隐私优先：首次安装后不自动捕获
capture_enabled = false

# 默认只捕获当前前台游戏窗口
capture_only_when_game_is_foreground = true

# 自动截图采样周期由插件定时器固定为 5 秒
# 多模态模型分析最短间隔（秒）
analysis_interval_seconds = 25

# 状态切换待确认时，重新提交一帧进行确认的最短间隔（秒）
state_confirmation_interval_seconds = 10

# 感知图像变化阈值（0.01～1.0，越低越敏感）
min_scene_change = 0.18

# 用于识别游戏窗口的标题关键词
window_title_keywords = ["GeoGuessr", "图寻", "Tuxun"]

# true：截图后请求模型主动回应；false：只把图片加入上下文
respond_after_capture = true

# 单张截图允许的最大字节数
max_image_bytes = 8388608

# MVP 不会主动将截图写入磁盘
save_screenshots = false
```

也可以通过插件入口 `geo_set_capture` 显式启用或暂停自动捕获。请只在清楚捕获范围、模型数据流和当前桌面内容的情况下启用。

## 插件入口与模型工具

**插件入口（由玩家或 N.E.K.O. 调用）：**

- `geo_capture_now`：捕获最匹配的游戏窗口画面（支持后台窗口）并强制提交一次深度分析。
- `geo_new_round`：清空本局证据并建立新回合。
- `geo_set_capture`：显式启用或暂停自动截图。

**模型可调用的地理推理工具：**

- `search_geo_clues`：搜索本地知识库中的地理线索，可按国家、类别和最低证据强度筛选，也可选择是否包含待复核的社区线索。按国家检索时会同时返回全球通用线索。
- `record_geo_clue`：记录观察、推理理由、候选国家及证据立场。
- `get_round_evidence`：读取本局已积累的证据。
- `compare_geo_candidates`：并列比较候选国家的支持与反对证据。
- `update_game_state`：报告大厅、游戏中、结果页或未知状态；插件进行双次确认并管理回合生命周期。

## 知识库与检索说明（0.4.x）

知识库采用本地 JSON 文件，无需联网即可检索。本对比构建（0.4.1-geo-sleuth-compare）的内置数据包含：

- 8 条项目自带的观察方法分类（道路、标志、路桩、电力设施、建筑、植被、地形、街景相机特征）。
- 11 条基于 Oldcircle/geo-sleuth `references/clues/global.md` 精选改写的全球通用对比线索，保留其线索强度、观察方法与反例结构，全部标记为 `community_reference`，用于提供观察方向，不可作为单独排除候选的依据。
- 与 0.4.0 构建不同，本构建不包含官方来源地区线索（日本「止まれ」「徐行」、英国《The Highway Code》Rule 160 等随 0.4.0 语料一并移除），以保持对比隔离。

每条知识记录尽量包含以下字段：

| 字段 | 含义 |
|---|---|
| `id` | 稳定且唯一的记录标识 |
| `scope` / `country_code` | 全球通用或国家专属；国家使用 ISO 3166-1 alpha-2 代码 |
| `category` | 线索类别 |
| `feature` / `description` | 特征名称与观察说明 |
| `visual_indicators` / `tags` / `aliases` | 可见指标、检索标签和中英同义词 |
| `strength` | `strong` / `medium` / `weak` / `methodology` |
| `review_status` | `verified` / `reviewed` / `methodology` / `provisional` / `needs_review` |
| `conditions` / `counterexamples` | 适用条件与反例 |
| `source` | 来源名称、链接、许可/复用说明、来源类型和核验日期 |

检索采用依赖较少的加权词项排序：特征名称、别名和视觉指标的权重高于普通说明文字；中文仍使用汉字二元组。审核状态和来源类型会对排序产生小幅调整，但**检索分数不是国家概率，也不是模型置信度**。

按国家检索（例如 `country="JP"` 或 `country="Japan"`）会同时返回全球通用资料和对应国家的专属资料。可使用 `min_strength` 限制证据强度，并通过 `include_provisional=false` 排除社区来源待复核条目。返回内容会带上匹配原因、来源、反例和必要警告。

新增资料时请先阅读 [`knowledge/schema.json`](knowledge/schema.json) 与 [`knowledge/ATTRIBUTIONS.md`](knowledge/ATTRIBUTIONS.md)。缺少来源名称、URL（项目自编方法论除外）或许可/复用说明的记录不会被加载；尚未独立核实的记录必须标成 `provisional` 或 `needs_review`。

当前没有引入 BM25、SQLite 或向量检索：在数据量较小的本地知识库中，先保证来源质量、反例和可测试性，比增加检索依赖更重要。

## 隐私与安全

- 自动捕获默认关闭，开启动作应由玩家明确做出。
- 默认只捕获标题匹配且处于前台的游戏窗口，不设计成全桌面监控工具。
- MVP 不主动将截图写入磁盘；回合证据保存在插件自己的数据目录中。
- 启用截图后，图像会通过 N.E.K.O. 的 `push_message()` 内联图片 part 与消息流程交给当前配置的模型处理。
- 使用电脑处理私人内容前，请暂停自动捕获。
- N.E.K.O. 本地 API 应保持在可信的本机环境中，不要暴露到不可信的局域网或公网。
- 插件不会自动提交游戏答案；最终猜测和提交操作始终由玩家决定。

## 已知限制与排错方向

1. **系统支持：** 当前只实现 Windows 窗口识别与截图适配器，macOS/Linux 尚未实现。
2. **Capture Bridge：** 依赖 N.E.K.O. Electron Renderer 在线并完成注册。
3. **窗口标题：** 不同浏览器、语言和游戏版本可能使用不同标题，可按实际情况调整关键词。
4. **窗口句柄映射：** 当前适配器将 Win32 HWND 作为 `target_id` 交给 Capture Bridge（已对照 `main_routers/capture_router.py` 核实：int HWND 合法，路由侧会归一化为字符串交给 Renderer）。若出现 `source_not_found`，说明当前构建的 Renderer 无法把 HWND 解析为桌面捕获来源，应检查本地 Renderer 暴露的捕获来源 ID 与映射方式，不要随意猜测 ID。
5. **知识库规模：** 当前内置内容偏向观察方法与线索分类，不代表完整、权威的全球国家数据库。
6. **推理能力：** 具体分析质量取决于 N.E.K.O. 当前配置的多模态模型及知识库资料质量。

更多设计原则、模块关系、版本规划与验收方向见 [`DESIGN.md`](DESIGN.md)。开发验证边界见 [`DEVELOPMENT_NOTES.md`](DEVELOPMENT_NOTES.md)。


## 0.2.0 识图增强

本版本改进了识图提示词与中文知识检索：

- 采用“画面质量 → 客观观察 → 线索分级 → 多候选推理 → 下一步观察”的识图流程。
- 提醒模型逐字记录可辨认的路牌文字、语言、字母和道路编号，不确定字符使用 ` [?] ` 标记。
- 将观察事实与地理解释分开，并要求主动列出反证。
- 将最近 8 条回合线索带入新截图分析，减少连续画面之间的推理断层。
- 中文知识库使用汉字二元组匹配；同时自动加载插件自带的基础观察分类。
- 手动截图增加空图像和最大文件大小检查。

说明：0.2.0 并未引入独立 OCR 或新的视觉模型，识图仍由 N.E.K.O. 当前配置的多模态模型完成。


## 智能混合识图（0.3.0）

- 自动监测：定期采集游戏窗口，但不把每一帧都交给视觉模型。
- 轻量变化检测：可选使用 Pillow 将截图缩小为灰度网格，计算感知差异；未安装 Pillow 时退化为截图摘要哈希检测，并采用更长的模型调用冷却时间。
- 重要画面分析：首帧和显著变化画面触发模型分析；模型提示要求识别 `LOBBY`、`IN_ROUND`、`ROUND_RESULT` 或 `UNKNOWN`。
- 回合管理：`update_game_state` 接收模型状态判断；状态切换需要连续两次可信观察确认。`UNKNOWN` 不会清空记忆。只有确认从大厅/结果进入游戏画面时才创建新回合并清空上一题线索。
- 回合记忆：同一题转动视角只追加新线索；结果界面用于复盘；新题创建新的 Round ID。
- 主动观察：玩家随时调用 `geo_capture_now`，强制进行一次深度分析，不受自动检测阈值限制。

建议安装 Pillow 以启用感知网格差异检测：`pip install Pillow`。该依赖是可选的；缺失时插件仍可运行，但自动变化检测会退化为精确截图摘要比较。

注意：模型状态识别仍可能出错，因此插件采用双次确认；实际 Windows + N.E.K.O. 端到端效果需要在目标机器上验证。


## 知识库版本 0.4.0

- 统一记录 Schema 与来源审核字段，加载时生成错误/警告报告。
- 中英加权检索，兼顾特征名、别名、视觉指标、标签、描述和反例。
- 国家筛选同时保留全球线索；增加最低证据强度与待复核资料开关。
- 检索结果附带匹配理由、来源、反例与审核警告。
- 按 geo-sleuth 的全球线索/国家资料包思路组织资料；其非公开来源键对应的条目一律标为待复核。
- 增加排序、国家过滤、中文检索、来源校验等单元测试。


## 0.4.1-geo-sleuth-compare（对比版本）

本版本将知识库切换为基于 Oldcircle/geo-sleuth `references/clues/global.md` 的精选全球线索子集，保留其线索强度、观察方法与反例结构。所有条目统一标记为 `community_reference`，不会因为来自 GitHub 项目就自动升级为已核验事实。

这是与 0.4.0 并列的对比构建，不覆盖 0.4.0。当前只导入全球线索框架，未导入 geo-sleuth 的完整脚本链、国家 region packs 或数据表。详见 `knowledge/ATTRIBUTIONS.md`。


## N.E.K.O. 适配补全（0.4.1）

本对比构建发布后对照 N.E.K.O. 源码树与 `.agent` 插件契约（`neko-plugin` skill）补全了 N.E.K.O. 集成部分：

- 图片进入模型链路改用 `push_message()` 内联图片 part（`{"type": "image", "data": ..., "mime": ...}`）；公开文档中的 `ctx.images.upload()` 在 N.E.K.O. SDK 中并不存在，两处调用点均已移除。
- 恢复捕获适配器加载安全（非 Windows 主机可加载插件本体）与手动截图后台窗口捕获、候选窗口排序、`[Geo Debug]` 诊断日志。
- 入口 `name`/`description` 恢复 `tr()` 延迟引用；`i18n/` 按 neko-guide 同步维护八个 locale 文件（含 0.4.1 描述更新）。
- `plugin.toml` 保留 `[plugin.sdk].supported` 与 `[plugin.i18n]`（`default_locale` + `locales_dir`）。
- 仓库支撑文件保持齐全：`tests/`（含 `test_smoke.py`、捕获/窗口选择测试与 0.4.x 知识检索测试）、`pyproject.toml`、`ruff.toml`、`.vscode/`、`.github/workflows/`。
- 验证：`uv run neko-plugin check neko_geo_companion` 0 错误；插件测试 30 项通过（2 项合成图头用例按设计跳过）。


## 0.5.0 evidence ledger

The round evidence tools now maintain an auditable ledger:
- `record_geo_clue`: records an observation/inference/reference/counterexample, with optional screenshot frame ID and source reference.
- `get_round_evidence`: lists or filters the current round's evidence.
- `revise_geo_evidence`: corrects or withdraws an item while retaining its revision history.

Repeated identical clues are deduplicated and additional frame IDs are attached to the existing item. Withdrawn items remain in the saved session and audit history but are excluded from candidate comparisons. Evidence can only be added during a confirmed `in_round` state.


## 0.5.1 证据关联网络

0.5.1 在 0.5.0 证据账本之上增加按回合保存的关联图：

- `link_geo_evidence`：将两条有效线索关联为相互印证、相互矛盾、推导关系、共享来源、共享截图帧或一般相关。
- `get_geo_evidence_network`：查看当前回合的完整关联图，或以某条证据为中心查看它直接连接的节点与关系。
- `record_geo_clue`：当新证据明确使用相同的 `source_ref` 或截图 `frame_id` 时，自动添加共享来源/共享帧关系。
- `compare_geo_candidates`：保留原始置信度合计，并额外给出依赖修正权重。通过 `derived_from`、`same_source`、`shared_frame` 连接的证据会归为同一依赖组，每组只取最高置信度；没有这些依赖关系的线索仍分别计算。`corroborates` 标签本身不能证明来源独立。

关系是可追溯的推理标注，不是真伪标签。矛盾关系不会自动裁定哪条线索正确。节点和关系都限定在当前回合；新回合会清空当前图，撤回的证据及其关系则保留在审计视图中。


## 0.5.2 工具调用优化

- 保留原有 8 个 LLM Tool 名称与职责，不为批量记录新增独立工具。
- `record_geo_clue` 新增可选 `clues` 数组，一次最多记录 12 条线索；旧的单条参数调用方式继续兼容。
- 快速观察模式用于普通自动截图：优先识别状态与新增事实，不例行读取完整证据网络或比较候选地区。
- 深度推理模式用于首帧、待确认状态变化、结果复盘及手动截图；在必要时检索知识库、检查关系网络和比较候选。
- 同一截图中的多条线索可批量记录；插件内部仍执行去重、来源关联和截图帧关联。
- 工具描述明确提示模型按需调用，避免每张截图都触发完整推理链。

快速/深度模式是提示与调用策略，不是独立模型，也不保证宿主模型严格遵循；实际工具调用次数仍需在 N.E.K.O. 运行日志中观察。
