# ascend-c-910b Skill 使用与配置说明

面向 Ascend 910B（CANN 9.0.0）算子开发、本地审计与 CANNJudge 自动查榜/提交的 Agent Skill。

## 1. 安装方式

将整个 `ascend-c-910b/` 目录复制到你的 Agent Skills 目录中即可（例如项目根目录下的 `.agents/skills/ascend-c-910b/`，或你的 Agent 工具对应的全局 skills 目录）。

> **安全提示**：分享给他人前，请确认目录内**不包含**你自己的 `.env` 文件（仅保留 `.env.example`）。

## 2. 配置自己的 CANNJudge Cookie（首次使用必做）

CLI 通过个人账号 Cookie 访问 `cannjudge.cn`，**每位使用者需要配置自己的账号**：

1. 在本目录（`ascend-c-910b/`）下，将 `.env.example` 复制为 `.env`：
   ```bash
   cp .env.example .env
   ```
2. 浏览器登录 `https://cannjudge.cn`，按 `F12` -> `Network` -> 选中任意请求 -> 在 `Request Headers` 的 `Cookie` 中复制 `cannjudge_auth` 的值。
3. 填入 `ascend-c-910b/.env`：
   ```env
   CANNJUDGE_AUTH=粘贴你的_cannjudge_auth_值
   ```
   - `CANNJUDGE_USER_ID` 与 `CANNJUDGE_NICKNAME` 通常留空即可，脚本会自动从 Cookie 中解析账号身份。
   - `.env` 优先级：`系统环境变量` > `ascend-c-910b/.env` > `工作区根目录/.env`（也可用 `--env-file <path>` 显式指定）。

## 3. 运行前置依赖

- **查榜与提交（`cannjudge_cli.py`）**：仅依赖 **Python 3.10+ 标准库**，无需安装额外三方包。
  - 若环境有 `uv`：`uv run python .agents/skills/ascend-c-910b/scripts/cannjudge_cli.py board`
  - 无 `uv` 直接运行：`python .agents/skills/ascend-c-910b/scripts/cannjudge_cli.py board`
- **本地编译 `.run` / ELF 与 910B1 模拟器审计（`kernel_audit.py`，可选）**：需本机安装 Docker 并拉取镜像：
  ```bash
  docker pull quay.io/ascend/cann:9.0.0-910b-ubuntu22.04-py3.11-devel
  ```
