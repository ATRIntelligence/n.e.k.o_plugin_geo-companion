# Development notes / validation boundary

This archive was generated against the public N.E.K.O. plugin docs currently available online.

Verified public SDK surfaces:
- `NekoPluginBase`, `neko_plugin`, `plugin_entry`, `lifecycle`, `timer_interval`, `llm_tool`, `Ok`, `Err`, `SdkError`
- `self.config.dump()` in lifecycle examples; `self.config.update(...)` is documented for runtime config updates
- `self.data_path(...)`
- `self.push_message(...)` with inline image parts (see correction below)
- Capture Bridge `GET /api/capture/health` and `POST /api/capture/screenshot`

Correction (verified against the local N.E.K.O. source tree): `self.ctx.images.upload(...)` appears in the public docs but does **not** exist in the actual SDK (`plugin/sdk/shared/core/context.py` exposes no `images` namespace). All image paths now use `push_message(parts=[{"type": "image", "data": <bytes>, "mime": ...}])` per `plugin/sdk/shared/core/push_message_schema.py`.

Not verified in this isolated build environment:
- The exact installed SDK version in your local N.E.K.O. checkout.
- Whether the local Electron renderer can resolve a raw Win32 HWND on your current build.
- Browser window-title strings for your installed browser and language.
- End-to-end model response delivery and tool-call registration.

First test on your machine:
1. Run `uv run neko-plugin check neko_geo_companion` from the N.E.K.O. repository root after copying this folder into `plugin/plugins/`.
2. Start the plugin manually; leave automatic capture disabled.
3. Confirm `GET http://127.0.0.1:48911/api/capture/health` returns `available: true`.
4. Focus the Tuxun or GeoGuessr browser window.
5. Invoke `geo_capture_now`.
6. Confirm the character receives the image and responds using the configured vision model.
7. Only then enable `[geo].capture_enabled = true`.

If step 5 returns `source_not_found`, inspect the renderer's capture-source ID format and adjust the native target mapping in `capture/windows.py`; do not guess an Electron source ID.


## 0.2.0 识图增强验证

新增的纯 Python 检查覆盖：
- 中文短查询可匹配较长中文特征词（例如“道路”匹配“道路标线”）。
- 配置知识目录为空时仍能加载插件内置观察分类。
- 识图提示包含游戏/窗口上下文与最近回合线索，并要求输出支持、反对证据。

当前容器未安装 N.E.K.O. SDK，也不是 Windows 桌面环境，因此这里只验证语法、知识检索与提示构造；没有声称完成 Capture Bridge、图片上传或真实多模态模型的端到端测试。


## 0.3.0 智能混合识图验证边界

新增纯 Python 测试覆盖：
- `FrameTracker` 在没有可解码图像/Pillow 的情况下使用摘要哈希退化检测。
- `RoundManager` 对状态切换执行双次确认。
- `UNKNOWN` 不会清空回合线索，也会取消未确认的状态转换，避免反复触发无效确认。
- 从结果页进入下一题时创建新 Round ID 并清空旧题线索。
- 视觉提示词包含四种界面状态、当前状态和“视角变化不等于新题”的约束。

本次本地验证：`python -m compileall` 通过；0.3.0 阶段 8 项 `unittest` 全部通过。

仍未验证：Windows 原生窗口捕获、N.E.K.O. SDK 工具注册与工具回调、多模态模型真实识别三种游戏界面、Pillow 在目标环境的图像差异阈值、Tuxun / GeoGuessr 不同模式的 UI 兼容性。请先在测试环境启用自动捕获，检查状态切换日志，再用于正式游戏。


## 0.4.0 可信知识库检索验证边界

新增纯 Python 测试覆盖：
- 知识记录来源元数据缺失时会被拒绝并写入加载错误报告。
- 中英词项检索、中文二元组部分匹配与字段加权排序。
- 国家筛选同时保留全球线索、排除其他国家的专属线索。
- 已核验记录优先于待复核社区线索；可排除待复核记录并筛选最低证据强度。
- 检索结果包含来源、反例、匹配理由与非概率性质的警告。
- 内置日本「止まれ」「徐行」标志与英国 Highway Code Rule 160 记录可以被国家检索命中。

本次本地测试：`python -m unittest discover -s tests -v`，13 项通过；`python -m py_compile geo_core/knowledge.py` 通过。

当前资料覆盖范围有限（全球方法论/待核验线索 + 日本两条、英国一条官方来源记录），不应描述为完整世界地理知识库。官方页面的许可证/复用条件未明确时，记录只保留链接并对事实进行转述，不复制原图或大段原文。

仍未验证：N.E.K.O. SDK 工具注册与真实模型是否会按 schema 传入新增可选参数；请在你的 N.E.K.O. 开发环境中检查 `search_geo_clues` 工具定义与结果呈现。


## 0.4.1 N.E.K.O. 适配补全验证边界

本节记录对照 N.E.K.O. 源码树与 `.agent` 插件契约完成的适配验证：

- `plugin.sdk.plugin` 公开门面导出逐项核对通过：`NekoPluginBase`、`neko_plugin`、`plugin_entry`、`lifecycle`、`timer_interval`、`llm_tool`、`Ok`/`Err`/`SdkError`、`tr`；`PluginConfig.dump()` 确认为 async；`ctx.update_own_config()` 确认存在。
- `push_message()` v2 parts 契约核对通过：内联图片 part 形状为 `{"type": "image", "data": bytes, "mime": str}`；返回 `PushMessageSubmitted`/`PushMessageRejected`（`submitted`/`reason`）。
- 两处 `ctx.images.upload()` 调用点已移除并改为内联图片 part；捕获适配器加载安全与手动后台窗口捕获路径已恢复。
- `plugin.toml` 校验通过（`version` 满足 `^\d+\.\d+\.\d+.*$`，`[plugin.sdk]`/`[plugin.i18n]` 字段与校验器一致）。
- `uv run neko-plugin check neko_geo_companion`：0 错误、1 条环境性警告（插件目录非独立 git 仓库）。
- 插件测试：`uv run python -m unittest discover -s plugin/plugins/neko_geo_companion/tests`，30 项通过、2 项合成图头用例按设计跳过（含 0.4.x 知识检索 7 项、0.3.0 捕获/窗口选择测试）。

仍未验证（需要真实桌面 N.E.K.O. 运行时）：Electron Renderer 的 HWND → 捕获来源解析、真实多模态模型的图像识别与工具回调、Tuxun / GeoGuessr 各模式 UI 兼容性、`search_geo_clues` 新增可选参数在真实模型调用中的传参表现。


## 0.5.0 verification notes

The evidence manager is implemented as `geo_core/evidence.py` and is wired into the existing `record_geo_clue`, `get_round_evidence`, and `compare_geo_candidates` tools. `revise_geo_evidence` adds correction/withdrawal with retained before/after audit history. Unit tests cover traceability, deduplication, filtering/visibility, revision, and active-round enforcement.


## 0.5.1 verification notes

Added `evidence_relations` as a separate persisted graph beside the existing evidence ledger. Unit tests cover automatic shared-source/shared-frame links, manual edge validation and de-duplication, directional derivation, dependency-adjusted candidate comparison, contradiction/network inspection, withdrawn-edge visibility, and round-boundary cleanup. Relationship edges do not change the existing evidence-node schema.


## 0.5.2 verification notes

- Python compileall: passed.
- Unit tests runnable without the N.E.K.O. host SDK: 44 passed, 2 skipped by their existing synthetic-image test conditions.
- `test_capture_now.py` was not run in this environment because the N.E.K.O. `plugin` SDK package is not installed; this remains a host integration check.
- Existing eight `@llm_tool` declarations are retained. Batch evidence input is added to `record_geo_clue`; no ninth tool was introduced.
- Fast/deep modes are prompt-level orchestration hints. Actual model compliance and call-count reduction must be measured in the user's N.E.K.O. runtime logs.
