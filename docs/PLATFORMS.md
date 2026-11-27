# 平台接入能力

这是一份已实现能力清单，不是所有网站均能用一个 token 全量同步的承诺。未列出的平台可使用通用 JSON / CSV / Markdown、声明式字段映射，或用户触发的 DOM 捕获。新的平台可以加入目录与适配器，而不修改分析引擎。

“页面捕获”只提供机制与选择器起点，需要在实际网页版本核对；不是经过账号实测的原生历史接口。凭据同步目前均为实验性非官方网页协议。

| 平台 | 原生格式 | 凭据同步 | 通用导入 / 页面捕获 |
| --- | --- | --- | --- |
| ChatGPT | chatgpt-export | 实验性 | 可用机制，范围需核对 |
| Claude | claude-export | 未实现 | 可用机制，范围需核对 |
| Gemini / Bard | gemini-takeout | 未实现 | 可用机制，范围需核对 |
| DeepSeek | deepseek-export | 实验性 | 可用机制，范围需核对 |
| 豆包 | 未实现专用格式 | 实验性 | 可用机制，范围需核对 |
| Microsoft Copilot | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| Grok | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| Perplexity | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| Poe | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| Kimi | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| 通义 / Qwen | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| 智谱清言 / GLM | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| 腾讯元宝 | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| 文小言 / 文心一言 | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| 讯飞星火 | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| MiniMax / 海螺 | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| Mistral Le Chat | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| HuggingChat | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| Meta AI | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| NotebookLM | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| You.com | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| Phind | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| Open WebUI | workspace-export | 未实现 | 可用机制，范围需核对 |
| LibreChat | workspace-export | 未实现 | 可用机制，范围需核对 |
| LobeChat | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| Cherry Studio | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| Chatbox | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| SillyTavern | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| Ollama / 本机助手 | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| LM Studio | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| Cursor | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| Cline / Roo Code | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| Codex / 编程代理 | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |
| 其他平台 / 自定义 | 未实现专用格式 | 未实现 | 可用机制，范围需核对 |

## 已实现格式与范围

ChatGPT / Claude：读取导出文本与分支；Gemini：只处理可明确提取正文的 Takeout JSON 变体，缺失回答会标记；Open WebUI：chat.history.messages 消息树、JSON / NDJSON；LibreChat：顺序或 children 递归消息。导入覆盖构造格式测试，仍需真实导出回归。

CSV 要求 role、content，可选 conversation_id、platform、created_at、model。其他 JSON 可以用 --mapping 声明点分隔字段路径与 role_map；不执行脚本、网络请求或猜测交替角色。

浏览器扩展通过 activeTab / scripting 在用户点击后提取当前标签页已加载的角色节点。ChatGPT、Claude、Gemini 提供默认选择器起点；其余平台识别域名后需要核对或填写选择器。没有匹配会报错，不会把整页标成用户消息。

HAR 支持已捕获的 ChatGPT、Claude、DeepSeek、豆包历史响应，不复制请求凭据。其他平台的 HAR 尚需对应响应解析器，可先使用页面捕获或字段映射。

## 依据与导出入口

- [ChatGPT 导出说明](https://help.openai.com/en/articles/7260999-exporting-your-chatgpt-history-and-data)
- [Claude 导出说明](https://support.claude.com/en/articles/9450526-export-your-claude-data)
- [Gemini / Bard 导出说明](https://support.google.com/gemini/answer/16920332)
- [Open WebUI 导出说明](https://docs.openwebui.com/features/chat-conversations/data-controls/import-export/)
- [LibreChat 导出说明](https://www.librechat.ai/docs/features/import_convos)

网页同步协议与限制见 [WEB_SYNC.md](WEB_SYNC.md)；分析质量与评估见 [ANALYSIS_PROTOCOL.md](ANALYSIS_PROTOCOL.md)。
