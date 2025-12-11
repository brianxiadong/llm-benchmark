#!/usr/bin/env python3
"""
简化版并发 TPS 测试脚本
测试 localhost:30000 的 token 生成效率
从1并发逐渐增加并发数进行测试
"""

import requests
import time
import json
import threading
from typing import List, Dict
from datetime import datetime
import statistics


class ConcurrentTester:
    def __init__(self, url: str = "http://localhost:30000/v1/chat/completions", 
                 model: str = None, max_tokens: int = 100):
        """
        初始化测试器
        
        Args:
            url: API 端点地址
            model: 模型名称（如果为 None，会自动获取）
            max_tokens: 最大生成 token 数
        """
        self.url = url
        self.model = model
        self.max_tokens = max_tokens
        self.results_lock = threading.Lock()
        
    def get_available_models(self) -> List[str]:
        """获取可用的模型列表"""
        try:
            models_url = self.url.replace("/v1/chat/completions", "/v1/models")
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
    
    def send_request(self, prompt: str) -> Dict:
        """
        发送单个请求
        
        Args:
            prompt: 输入提示词
        
        Returns:
            包含响应时间和 token 信息的字典
        """
        headers = {"Content-Type": "application/json"}
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": self.max_tokens,
            "temperature": 0.7
        }
        
        start_time = time.time()
        try:
            response = requests.post(
                self.url,
                headers=headers,
                json=payload,
                timeout=300
            )
            end_time = time.time()
            response.raise_for_status()
            response_data = response.json()
            
            # 提取 token 信息
            usage = response_data.get("usage", {})
            prompt_tokens = usage.get("prompt_tokens", 0)
            completion_tokens = usage.get("completion_tokens", 0)
            total_tokens = usage.get("total_tokens", 0)
            
            return {
                "success": True,
                "response_time": end_time - start_time,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
                "error": None
            }
        except Exception as e:
            end_time = time.time()
            error_msg = str(e)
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
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "error": error_msg
            }
    
    def worker(self, prompt: str, results: List[Dict]):
        """工作线程函数"""
        result = self.send_request(prompt)
        with self.results_lock:
            results.append(result)
    
    def test_concurrent(self, concurrency: int, num_requests: int, 
                       prompt: str = "你好，请介绍一下你自己。") -> Dict:
        """
        测试指定并发数下的性能
        
        Args:
            concurrency: 并发数
            num_requests: 总请求数
            prompt: 测试提示词
        
        Returns:
            测试结果统计
        """
        results = []
        threads = []
        
        # 确保总请求数是并发数的倍数
        requests_per_thread = num_requests // concurrency
        actual_requests = requests_per_thread * concurrency
        
        print(f"  并发数: {concurrency}, 总请求数: {actual_requests} (每个线程 {requests_per_thread} 个请求)")
        
        start_time = time.time()
        
        # 创建并启动线程
        for i in range(concurrency):
            thread = threading.Thread(
                target=lambda: [self.worker(prompt, results) for _ in range(requests_per_thread)]
            )
            threads.append(thread)
            thread.start()
        
        # 等待所有线程完成
        for thread in threads:
            thread.join()
        
        end_time = time.time()
        total_time = end_time - start_time
        
        # 统计结果
        successful_requests = [r for r in results if r["success"]]
        failed_requests = [r for r in results if not r["success"]]
        
        if successful_requests:
            response_times = [r["response_time"] for r in successful_requests]
            avg_response_time = statistics.mean(response_times)
            min_response_time = min(response_times)
            max_response_time = max(response_times)
            median_response_time = statistics.median(response_times)
            
            # 计算 TPS (每秒事务数)
            tps = len(successful_requests) / total_time if total_time > 0 else 0
            
            # 计算吞吐量 (tokens per second)
            total_completion_tokens = sum(r.get("completion_tokens", 0) for r in successful_requests)
            total_all_tokens = sum(r.get("total_tokens", 0) for r in successful_requests)
            tokens_per_second = total_completion_tokens / total_time if total_time > 0 else 0
            total_tokens_per_second = total_all_tokens / total_time if total_time > 0 else 0
        else:
            avg_response_time = 0
            min_response_time = 0
            max_response_time = 0
            median_response_time = 0
            tps = 0
            tokens_per_second = 0
            total_tokens_per_second = 0
            total_completion_tokens = 0
            total_all_tokens = 0
        
        return {
            "concurrency": concurrency,
            "total_requests": actual_requests,
            "successful_requests": len(successful_requests),
            "failed_requests": len(failed_requests),
            "total_time": total_time,
            "avg_response_time": avg_response_time,
            "min_response_time": min_response_time,
            "max_response_time": max_response_time,
            "median_response_time": median_response_time,
            "tps": tps,
            "tokens_per_second": tokens_per_second,
            "total_tokens_per_second": total_tokens_per_second,
            "total_completion_tokens": total_completion_tokens,
            "total_all_tokens": total_all_tokens
        }
    
    def run_tests(self, max_concurrency: int = 10, requests_per_level: int = 10,
                  prompt: str = "你好，请介绍一下你自己。", 
                  start_concurrency: int = 1, step: int = 1):
        """
        从1并发逐渐增加并发数进行测试
        
        Args:
            max_concurrency: 最大并发数
            requests_per_level: 每个并发级别的请求数
            prompt: 测试提示词
            start_concurrency: 起始并发数（默认1）
            step: 并发数递增步长（默认1）
        """
        print("=" * 70)
        print("并发 TPS 测试")
        print("=" * 70)
        print(f"API 地址: {self.url}")
        print(f"模型: {self.model}")
        print(f"最大 tokens: {self.max_tokens}")
        print(f"提示词: {prompt}")
        print(f"测试范围: {start_concurrency} - {max_concurrency} 并发 (步长: {step})")
        print(f"每个并发级别请求数: {requests_per_level}")
        print("=" * 70)
        print()
        
        all_results = []
        
        # 从1并发开始，逐渐增加
        for concurrency in range(start_concurrency, max_concurrency + 1, step):
            print(f"\n[测试 {concurrency} 并发]")
            result = self.test_concurrent(concurrency, requests_per_level, prompt)
            all_results.append(result)
            
            # 打印结果
            print(f"  ✓ 成功: {result['successful_requests']}/{result['total_requests']}")
            if result['failed_requests'] > 0:
                print(f"  ✗ 失败: {result['failed_requests']}")
            print(f"  总耗时: {result['total_time']:.2f}s")
            print(f"  平均响应时间: {result['avg_response_time']:.2f}s")
            print(f"  响应时间范围: {result['min_response_time']:.2f}s - {result['max_response_time']:.2f}s")
            print(f"  TPS: {result['tps']:.2f} transactions/sec")
            print(f"  Tokens/秒 (completion): {result['tokens_per_second']:.2f} tokens/sec")
            print(f"  Tokens/秒 (total): {result['total_tokens_per_second']:.2f} tokens/sec")
            
            # 短暂休息，避免服务器压力过大
            if concurrency < max_concurrency:
                time.sleep(1)
        
        # 打印汇总对比
        print("\n" + "=" * 70)
        print("汇总对比")
        print("=" * 70)
        print(f"{'并发数':<8} {'TPS':<12} {'Tokens/秒':<15} {'平均响应时间':<15} {'成功率':<10}")
        print("-" * 70)
        
        for result in all_results:
            success_rate = (result['successful_requests'] / result['total_requests'] * 100) if result['total_requests'] > 0 else 0
            print(f"{result['concurrency']:<8} "
                  f"{result['tps']:<12.2f} "
                  f"{result['tokens_per_second']:<15.2f} "
                  f"{result['avg_response_time']:<15.2f} "
                  f"{success_rate:<10.1f}%")
        
        print("=" * 70)
        
        return all_results


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description="并发 TPS 测试脚本 (简化版)")
    parser.add_argument(
        "--url",
        type=str,
        default="http://localhost:30000/v1/chat/completions",
        help="API 端点地址 (默认: http://localhost:30000/v1/chat/completions)"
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
        "-p", "--prompt",
        type=str,
        default="你好，请介绍一下你自己。",
        help="测试提示词 (默认: '你好，请介绍一下你自己。')"
    )
    parser.add_argument(
        "--max-concurrency",
        type=int,
        default=10,
        help="最大并发数 (默认: 10)"
    )
    parser.add_argument(
        "--requests-per-level",
        type=int,
        default=10,
        help="每个并发级别的请求数 (默认: 10)"
    )
    parser.add_argument(
        "--start-concurrency",
        type=int,
        default=1,
        help="起始并发数 (默认: 1)"
    )
    parser.add_argument(
        "--step",
        type=int,
        default=1,
        help="并发数递增步长 (默认: 1)"
    )
    
    args = parser.parse_args()
    
    # 创建测试器
    tester = ConcurrentTester(args.url, args.model, args.max_tokens)
    
    # 如果没有指定模型，尝试自动获取
    if tester.model is None:
        print("正在获取可用模型列表...")
        models = tester.get_available_models()
        if models:
            tester.model = models[0]
            print(f"自动选择模型: {tester.model}")
            if len(models) > 1:
                print(f"可用模型列表: {', '.join(models)}")
        else:
            print("错误: 无法获取模型列表，请使用 -m 参数指定模型名称")
            return
    
    # 运行测试
    tester.run_tests(
        max_concurrency=args.max_concurrency,
        requests_per_level=args.requests_per_level,
        prompt=args.prompt,
        start_concurrency=args.start_concurrency,
        step=args.step
    )


if __name__ == "__main__":
    main()



