# 网页聊天历史同步（实验性）

本功能使用自己的现有登录态只读读取历史。不要把账号密码、Cookie、网页登录 token 或模型 API key 发到聊天或 Issue 中。凭据可直接填入本机页面，或在 CLI 隐藏提示中输入。

## DeepSeek

1. 在浏览器中登录自己的 DeepSeek 网页，打开开发者工具的 Network / 网络面板。
2. 刷新历史列表或打开自己的会话，找到 `chat_session/fetch_page` 或 `chat/history_messages` 请求。
3. 从 Request Headers / 请求标头中复制 `Authorization` 的值。工具接受完整 `Bearer ...` 或 token 本身。
4. 在本地页面选择 DeepSeek，粘贴到网页登录凭据框，点击同步。这里不要填写模型服务的 API key。

适配器读取置顶与普通会话列表，按 `updated_at` 翻页，再读取各会话返回的历史文本。只提取用户 / 助手的正文，不导入思考、工具响应和附件。若服务返回未支持的消息后续分页，会停止并提示用文件导入。

## 豆包

1. 在自己的豆包网页中打开 Network 面板，刷新会话列表或打开会话。
2. 找到 `/im/chain/recent_conv` 或 `/im/chain/single` 请求。
3. 复制该请求完整的 Cookie 标头；不要只复制一个名为 token 的字段。浏览器未显示 Cookie 时可在该请求的 Cookies 面板核对，或使用包含敏感请求头的本机 HAR 手动读取后直接填入本机页面。
4. 从查询参数中按需补充自己的 `device_id`、`web_id`、`tea_uuid` 等字段。设备参数框接受 JSON 对象，不能填写网页 URL。
5. 点击同步，完成后查看同步摘要。若凭据不足或浏览器验证拦截，请使用导出或 HAR 文件，不要反复重试。

会话列表按 `next_conv_version` 向前翻页；消息按 `index_in_conv` 向前翻页。返回的数字字符串会转为对应数值。工具只保留文本块；图片 / 音视频和思考块不参与正文分析。尚不能保证项目、归档或平台不在这些列表中返回的会话被包含。

CLI 使用设备参数：

```bash
export CHAT_ANNUAL_WEB_COOKIE='your-full-cookie'
export MY_DOUBAO_QUERY='{"device_id":"your-device-id","web_id":"your-web-id","tea_uuid":"your-tea-uuid"}'
PYTHONPATH=src python3.12 -m chat_annual sync --provider doubao --query-env MY_DOUBAO_QUERY
```

## 不完整与失败

- 401 / 403 / 业务鉴权错误：登录态可能过期、缺少参数或需要浏览器验证。
- 429：平台限制频率，稍后手动重试。
- 重复页、缺少游标或页数超限：失败并保留原存储，不把部分结果记为全量。
- 列表变化 / 请求过程中新增、删除会话：同步不是平台侧一致性快照，建议结合官方导出核对。
- 本地服务重启：任务显示为中断。重新填写网页登录凭据后继续，会重新读取历史并去重。

成功摘要中的 `pagination_complete=true` 只表示读完了已使用端点确认的分页。`account_complete=false` 表示无法证明账号所有可见 / 归档 / 项目历史均被服务返回；它不是同步失败。

## HAR 离线补充

浏览器 Network 面板通常可保存 HAR。确保文件含 **response content / 响应内容**，并在录制期间实际打开需要的会话、向上加载消息。将 `.har` 导入本地页面或 CLI：

```bash
PYTHONPATH=src python3.12 -m chat_annual import browser-history.har --append
```

HAR 只反映捕获到的页面，不能自动补齐未打开会话。适配器读取受支持的历史响应，不保留请求头、Cookie、设备参数或其他站点记录；原 HAR 文件本身仍可能包含登录凭据，应只保存在自己本机，使用后自行处理。

## 协议依据与验证程度

以下为实现者公开的协议记录和源码，**不是平台官方稳定 API 承诺**：

- [DeepSeek 会话列表协议记录](https://github.com/NIyueeE/ds-free-api/blob/main/ds_core/raw-api-reference.md)
- [DeepSeek 历史读取实现](https://github.com/Fundiman/dskpp/blob/main/api.py)
- [豆包 IM 请求结构](https://github.com/5201213/doubao-free-api/blob/main/im_api.py)
- [豆包消息结构与分页示例](https://github.com/5201213/doubao-free-api/blob/main/exporter.py)
- [豆包近期会话翻页的公开客户端实现](https://greasyfork.org/en/scripts/589622-afterchat-llm-chat-exporter/code)

当前测试覆盖模拟多页、边界重复、凭据错误、取消和失败不落盘；尚无用户账号凭据进行在线验收。遇到接口变化应更新适配器和测试样本，不能仅修改错误提示声称已支持。

## V0.5 ChatGPT、更多平台与通用路径

ChatGPT 新增实验性 access-token 读取适配器，使用固定的 `/backend-api/conversations` GET 列表与 `/backend-api/conversation/{id}` GET 历史，按 items / total 检查分页。不自动获取 token、不使用模型 API key 代替网页登录态；网站验证阻止外部 HTTP 时应停止并使用官方导出、HAR 或本机页面捕获。项目 / 归档 / 隐藏记录仍不能保证完整。

凭据获取时可在自己的浏览器 Network 面板查看现有历史请求的 Authorization 标头，然后直接填入本机页面；不要在聊天、Issue 或仓库中粘贴。

```bash
PYTHONPATH=src python3.12 -m chat_annual sync --provider chatgpt
```

HAR 解析已加入 ChatGPT 消息树和 Claude chat_messages 历史响应。其他平台不共享这些协议；参见 [平台能力目录](PLATFORMS.md)，用官方导出、CSV / JSON 字段映射或用户触发的页面捕获补充。34 个目录入口不代表 34 家站点的专用 API 都已实现。

ChatGPT 网页协议实现参考：[导出实现规格](https://github.com/brianjlacy/export-chatgpt/blob/main/SPECIFICATION.md)。官方推荐数据获取路径仍是[账号数据导出](https://help.openai.com/en/articles/7260999-exporting-your-chatgpt-history-and-data)。

## V0.6 简化账号流程（推荐）

主界面提供“连接账号 → 勾选会话 → 开始分析”。旧版手工找 conversation_id 的操作仅保留在高级同步入口，不再是普通使用路径。

- 已有登录凭据：填写 Cookie / token，项目先读取列表，用户按标题选择，无需手动找会话 ID。
- 官方网页登录：安装 browser 可选组件和 Chromium 后，项目打开独立官方网页。用户正常扫码或验证，项目识别成功的历史列表请求，在确认非访客登录态后保留该浏览器环境，通过该页面的同源请求读取列表和所选消息。不录制账号密码，不保存 storage_state 文件。
- 当前连接方式支持已有同步适配器的平台：豆包、DeepSeek、ChatGPT。其他平台仍使用各自文件 / 捕获路径，不因页面统一而假定已有登录接口。

连接列表读取完成后仅保留标题、ID、时间等必要元数据；正文在用户点击开始分析后由项目读取。所选列表会在服务端校验，无法通过提交未列出的 ID 读取其他会话。正文存入该任务独立快照，不自动混入全局档案。

登录态只保留在内存，两小时后失效；页面仅保留随机连接标识，不存 Cookie / token。登录窗口中的网站自身仍会正常加载页面数据，项目不把正常加载等同于授权分析所有会话。断开会停止该浏览器的后续历史请求，已进入模型分析阶段的任务请单独取消。

可选浏览器启动方式依据 [Playwright 身份验证说明](https://playwright.dev/python/docs/auth)和[隔离浏览器上下文](https://playwright.dev/python/docs/api/class-browsercontext)。当前协议与逻辑已通过构造测试，尚未用真实账号完成浏览器登录到分析的验收。

## V0.6.1 登录窗口过早关闭修复

豆包会给未登录访客设置设备 Cookie，并可能返回空会话列表。现在不再将这种响应视为已登录：除成功的业务响应外，必须有明确的账号会话 Cookie。业务拒绝或访客设备 Cookie 都继续等待用户登录。

登录成功后保持 Chromium 打开，所有列表分页和所选历史请求都在同一个页面的浏览器上下文执行，不切换到 urllib。此路径不把 Cookie 转交 Python HTTP 客户端，不写入浏览器登录态文件；页面请求仅允许固定的历史端点、同源且禁止跳转。关闭窗口或断开连接后，后续历史读取失败并提示重新连接。不要在勾选完成后立即关闭 Chromium，等所选正文读取结束再关闭。

增加了真实 Chromium 的拦截式集成测试：模拟访客空列表 → 登录 Cookie → 列表 → 所选消息，所有请求由测试拦截，不访问真实账号。这验证浏览器生命周期与线程边界，不能代替真实豆包账号验收。

## V0.6.2 登录后历史请求被拒绝

V0.6.1 的浏览器读取路径遗漏了官方请求中的 aid、device_platform 等查询参数，也没有保留网页请求体中的额外字段。现在保留同源成功列表请求的完整查询参数、应用请求头和列表请求体模板；仅在内存中使用，Cookie 等浏览器管理的请求头仍由浏览器自身提供。豆包成功的首屏响应直接用于会话列表，随后根据游标读取后续分页；网站额外的请求体字段在分页时保留。

列表读取失败不再关闭已登录的 Chromium。连接尚可用时，控制页提供“重新读取列表”，复用当前窗口；断开、超时或关闭官网窗口后才需要重新连接。错误展示读取阶段与数字业务状态码，不回显平台原始错误正文或登录参数。

更新后先在服务终端按 Control+C 并重启原命令，再刷新 Safari，确认显示“服务版本 0.6.2”。仅刷新页面会读到新的 HTML / JS，但 Python 仍可能运行旧后端；新版页面会检测这种情况并提示重启服务。

回归测试要求浏览器请求保留完整查询参数、自定义请求头、额外请求体字段，并覆盖首屏复用、两页列表、正文失败后继续读取，以及列表失败后复用登录重试。测试拦截所有网站请求，不能替代真实账号验收。

## V0.6.3 豆包 IM 请求编码修复

2026-11-29 在独立、未登录的豆包官网 Chromium 页面复现：相同的列表 URL 与 JSON 请求体，使用 `Content-Type: application/json` 时返回 `status_code: 712012002`、`status_desc: 不支持编码类型`；改为 `application/json; encoding=utf-8` 后返回 `status_code: 0`。官网当时的[公开主脚本](https://lf-flow-web-cdn.doubao.com/obj/flow-doubao/doubao/chat/static/js/chat.ee5433a1bd.js)中，IM gateway 客户端也明确设置此请求头。这里的 `encoding` 参数不能用常见的 `charset` 参数替代。

浏览器历史传输和手工凭据 HTTP 传输统一使用该编码声明，同时覆盖列表与正文接口。遇到已确认的 `712012002` 时，提示请求编码问题，不再归因于登录凭据或验证码。严格模拟网关的回归测试会在遗漏编码声明时拒绝请求；更新前已复现失败，更新后应通过。

重启服务后页面应显示“服务版本 0.6.3”。以上实测只使用官网访客列表，没有使用真实账号，也不代表已完成全部账号历史分页和正文读取的验收。
