# Channel Auto-Monitor

常驻渠道监控器：**读取开源中转站的渠道状态，按成功率自动切换 WorkBuddy 接入的 model**（改 `~/.workbuddy/models.json` 的 key/url，备份 + 原子写回）。

> **针对的开源框架**：[Sub2API](https://github.com/Wei-Shaw/sub2api) —— 一站式开源中转服务，把 Claude / OpenAI / Gemini / Grok 订阅统一接入为 OpenAI 兼容 API。本工具通过它的 `/api/v1/keys`（分组与倍率）、`/api/v1/channel-monitors`（渠道可用率）、`/api/v1/usage`（实际调用日志）等接口读状态，再决定路由。

> 本项目是通用的监控 + 路由框架，不含任何真实账号、API key 或站点地址。仓库里只有 `*.example.json` 示例配置。

## 它做什么

每天 08:30 到次日 01:00，每 20 分钟检查一次两站渠道，然后按三路信号自动改 WorkBuddy 的模型路由：

1. **实测失败否决**：`live_test_results.json` 里 `ok=false` 的分组×模型，优先级最高，直接否决当前档
2. **监控成功率**：成功率 < `switch_below`（默认 0.5）升到更高档；≥ `recover_at`（默认 0.9）且非地板档则切回
3. **费率成本**：按监控返回的 `groups[].fee`（单价 × 倍率）在同档内挑最便宜的，图片/视频单价剔除

切档只改 `models.json` 的 `apiKey`/`url`，不自建代理网关、不自己发聊天请求；写回前自动备份。

## 快速开始

```bash
pip install requests
python channel_monitor.py --once        # 单次检测（手动验证）
pythonw channel_monitor.py              # 常驻（计划任务用）
```

计划任务安装：`install_task.ps1`（管理员 PowerShell 运行）。

首次运行需配置（真实文件放 `private/`，脚本优先读取，已 gitignore）：

- `accounts.example.json` → `accounts.json`：站点地址与账号
- `route_config.example.json` → `route_config.json`：档位、倍率、密钥

## 文件说明

| 文件 | 用途 |
|---|---|
| `channel_monitor.py` | 常驻监控入口（窗口 08:30–01:00，20 分钟一轮） |
| `channel_check.py` | 渠道检测：登录、分组读取、成功率判定 |
| `route_router.py` | 自动切换：三路信号决策 + models.json 备份写回 |
| `fetch_group_info.py` | 分组信息抓取 |
| `paths.py` | 配置路径解析（private/ 优先，示例文件兜底） |
| `install_task.ps1` | Windows 计划任务安装/卸载 |

## 隐私

- 真实账号、密钥、使用记录、日志全部在 `private/`（本地，不上传）
- `models.json` 从用户目录 `~/.workbuddy/` 读取，不进仓库
- 公开仓库只有示例代码和占位配置

## License

仅供个人学习与自动化实践使用。
