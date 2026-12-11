# Chat Annual · AI 对话回顾

把一个或多个 AI 平台的聊天档案整理成自己的使用回顾：用量、活跃时间、跨会话的主题和提问习惯，以及可选的大模型深入分析。Python 3.10+，运行时无第三方依赖。

当前版本 **0.13.0**。控制台提供本地分析和 AI 分析，后台任务可以生成独立、离线可翻页的 HTML，也可以下载 Markdown 和 JSON。

## 连接账号、选择会话并开始分析

工作台提供 ChatGPT、DeepSeek、豆包、Kimi、千问、智谱清言、文心、Claude、Gemini 和 Grok 的连接入口。Kimi 和千问直接点击「连接账号」，在打开的 Chromium 中登录，展开官网侧栏后勾选想读的会话。需要更多记录时先在侧栏向下滚动，再点「重新读取列表」。macOS 上的 Gemini 和 ChatGPT 默认在日常 Safari 的专用窗口登录。

### 在 Mac 上用 Google 登录 ChatGPT 或 Gemini

1. 重启原来的本地服务，刷新工作台，确认显示 **服务版本 0.13.0**。选择 ChatGPT 或 Gemini，点「连接账号」。
2. 新 Safari 窗口使用日常浏览器的登录环境。若官网提示登录，像平常一样完成 Google 验证。看到官网历史侧栏后，回到工作台点「读取会话列表」。
3. 首次读取如提示权限，在 **Safari → 设置 → 高级** 打开网页开发者功能，再到 **开发者** 设置允许来自 Apple 事件的 JavaScript。macOS 如询问是否允许启动服务的应用控制 Safari，根据系统提示授权，再点「重新读取列表」。[Apple 开发者设置说明](https://developer.apple.com/documentation/safari-developer-tools/developer-settings)
4. 勾选会话，选本地或 AI 分析并生成报告。读取期间，请在专用窗口保留聊天标签页。Safari 官网窗口方式无需安装 Playwright。断开后该窗口仍由你管理。

DeepSeek、豆包和 ChatGPT 延用各自的历史连接器。Kimi、千问、Claude 与 Grok 的 Chromium 连接可使用官网窗口自行加载的历史响应，也可读取页面里的明确问答。其他网页连接依赖已加载的历史条目和消息角色。列表可能不含更早分页，附件及缺少角色的正文可能无法读取。ChatGPT 和 Gemini 在 macOS 上额外保留 Safari 供 Google 登录使用。

智谱显示「滑动验证页面」时，工作台会暂停等候。在官网按提示刷新、手动完成验证，再点「重新读取列表」。Mac 上也可在提示旁点「用 Safari 手动登录智谱清言」。Google 拒绝 Chromium 时，可使用平台下方的文件导入入口，选择 ChatGPT 的导出 ZIP 或 Google Takeout 中 Gemini 的活动 JSON。

网页读取会逐段保存。遇到登录失效时，重新连接原账号，在任务列表点「准备继续」可复用已读正文。如果个别会话无法辨认，报告列出成功数、遗漏的标题和原因。只辨认出用户提问的会话会标注助手回复缺失。点「勾选未读会话」可以单独再试。已成功生成过的报告可在「导出与证据」里点「用同一批对话重新生成本地版」，直接使用原快照，无需再次登录或支付模型费用。

### Chromium 连接

安装可选的浏览器组件后，可在支持的平台使用 Chromium。Google 可能拒绝自动控制的浏览器；Mac 上的 ChatGPT 和 Gemini 用户可选择 Safari 方式，其他系统可在日常浏览器登录 ChatGPT 并导入官方导出。ChatGPT、豆包、DeepSeek 也保留已有凭据方式。各站点的真实账号、地区、组织设置与登录兼容性仍需实际验收。

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -e ".[browser]"
.venv/bin/python -m playwright install chromium
.venv/bin/python -m chat_annual serve
```

0.6.3 修复豆包历史接口的编码声明：`712012002` 已在官网访客环境确认表示“不支持编码类型”，与账号登录失败不同。浏览器和手工凭据路径均改用官网要求的 `application/json; encoding=utf-8`。

连接默认在内存中保留两小时，断开或重启服务后需重连。用户勾选后才开始读取正文，网页自身在官方登录窗口中的正常加载不受此约束。任务快照用于续跑和原文核对，不自动合并到全局档案。断开浏览器连接会停止后续历史读取；已经进入模型分析的任务需在任务列表单独取消。

文件导入和高级同步移入折叠的备用入口；没有模型 key 时选本地统计，有 key 时可选 AI 分析。

## 启动中文页面

```bash
# macOS 上系统 python3 可能只有 3.9，请选择 Python 3.10 或更新版本
PYTHONPATH=src python3.12 -m chat_annual serve
```

打开 http://127.0.0.1:8765 。选择文件、导入，随后选择分析模式即可预览和下载报告。页面仅监听本机，没有 CDN、遥测或外部字体。上传会把正文保存到 `.chat-annual/messages.jsonl`；页面导入默认合并去重。API key 仅在分析请求中使用，不写入档案或浏览器存储。

安装后也可直接运行：

```bash
python3.12 -m pip install -e .
chat-annual serve
```

## 多平台接入

当前能力目录覆盖 34 个平台 / 客户端入口，包括 ChatGPT、Claude、Gemini、Copilot、Grok、Perplexity、Poe、Kimi、Qwen、GLM、元宝、文心、星火、MiniMax、Mistral、本机客户端及编程助手。**目录覆盖不等于所有平台都有专用凭据同步**；页面会明确显示原生格式、实验性同步与通用路径，完整表见 [平台能力](docs/PLATFORMS.md)。

```bash
PYTHONPATH=src python3.12 -m chat_annual platforms
PYTHONPATH=src python3.12 -m chat_annual capture-extension
# 解压 .chat-annual/chat-annual-capture.zip，在 Chrome / Edge 扩展开发者模式加载
```

浏览器扩展只在用户点击后读取当前页已加载的消息，需核对角色选择器和正文；不读取 Cookie、不访问模型、不自动补齐整个账号历史。也可以在页面下载扩展。

其他已整理 JSON 可显式映射字段，无需等专用连接器：

```bash
PYTHONPATH=src python3.12 -m chat_annual import your-archive.json --mapping examples/custom-mapping.json --append
```

映射支持会话 / 消息数组、点分隔字段路径、角色别名、时间及模型字段，不执行代码。未知角色会报错；缺少角色而按用户内容导入的旧格式会标记，不能直接用于认定用户成果。

## 文件支持

| 格式 | 支持范围 |
| --- | --- |
| ChatGPT 导出 JSON | 按 mapping 结构识别，不依赖文件名；包含全部消息分支 |
| Claude 导出 JSON | `chat_messages`、`sender`、文本内容块 |
| DeepSeek v3 会话 JSON / ZIP | `chat_sessions/*.json`、`fragments`；全部分支的 REQUEST / RESPONSE 文本 |
| Gemini Takeout JSON | 明确的 Request / Response 字段或 Prompted 标题及 safeHtmlItem；缺少回答时标记 |
| Open WebUI / LibreChat | chat.history.messages 消息树、NDJSON 或顺序 / 递归消息导出 |
| CSV | role、content 必填，支持平台、会话、时间、模型列 |
| 通用 JSON | conversations / chats / threads、单会话 messages、消息数组 |
| JSONL | 本项目标准化消息存储，可再次导入 |
| Markdown / TXT | User / Assistant 或 用户 / 助手等角色前缀；无角色时作为一条用户消息 |
| 浏览器 HAR | 从已捕获的 ChatGPT / Claude / DeepSeek / 豆包历史响应提取文本，不保存请求头或 Cookie |
| ZIP / 目录 | 批量读取上述文件；ZIP 中仅导入支持的文本文件，不提取任意路径 |

DeepSeek 适配以[官方 chat-demo 历史格式](https://github.com/deepseek-ai/chat-demo/blob/main/src/services/chat/history/README.md)为依据，只支持已公布的 v3 结构；图片、工具输出和思考过程不参与正文分析。豆包等平台已整理的文本可以使用通用 JSON 或 Markdown；专用导出格式仍待真实脱敏样本验证。

ZIP 支持的文本成员解压总量上限 256 MiB。页面单次请求上限 64 MiB（文件编码前总量约 46 MiB），更大的档案使用 CLI。导入错误时不会覆盖现有存储。去重依赖平台、会话、消息标识及正文；同一档案重复导入可去重，不保证不同工具重排或改写过的档案能准确匹配。

## 命令行

```bash
export PYTHONPATH=src
python3.12 -m chat_annual connectors
python3.12 -m chat_annual import examples/sample_conversations.json
python3.12 -m chat_annual import first.json second.zip --append
python3.12 -m chat_annual import doubao.md --platform doubao --append
python3.12 -m chat_annual report --output annual-report.html
python3.12 -m chat_annual report --year 2026 --format markdown --output annual-report.md
python3.12 -m chat_annual report --format json --output annual-report.json
```

CLI `import` 默认替换指定存储；`--append` 合并已有消息。页面始终合并。不同平台的相同会话 ID 分开统计。

Windows PowerShell 设置模块路径：`$env:PYTHONPATH="src"`，其余命令使用已安装的 Python 3.10+。

## 分析方式

| 网页选项 | 命令行 | 处理方式 |
| --- | --- | --- |
| 本地分析 | `chat-annual report` | 在本机从所选记录计算统计、识别改稿与选择、摘取原话 |
| AI 分析 | `chat-annual report --ai` | 本地统计所有所选消息，只向模型发送脱敏的用户节选，最多一次请求 |

点击任务旁的 **查看报告** 进入独立 HTML。左右方向键、章节菜单和手机横滑都可翻页，下载的 HTML 离线可读。已有任务可直接在新阅读器打开；重新生成可获得新增的改稿、选择与原声采样分析。可直接打开[本地翻页示例](examples/local_recap_demo.html)与[AI 翻页示例（模拟响应）](examples/model_recap_demo.html)。

无 API key 时也能得到本地规则主题、月度主题线索、TF-IDF 相似会话分组、各平台使用对比、长提示词 / 代码 / 列表使用习惯和连续活跃记录。相似分组使用每会话前 8000 字符的用户消息，不是语义模型；它不影响全量消息统计。关键词分类可重叠，并不等同于语义聚类；不会将助手建议自动认定为用户已经完成的成就。

支持 OpenAI 兼容 `/chat/completions`、Claude 原生 `/messages`、Gemini 原生 `generateContent`。通过 `--llm-api-format openai|anthropic|gemini` 或 `CHAT_ANNUAL_API_FORMAT` 选择；Base URL 填到版本路径，例如 Claude `https://api.anthropic.com/v1`，Gemini `https://generativelanguage.googleapis.com/v1beta`。模型名按服务商配置填写，不自动推断。原生接口的输出限制可用 `--llm-max-output-tokens` 调整；Claude 版本和 workspace 可用 `CHAT_ANNUAL_API_VERSION`、`CHAT_ANNUAL_WORKSPACE_ID` 配置。

配置 OpenAI 兼容服务：

```bash
export CHAT_ANNUAL_API_KEY='your-api-key'
export CHAT_ANNUAL_BASE_URL='https://your-provider.example/v1'
export CHAT_ANNUAL_MODEL='your-model-name'
python3.12 -m chat_annual report --ai
```

模型名称和 Base URL 请以服务商当前配置为准。支持 HTTPS 远程服务，也支持 `http://127.0.0.1:端口/v1` / `http://localhost:端口/v1` 的本机兼容服务；本机模型无需 key。CLI 默认模型文字为中文，可用 `--language en` 切换；本地说明、页面和报告主要栏目为中文。

可以先运行 `chat-annual report --ai --dry-run` 预估调用上限。输入说明和节选总共最多 12,000 字符，可用 `--llm-max-chars` 调低。输出最多 2,400 token，可用 `--llm-max-output-tokens` 调低，`--checkpoint-dir` 指定成功响应的缓存位置。旧命令和旧任务沿用创建时的正文发送范围。

## 证据研判与质量评估

希望获得更深入、可追溯的回顾时，页面选择“AI 分析”，或使用：

```bash
PYTHONPATH=src python3.12 -m chat_annual report --ai \
  --format json --output annual-report.json
```

新建 AI 分析按会话分配节选空间，优先考虑有判断、修正或结果的用户原话。跨会话主线需要两段不同对话的引文，时间变化需要不同日期。读者可以展开依据，查看其他可能的解释和下一步如何检验。报告列出实际请求数与服务商返回的输入、输出 token。相同材料、模型和生成参数可在本机复用成功解读；工作台缓存保存在 `jobs/ai-cache/`，可能含有敏感节选。通过 DeepSeek 官方 OpenAI 格式接口生成新报告时，项目使用非思考模式，将输出额度留给报告正文。[DeepSeek 思考模式说明](https://api-docs.deepseek.com/zh-cn/guides/thinking_mode/)

旧版七维任务继续使用原算法和原预算。

**目前没有证据证明质量已超过专业分析师。** 本版本把质量目标转化为可检查协议，并提供来源复验、人工标注样本和盲评标准；引文存在、模型复核通过、单元测试通过均不能代替真实语义质量评估。方法、选择限制与评估步骤见 [分析协议](docs/ANALYSIS_PROTOCOL.md)。

## 从网页登录状态同步

页面的“汇集对话 → 从网页登录状态同步”可选择 ChatGPT、DeepSeek 或豆包。填写网页登录 token / 完整 Cookie，豆包按需补充设备查询参数，点击同步。完成后查看任务里的同步摘要，再生成回顾。凭据只在当前任务内存中使用，不存入档案、任务参数或浏览器存储。

```bash
# 建议通过终端的隐藏输入填写；无需把凭据写入命令行参数
PYTHONPATH=src python3.12 -m chat_annual sync --provider deepseek
PYTHONPATH=src python3.12 -m chat_annual sync --provider doubao

# 自动化时使用环境变量；不要把真实凭据提交到仓库
export CHAT_ANNUAL_WEB_TOKEN='your-website-login-token'
python3.12 -m chat_annual sync --provider deepseek

# 仅同步指定会话，可多次指定；此时不能代表整个账号
python3.12 -m chat_annual sync --provider deepseek --conversation-id your-session-id
```

豆包默认读取 `CHAT_ANNUAL_WEB_COOKIE`；可以用 `--credential-env YOUR_ENV_NAME` 指定其他变量。设备参数可放在自定义环境变量的 JSON 对象中，通过 `--query-env YOUR_QUERY_ENV` 读取。示例与获取位置见 [网页登录同步指南](docs/WEB_SYNC.md)。

连接器只访问固定的会话列表与历史读取端点，不提供密码登录、创建、修改或删除远端会话的接口。所有请求完成并验证分页后才合并到本地；超过页数 / 会话上限、重复页或不明分页结束状态会失败。界面如实区分“接口分页已读完”和“账号全部历史”：项目、归档、已删除或平台未返回的内容无法保证包含。**需要完整备份时仍应优先使用平台官方导出交叉核对。**

这两项是实验性非官方网页协议适配，不能承诺你的账号和当前版本一定可用。遇到浏览器验证时停止并提示使用官方导出或 HAR，不尝试绕过验证。同步只将凭据发送给对应平台，聊天内容不会因此发送至分析模型。

## 后台任务与续跑

页面生成和同步都会创建后台任务。任务列表显示进度，支持取消、历史报告查看和失败 / 中断后的继续。刷新页面不会中止服务器中的任务；停止本地服务会中断尚未完成的任务，下次启动可重新填写凭据继续。正在进行的单次 HTTP 请求不能立即撤回，取消会阻止后续请求。

全量分析保存输入快照及成功模型响应，避免存储后来变动时证据索引错位。任务放在存储旁的 `jobs/` 下；CLI 检查点默认放在存储旁的 `checkpoints/` 下。这些文件可能包含正文和敏感摘要，默认未加密。网页 key 和 Cookie 不写入这些文件。同步续跑会重新读取历史，分析续跑会按请求匹配检查点。仅统计 / 抽样模式尚无分批响应检查点，续跑会重新请求一次。

目前同一个服务进程一次运行一个后台任务。重新启动后，运行中的任务标记为中断，等待手动继续；不会在无人操作时凭借旧凭据恢复外部请求。续跑分析使用原模型地址和名称，换模型请创建新任务。

## 隐私与统计口径

- 原始正文默认只在本机存储。模型正文发送必须明确启用内容模式。
- 脱敏处理邮箱、URL、明显 key / token / 密码字段和长标识串，可能误删文本，也可能遗漏姓名、地址等敏感内容。
- 本地报告可能包含原始标题、关键词和文件路径；分享前自行检查。
- 带时区的时间转成 UTC；无时区按原值处理。缺少时间的消息计入总量，但年份筛选会排除它们。档案规模的 token 估算按字符数 / 4 计算。新 AI 报告单列服务商返回的实际输入和输出用量；未提供的数值显示为“未返回”。
- 请勿把个人档案、密钥或报告提交到 Git。

## 开发与后续工作

```bash
PYTHONPATH=src python3.12 -m unittest discover -s tests -v
```

后续尚需：真实账号、浏览器选择器与不同网页版本验收、更多导出样本回归、语义聚类与分析质量评估。详见 [路线图](docs/ROADMAP.md)、[连接器说明](docs/CONNECTORS.md)、[隐私说明](docs/PRIVACY.md)。MIT License。

## 0.7.0 本地年度回顾与连接说明

新增带原文索引的代表时刻、提问方式分布、多日回访、跨月主题变化和基于记录的建议，无需模型 key。更新后重启服务并重新生成报告；旧报告不会自动变化。DeepSeek 分页受限时保留可选择的已读列表并标注范围；Google 拒绝自动浏览器登录时提供 Safari 官方导出指引。设计参考、方法和边界见 [年度回顾设计](docs/ANNUAL_REVIEW_DESIGN.md)。

## 年度回顾设计参考

ChatGPT 2025 的实拍把跨对话主题、年度用法和个人图像分别呈现。B 站用户的年报则能把午间常看的 UP 主和入秋后突然密集的兴趣放回具体时间。这个项目借鉴了两种做法：先回答「我怎样使用 AI」，再给出能解释这个判断的跨会话例子和适用范围。报告里的日期、数字和引文均取自本次输入，示例页使用虚构记录。[ChatGPT 2025 逐页实拍](https://www.tonyreviewsthings.com/your-year-with-chatgpt-recap/) · [B 站 2025 年报用户实录](https://www.bilibili.com/video/BV17Sq9BuEc8/)
