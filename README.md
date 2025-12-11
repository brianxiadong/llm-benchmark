# LLM Benchmark - TPS 测试工具

用于测试大模型 TPS (每秒事务数) 的工具，支持 Ollama、vLLM、sglang 等 OpenAI 兼容 API。

## 安装依赖

```bash
pip install -r requirements.txt
```

## 使用方法

### 基本用法

```bash
python test_tps.py
```

默认配置（Ollama）：
- API 地址: `http://172.36.237.245:11434/api/chat`
- 模型: `qwen3:32b`
- 请求数量: 10
- 提示词: "你好，请介绍一下你自己。"
- 最大 tokens: 100

### 自定义参数

```bash
# 指定请求数量
python test_tps.py -n 20

# 自定义提示词
python test_tps.py -p "请用中文解释什么是机器学习"

# 自定义模型名称
python test_tps.py -m qwen3:32b

# 自定义最大 tokens
python test_tps.py -t 200

# 自定义 API 地址（会自动检测 API 类型）
python test_tps.py --url http://172.36.237.245:11434/

# 指定 API 类型
python test_tps.py --url http://172.36.237.245:11434/ --api-type ollama

# 组合使用
python test_tps.py --url http://172.36.237.245:11434/ -n 50 -m qwen3:32b -p "测试提示词" -t 150
```

### 支持的服务类型

#### Ollama

```bash
# 使用 Ollama API
python test_tps.py --url http://172.36.237.245:11434/ --api-type ollama -m qwen3:32b
```

Ollama 会自动使用 `/api/chat` 端点。

#### OpenAI 兼容 API (vLLM、sglang 等)

```bash
# 使用 vLLM (自动获取模型)
python test_tps.py --url http://172.36.237.245:30000/

# 使用 vLLM (指定完整模型路径)
python test_tps.py --url http://172.36.237.245:30000/ -m "/data/modelscope/hub/models/Qwen/Qwen3-32B-AWQ"

# 列出所有可用模型
python test_tps.py --url http://172.36.237.245:30000/ --list-models

# 使用 sglang
python test_tps.py --url http://172.36.237.245:30000/ -m qwen3
```

vLLM 和 sglang 使用 OpenAI 兼容格式，脚本会自动识别端口 30000 并使用 `/v1/chat/completions` 端点。

**注意**: vLLM 的模型名称通常是完整路径（如 `/data/modelscope/hub/models/Qwen/Qwen3-32B-AWQ`），如果不指定模型名称，脚本会自动获取并选择第一个可用模型。

#### 自动检测

脚本会根据 URL 自动检测 API 类型：
- 包含 `/api/chat` 或 `/api/generate` → Ollama
- 包含 `/v1/chat/completions` → OpenAI 兼容
- 端口 11434 → Ollama
- 端口 30000 → OpenAI 兼容 (vLLM/sglang)
- 其他情况 → 默认尝试 OpenAI 兼容格式

## 输出说明

### 控制台输出

脚本会在控制台输出以下统计信息：

- **总请求数**: 发送的请求总数
- **成功/失败请求数**: 成功和失败的请求统计
- **总耗时**: 所有请求的总时间
- **响应时间统计**: 平均、最小、最大、中位数响应时间
- **TPS**: 每秒事务数 (Transactions Per Second)
- **Tokens/秒**: 每秒生成的 token 数量

### CSV 报告

脚本会自动生成两个 CSV 报告文件（保存在 `reports/` 目录下）：

1. **详细报告** (`tps_detail_YYYYMMDD_HHMMSS.csv`): 包含每次请求的详细信息
   - request_id: 请求序号
   - timestamp: 请求时间戳
   - success: 是否成功
   - response_time: 响应时间（秒）
   - prompt_tokens: 输入 token 数
   - completion_tokens: 输出 token 数
   - total_tokens: 总 token 数
   - tokens_per_second: 该请求的 tokens/秒
   - error: 错误信息（如果有）

2. **汇总报告** (`tps_summary_YYYYMMDD_HHMMSS.csv`): 包含整体统计信息
   - 所有性能指标和统计数据

### 控制 CSV 输出

```bash
# 不生成 CSV 报告
python test_tps.py --no-csv

# 指定输出目录
python test_tps.py --output-dir my_reports
```

## 报告可视化

使用 `visualize_reports.py` 可以快速生成可视化图表：

```bash
# 可视化 reports 目录下的所有报告
python visualize_reports.py

# 指定报告目录
python visualize_reports.py --reports-dir reports/32B

# 指定输出目录
python visualize_reports.py --output-dir my_visualizations

# 指定特定文件
python visualize_reports.py --files reports/32B/4卡4090AWQ量化vllm性能.csv reports/32B/2卡4090AWQ量化vllm.csv
```

可视化工具会生成以下内容：

1. **TPS 对比图表** (`tps_comparison.png`): TPS 和 Tokens/秒 对比
2. **响应时间对比图表** (`response_time_comparison.png`): 最小/平均/中位数/最大响应时间对比
3. **综合性能对比图表** (`performance_comparison.png`): 6 个关键指标对比
4. **详细分析图表** (`detailed_analysis.png`): 综合分析和效率对比
5. **汇总对比表格** (`summary_comparison.csv` 和 `summary_comparison.html`): 可读的对比表格

所有图表保存在 `visualizations/` 目录下。

## 注意事项

- **单并发模式**：请求是串行发送的，一个请求完成后才发送下一个
- **超时设置**：每个请求的超时时间设置为 5 分钟
- **网络访问**：确保网络可以访问指定的 API 地址
- **模型名称**：
  - Ollama: 使用 `qwen3:32b` 格式
  - vLLM: 使用完整路径格式（如 `/data/modelscope/hub/models/Qwen/Qwen3-32B-AWQ`），如果不指定会自动获取
  - sglang: 使用 `qwen3` 格式
- **API 类型**：如果不确定，使用 `--api-type auto` 让脚本自动检测
- **列出模型**：使用 `--list-models` 参数查看所有可用模型
