#!/usr/bin/env python3
"""
测试大模型 TPS (每秒事务数)
单并发访问模式
支持 Ollama、vLLM、sglang 等 OpenAI 兼容 API
"""

import requests
import time
import json
import argparse
from typing import List, Dict, Optional
import statistics
import csv
import os
from datetime import datetime


def get_available_models(url: str) -> List[str]:
    """
    获取可用的模型列表
    
    Args:
        url: API 基础地址
    
    Returns:
        模型名称列表
    """
    try:
        # 构建模型列表端点
        if "/v1/" in url:
            models_url = url.replace("/v1/chat/completions", "/v1/models")
        else:
            models_url = url.rstrip("/") + "/v1/models"
        
        response = requests.get(models_url, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        models = []
        if "data" in data:
            for model in data["data"]:
                model_id = model.get("id", "")
                if model_id:
                    models.append(model_id)
        
        return models
    except Exception as e:
        print(f"警告: 无法获取模型列表: {e}")
        return []


def extract_tokens_from_response(response: Dict, api_type: str) -> Dict:
    """
    从响应中提取 token 统计信息
    
    Returns:
        包含 prompt_tokens, completion_tokens, total_tokens 的字典
    """
    if not response:
        return {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    
    if api_type == "ollama":
        # Ollama 格式 - 支持 /api/chat 和 /api/generate
        # /api/chat 返回: prompt_eval_count, eval_count
        # /api/generate 返回: prompt_eval_count, eval_count
        eval_count = response.get("eval_count", 0)
        prompt_eval_count = response.get("prompt_eval_count", 0)
        return {
            "prompt_tokens": prompt_eval_count,
            "completion_tokens": eval_count,
            "total_tokens": eval_count + prompt_eval_count
        }
    else:
        # OpenAI 兼容格式
        if "usage" in response:
            usage = response["usage"]
            return {
                "prompt_tokens": usage.get("prompt_tokens", 0),
                "completion_tokens": usage.get("completion_tokens", 0),
                "total_tokens": usage.get("total_tokens", 0)
            }
    
    return {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}


def send_request(url: str, prompt: str, model: str = "qwen3:32b", max_tokens: int = 100, api_type: str = "auto") -> Dict:
    """
    发送单个请求到服务
    
    Args:
        url: API 端点地址
        prompt: 输入提示词
        model: 模型名称
        max_tokens: 最大生成 token 数
        api_type: API 类型 ("ollama", "openai", "auto")
    
    Returns:
        包含响应时间和响应内容的字典
    """
    headers = {
        "Content-Type": "application/json"
    }
    
    # 自动检测 API 类型
    if api_type == "auto":
        if "/api/chat" in url or "/api/generate" in url:
            api_type = "ollama"
        elif "/v1/chat/completions" in url:
            api_type = "openai"
        else:
            # 默认尝试 OpenAI 兼容格式
            api_type = "openai"
    
    # 根据 API 类型构建不同的 payload
    if api_type == "ollama":
        payload = {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            "stream": False,
            "options": {
                "num_predict": max_tokens,
                "temperature": 0.7
            }
        }
    else:  # OpenAI compatible
        payload = {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            "max_tokens": max_tokens,
            "temperature": 0.7
        }
    
    start_time = time.time()
    try:
        response = requests.post(
            url,
            headers=headers,
            json=payload,
            timeout=300  # 5分钟超时
        )
        end_time = time.time()
        
        response.raise_for_status()
        response_data = response.json()
        
        # 提取 token 信息
        token_info = extract_tokens_from_response(response_data, api_type)
        
        return {
            "success": True,
            "response_time": end_time - start_time,
            "response": response_data,
            "error": None,
            "api_type": api_type,
            "prompt_tokens": token_info["prompt_tokens"],
            "completion_tokens": token_info["completion_tokens"],
            "total_tokens": token_info["total_tokens"],
            "timestamp": datetime.now().isoformat()
        }
    except requests.exceptions.RequestException as e:
        end_time = time.time()
        error_msg = str(e)
        # 尝试提取更详细的错误信息
        try:
            if hasattr(e, 'response') and e.response is not None:
                error_data = e.response.json()
                if "error" in error_data:
                    error_msg = error_data["error"].get("message", error_msg)
        except:
            pass
        
        return {
            "success": False,
            "response_time": end_time - start_time,
            "response": None,
            "error": error_msg,
            "api_type": api_type,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
            "timestamp": datetime.now().isoformat()
        }


def write_csv_report(results: List[Dict], summary: Dict, output_dir: str = "reports") -> tuple:
    """
    生成 CSV 报告
    
    Args:
        results: 所有请求的详细结果
        summary: 汇总统计信息
        output_dir: 输出目录
    
    Returns:
        (详细报告路径, 汇总报告路径)
    """
    # 创建输出目录
    os.makedirs(output_dir, exist_ok=True)
    
    # 生成文件名（带时间戳）
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    detail_file = os.path.join(output_dir, f"tps_detail_{timestamp}.csv")
    summary_file = os.path.join(output_dir, f"tps_summary_{timestamp}.csv")
    
    # 写入详细报告
    with open(detail_file, 'w', newline='', encoding='utf-8') as f:
        fieldnames = [
            'request_id', 'timestamp', 'success', 'response_time', 
            'prompt_tokens', 'completion_tokens', 'total_tokens',
            'tokens_per_second', 'error'
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        
        for i, result in enumerate(results, 1):
            tokens_per_second = 0
            if result["success"] and result["response_time"] > 0:
                tokens_per_second = result["completion_tokens"] / result["response_time"]
            
            writer.writerow({
                'request_id': i,
                'timestamp': result.get("timestamp", ""),
                'success': "Yes" if result["success"] else "No",
                'response_time': f"{result['response_time']:.4f}",
                'prompt_tokens': result.get("prompt_tokens", 0),
                'completion_tokens': result.get("completion_tokens", 0),
                'total_tokens': result.get("total_tokens", 0),
                'tokens_per_second': f"{tokens_per_second:.2f}",
                'error': result.get("error", "")
            })
    
    # 写入汇总报告
    with open(summary_file, 'w', newline='', encoding='utf-8') as f:
        fieldnames = [
            'metric', 'value', 'unit'
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        
        # 写入所有统计信息
        writer.writerow({'metric': 'API 地址', 'value': summary.get('url', ''), 'unit': ''})
        writer.writerow({'metric': '模型名称', 'value': summary.get('model', ''), 'unit': ''})
        writer.writerow({'metric': 'API 类型', 'value': summary.get('api_type', ''), 'unit': ''})
        writer.writerow({'metric': '总请求数', 'value': summary['total_requests'], 'unit': '个'})
        writer.writerow({'metric': '成功请求数', 'value': summary['successful_requests'], 'unit': '个'})
        writer.writerow({'metric': '失败请求数', 'value': summary['failed_requests'], 'unit': '个'})
        writer.writerow({'metric': '总耗时', 'value': f"{summary['total_time']:.4f}", 'unit': '秒'})
        writer.writerow({'metric': '平均响应时间', 'value': f"{summary['avg_response_time']:.4f}", 'unit': '秒'})
        writer.writerow({'metric': '最小响应时间', 'value': f"{summary['min_response_time']:.4f}", 'unit': '秒'})
        writer.writerow({'metric': '最大响应时间', 'value': f"{summary['max_response_time']:.4f}", 'unit': '秒'})
        writer.writerow({'metric': '中位数响应时间', 'value': f"{summary['median_response_time']:.4f}", 'unit': '秒'})
        if summary['std_response_time'] > 0:
            writer.writerow({'metric': '响应时间标准差', 'value': f"{summary['std_response_time']:.4f}", 'unit': '秒'})
        writer.writerow({'metric': 'TPS (每秒事务数)', 'value': f"{summary['tps']:.4f}", 'unit': 'transactions/sec'})
        if summary['tokens_per_second'] > 0:
            writer.writerow({'metric': 'Tokens/秒', 'value': f"{summary['tokens_per_second']:.2f}", 'unit': 'tokens/sec'})
        
        # 计算总 tokens
        total_prompt_tokens = sum(r.get("prompt_tokens", 0) for r in results if r["success"])
        total_completion_tokens = sum(r.get("completion_tokens", 0) for r in results if r["success"])
        total_all_tokens = sum(r.get("total_tokens", 0) for r in results if r["success"])
        
        writer.writerow({'metric': '总 Prompt Tokens', 'value': total_prompt_tokens, 'unit': 'tokens'})
        writer.writerow({'metric': '总 Completion Tokens', 'value': total_completion_tokens, 'unit': 'tokens'})
        writer.writerow({'metric': '总 Tokens', 'value': total_all_tokens, 'unit': 'tokens'})
    
    return detail_file, summary_file


def test_tps(
    url: str,
    num_requests: int = 10,
    prompt: str = "你好，请介绍一下你自己。",
    model: Optional[str] = None,
    max_tokens: int = 100,
    api_type: str = "auto",
    output_csv: bool = True,
    output_dir: str = "reports"
) -> Dict:
    """
    单并发测试 TPS
    
    Args:
        url: API 端点地址
        num_requests: 请求数量
        prompt: 测试提示词
        model: 模型名称（如果为 None，会自动获取第一个可用模型）
        max_tokens: 最大生成 token 数
        api_type: API 类型 ("ollama", "openai", "auto")
        output_csv: 是否生成 CSV 报告
        output_dir: CSV 报告输出目录
    
    Returns:
        测试结果统计
    """
    print(f"开始测试 TPS (单并发)")
    print(f"API 地址: {url}")
    print(f"API 类型: {api_type}")
    
    # 如果没有指定模型，尝试自动获取
    if model is None:
        print("未指定模型，正在获取可用模型列表...")
        models = get_available_models(url)
        if models:
            model = models[0]
            print(f"自动选择模型: {model}")
            if len(models) > 1:
                print(f"可用模型列表: {', '.join(models)}")
        else:
            print("警告: 无法获取模型列表，将使用默认模型名称")
            model = "qwen3"
    
    print(f"模型: {model}")
    print(f"请求数量: {num_requests}")
    print(f"提示词: {prompt}")
    print(f"最大 tokens: {max_tokens}")
    print("-" * 60)
    
    results = []
    total_start_time = time.time()
    
    for i in range(num_requests):
        print(f"发送请求 {i+1}/{num_requests}...", end=" ", flush=True)
        result = send_request(url, prompt, model, max_tokens, api_type)
        results.append(result)
        
        if result["success"]:
            print(f"✓ 响应时间: {result['response_time']:.2f}s")
        else:
            print(f"✗ 错误: {result['error']}")
    
    total_end_time = time.time()
    total_time = total_end_time - total_start_time
    
    # 统计结果
    successful_requests = [r for r in results if r["success"]]
    failed_requests = [r for r in results if not r["success"]]
    
    if successful_requests:
        response_times = [r["response_time"] for r in successful_requests]
        avg_response_time = statistics.mean(response_times)
        min_response_time = min(response_times)
        max_response_time = max(response_times)
        median_response_time = statistics.median(response_times)
        
        if len(response_times) > 1:
            std_response_time = statistics.stdev(response_times)
        else:
            std_response_time = 0
        
        # 计算 TPS (每秒事务数)
        tps = len(successful_requests) / total_time
        
        # 计算吞吐量 (tokens per second)
        total_tokens = sum(r.get("total_tokens", 0) for r in successful_requests)
        tokens_per_second = total_tokens / total_time if total_time > 0 else 0
    else:
        avg_response_time = 0
        min_response_time = 0
        max_response_time = 0
        median_response_time = 0
        std_response_time = 0
        tps = 0
        tokens_per_second = 0
    
    # 打印结果
    print("\n" + "=" * 60)
    print("测试结果统计")
    print("=" * 60)
    print(f"总请求数: {num_requests}")
    print(f"成功请求数: {len(successful_requests)}")
    print(f"失败请求数: {len(failed_requests)}")
    print(f"总耗时: {total_time:.2f}s")
    print(f"\n响应时间统计:")
    print(f"  平均响应时间: {avg_response_time:.2f}s")
    print(f"  最小响应时间: {min_response_time:.2f}s")
    print(f"  最大响应时间: {max_response_time:.2f}s")
    print(f"  中位数响应时间: {median_response_time:.2f}s")
    if std_response_time > 0:
        print(f"  标准差: {std_response_time:.2f}s")
    print(f"\n性能指标:")
    print(f"  TPS (每秒事务数): {tps:.4f}")
    if tokens_per_second > 0:
        print(f"  Tokens/秒: {tokens_per_second:.2f}")
    
    if failed_requests:
        print(f"\n失败请求详情:")
        for i, r in enumerate(failed_requests):
            print(f"  请求 {i+1}: {r['error']}")
    
    summary = {
        "total_requests": num_requests,
        "successful_requests": len(successful_requests),
        "failed_requests": len(failed_requests),
        "total_time": total_time,
        "avg_response_time": avg_response_time,
        "min_response_time": min_response_time,
        "max_response_time": max_response_time,
        "median_response_time": median_response_time,
        "std_response_time": std_response_time,
        "tps": tps,
        "tokens_per_second": tokens_per_second,
        "url": url,
        "model": model,
        "api_type": api_type,
        "prompt": prompt,
        "max_tokens": max_tokens
    }
    
    # 生成 CSV 报告
    if output_csv:
        print(f"\n正在生成 CSV 报告...")
        detail_file, summary_file = write_csv_report(results, summary, output_dir)
        print(f"✓ 详细报告已保存: {detail_file}")
        print(f"✓ 汇总报告已保存: {summary_file}")
    
    return summary


def main():
    parser = argparse.ArgumentParser(description="测试大模型 TPS (支持 vLLM、sglang、Ollama 等)")
    parser.add_argument(
        "--url",
        type=str,
        default="http://172.36.237.245:11434",
        help="API 端点地址 (默认: http://172.36.237.245:11434)"
    )
    parser.add_argument(
        "-n", "--num-requests",
        type=int,
        default=10,
        help="请求数量 (默认: 10)"
    )
    parser.add_argument(
        "-p", "--prompt",
        type=str,
        default="你好，请介绍一下你自己。",
        help="测试提示词 (默认: '你好，请介绍一下你自己。')"
    )
    parser.add_argument(
        "-m", "--model",
        type=str,
        default=None,
        help="模型名称 (默认: 自动获取第一个可用模型)"
    )
    parser.add_argument(
        "-t", "--max-tokens",
        type=int,
        default=100,
        help="最大生成 token 数 (默认: 100)"
    )
    parser.add_argument(
        "--api-type",
        type=str,
        choices=["auto", "ollama", "openai"],
        default="auto",
        help="API 类型: auto(自动检测), ollama, openai (默认: auto)"
    )
    parser.add_argument(
        "--list-models",
        action="store_true",
        help="列出所有可用模型并退出"
    )
    parser.add_argument(
        "--no-csv",
        action="store_true",
        help="不生成 CSV 报告"
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="reports",
        help="CSV 报告输出目录 (默认: reports)"
    )
    
    args = parser.parse_args()
    
    # 自动补全 URL
    url = args.url
    api_type = args.api_type
    
    if api_type == "auto":
        # 优先根据端口判断 API 类型
        if ":30000" in url:
            # vLLM/sglang 默认端口，使用 OpenAI 兼容格式
            api_type = "openai"
            if not url.endswith("/v1/chat/completions"):
                # 移除可能存在的 /api/chat 路径
                url = url.rstrip("/").replace("/api/chat", "")
                if url.endswith("/"):
                    url = url + "v1/chat/completions"
                else:
                    url = url + "/v1/chat/completions"
        elif ":11434" in url:
            # Ollama 默认端口
            api_type = "ollama"
            if not url.endswith("/api/chat") and not url.endswith("/api/generate"):
                url = url.rstrip("/").replace("/v1/chat/completions", "")
                if url.endswith("/"):
                    url = url + "api/chat"
                else:
                    url = url + "/api/chat"
        elif "/v1/chat/completions" in url:
            # 明确包含 OpenAI 路径
            api_type = "openai"
        elif "/api/chat" in url or "/api/generate" in url:
            # 明确包含 Ollama 路径
            api_type = "ollama"
        else:
            # 如果 URL 不包含路径，根据常见端口判断
            if url.endswith("/"):
                url = url.rstrip("/")
            # 默认尝试 OpenAI 兼容格式
            api_type = "openai"
            url = url + "/v1/chat/completions"
    elif api_type == "ollama":
        if not url.endswith("/api/chat") and not url.endswith("/api/generate"):
            url = url.rstrip("/").replace("/v1/chat/completions", "")
            if url.endswith("/"):
                url = url + "api/chat"
            else:
                url = url + "/api/chat"
    elif api_type == "openai":
        if not url.endswith("/v1/chat/completions"):
            url = url.rstrip("/").replace("/api/chat", "")
            if url.endswith("/"):
                url = url + "v1/chat/completions"
            else:
                url = url + "/v1/chat/completions"
    
    # 如果只是列出模型
    if args.list_models:
        base_url = url.replace("/v1/chat/completions", "").replace("/api/chat", "")
        models = get_available_models(base_url)
        if models:
            print("可用模型列表:")
            for i, model in enumerate(models, 1):
                print(f"  {i}. {model}")
        else:
            print("无法获取模型列表，请检查 API 地址是否正确")
        return
    
    test_tps(
        url, 
        args.num_requests, 
        args.prompt, 
        args.model, 
        args.max_tokens, 
        api_type,
        output_csv=not args.no_csv,
        output_dir=args.output_dir
    )


if __name__ == "__main__":
    main()

