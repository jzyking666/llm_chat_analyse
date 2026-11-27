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
