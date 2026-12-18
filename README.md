# Adaptive Voice & Neural Memory

独立零依赖的**人物肖像与神经网记忆系统**（兼保留 `normal` / `eli5` / `expert` / `adaptive` 四种输出风格切换）：
- **零 MCP、零数据库**：全部本地纯文件存储（默认 `~/.local-assistant/core/`），轻量常驻异步队列守护（`<5ms` 非阻塞入队、3 次失败重试 + 死信全局告警 + 应急目录兜底）。
- **双栏独立 Web 工作台**（打开即启、关闭即停）：左侧**人物肖像与交互式神经网图谱**（总开关、L0/L1/L2 分级、按 Agent ACL 隔离授权、高敏倒计时强警告、深夜健康关怀、V2 独立采集扩展位），右侧**全局记忆中心**（多 Agent 交叉验证不篡改原文、已验证代码错题本、防背锅变更审计账本、队列守护与 Emoji/`[...]` 降级协议）。
- **与 AgentRelay 解耦**：可独立安装，也可作为外装 Skill 挂载到 AgentRelay（安装后自动激活启动菜单「选项 3」独立记忆配置入口，支持停写只读、移除保留读取、或彻底根除）。

```bash
# 安装神经网记忆系统到 Claude Code + Codex（自动注册三事件 Hook 并启动异步队列守护）
python3 install.py --targets claude,codex --memory

# 启动独立双栏 Web 管理控制台（人物肖像图谱 + 全局记忆中心）
python3 install.py --web

# 三档安全停用/卸载
python3 install.py --uninstall-memory pause_write   # 仅关闭写入，保留只读与全部数据
python3 install.py --uninstall-memory remove        # 移除外装 Skill，保留读取权限与数据
python3 install.py --uninstall-memory purge_all     # 彻底根除 Skill、Hook 与本地数据
```

## 一键初始化（支持 macOS / Linux / Windows，脱离 AgentRelay 独立运行）

直接克隆或下载本目录后，运行一行脚本即可完成三端（Codex / Claude Code / Antigravity）安装、共享画像目录初始化、Hook 注册与协议自检：

```bash
# macOS / Linux
./init.sh

# Windows（CMD / PowerShell）
init.bat

# 自定义目标或导入已有画像
python3 install.py --targets codex,claude,antigravity --shared-home ~/.adaptive-voice --init-mode adaptive --import-profile /path/to/default.md --verify

# 跨平台一键体检
python3 install.py --shared-home ~/.adaptive-voice --doctor
```

> 升级绝不覆盖已有画像或软链接；若检测到某宿主已装 AgentRelay 主 Hook，默认自动让位避免重复注入（强行接管加 `--force-hook`）。

也可以手动复制整个目录到宿主的 skills 目录，直接用 CLI 管理风格与三层人物画像：

```bash
python3 /path/to/adaptive-voice/scripts/voice_mode.py show
python3 /path/to/adaptive-voice/scripts/voice_mode.py set adaptive
python3 /path/to/adaptive-voice/scripts/voice_mode.py state set --slot health --value "眼睛有点干" --ttl 3
python3 /path/to/adaptive-voice/scripts/voice_mode.py state show
python3 /path/to/adaptive-voice/scripts/voice_mode.py learn pending
python3 /path/to/adaptive-voice/scripts/voice_mode.py clear
```

独立模式保存在 `voice_mode.json`，画像与实时状态保存在 `profiles/`；通过 `--shared-home ~/.adaptive-voice` 或 `ADAPTIVE_VOICE_HOME` 环境变量可让多宿主共用同一份大脑。

## 随 AgentRelay 安装

Adaptive Voice 在安装清单中**默认勾选，可取消**。它作为内置 skill 安装，不需要手动指定本机源路径，也不会自动下载另一份。

install 向导可以设置默认风格；安装后的本地 Web →「输出风格」可以再次修改。接入后以下入口读写同一份 `voice.mode`：

| 入口 | 用法 |
|---|---|
| install / Web | 选择 normal、eli5、expert 或 adaptive 并保存 |
| 直接告诉 Agent | “用大白话并举例”“专业点”“恢复正常输出” |
| 斜杠命令 | `/adaptive-voice eli5` |
| skill | 按宿主使用 `@adaptive-voice`、`$adaptive-voice` 或对应调用方式 |
| CLI | `python "$CODEX_HOME/skills/agent-relay/scripts/voice_mode.py" set eli5` |

保存后回读真实配置；Hook 对后续对话生效，宿主可能需要重启或重新加载。安装只复制公开 skill 和空画像模板，不复制 `.git`，不覆盖已有画像。

## 四种模式

- **normal**：不额外调整表达。
- **eli5**：短句、大白话、生活例子，术语当场解释。
- **expert**：准确术语、技术细节、可验证依据。
- **adaptive**：按用户明确同意保存的表达偏好回答，未知维度按 normal，不猜测能力或性格。

普通写作任务（例如“用专业术语写一份接口文档”）不会被当成永久切换。当前消息的明确要求优先。

## 画像与隐私

画像和模式是两件不同的事。`/adaptive-voice learn` 只展示规则，不自动收集或保存信息。只有用户明确提供内容、知道写入位置并同意后，才写 `profiles/default.md` 或明确指定的 `profiles/agents/<agent-id>.md`。

不保存密码、token、密钥或其他认证信息；不根据年龄、性别、职业推断能力或性格。画像是普通本地 Markdown，升级时不被空白模板覆盖。

详见 `SKILL.md`、`references/modes.md` 和 `references/profile-memory.md`。

## 许可

MIT，见 `LICENSE`。
