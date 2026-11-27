# 连接器

当前能力清单见 [PLATFORMS.md](PLATFORMS.md)，网页登录同步见 [WEB_SYNC.md](WEB_SYNC.md)。平台目录明确区分专用格式、实验性同步与通用输入机制。

已实现文件适配：ChatGPT mapping、Claude chat_messages、DeepSeek v3 fragments、Gemini Takeout 可明确识别的活动正文、Open WebUI chat.history.messages / NDJSON、LibreChat 顺序 / children 递归导出、通用 JSON、标准 JSONL、CSV、Markdown、HAR。目录 / ZIP 由注册层处理，ZIP 文本解压总量上限 256 MiB，不使用 extractall。官方 ChatGPT / Claude ZIP 中发现主 conversations.json 时只导入主数据，避免把账号设置当成聊天。

任意其他平台 JSON 可以使用声明式 `--mapping`（示例 `examples/custom-mapping.json`）。没有通用的“全部 JSON 都自动理解”的规则；未知角色应显式提供 role_map，缺少正文报错，不静默丢失记录。缺少角色的旧通用格式会标记 role_inferred，不能用作明确用户成果证据。

Gemini Takeout 是活动日志而非保证完整的会话备份。没有明确正文的事件会报错；缺少回答会以来源范围标记，不能编造恢复。Open WebUI / LibreChat 分支策略为全部导出消息，数量可能高于当前可见分支。

HAR 只解析 ChatGPT / Claude / DeepSeek / 豆包的受支持历史响应，不复制请求 Cookie / Authorization，也不会补齐未捕获会话。其他网页可以通过用户触发的 DOM 捕获扩展导出；选择器需在实际版本核对，当前页加载范围不等于整个账号历史。

新增适配器应保留平台、会话与消息标识、明确角色与时间、声明分支 / 附件 / 缺失记录策略，并加入结构与错误测试。当前各扩展格式主要通过构造样本验证，尚需真实脱敏档案验收。
