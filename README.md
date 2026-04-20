# Log Alert System

一个中小型 Python 项目，用于对应用日志或服务器日志做增量读取、分析、日报生成与告警。

## 功能

- 关键词检索
- 错误级别统计
- 高频异常聚合
- Markdown 日报生成
- 达到阈值时通过邮件或 Webhook 告警

## 目录结构

```text
log-alert-system/
├── app/
├── config/
├── data/
├── tests/
├── requirements.txt
└── README.md
```

## 快速开始

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m app.main
```

## 日志格式

优先支持如下格式：

```text
2026-04-20 10:30:45 [ERROR] api.service - ValueError: invalid user id 123
2026-04-20T10:30:45 INFO worker - task completed
```

如果格式不标准，系统也会尝试自动推断级别。

## 配置

- [config/app.yaml](/F:/CodeUsePython/log-alert-system/config/app.yaml)
- [config/rules.yaml](/F:/CodeUsePython/log-alert-system/config/rules.yaml)

你可以在 `app.yaml` 中配置日志目录、关键词、SMTP、Webhook。
你可以在 `rules.yaml` 中定义阈值规则。

## 运行结果

- 增量读取 `data/logs/` 中的日志文件
- 将读取偏移保存到 `data/read_offsets.json`
- 在 `data/reports/` 下生成日报
- 规则命中后发送告警；未配置 SMTP 时默认打印到控制台
