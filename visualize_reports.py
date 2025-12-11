#!/usr/bin/env python3
"""
报告可视化工具
自动读取 reports 目录下的 CSV 报告并生成可视化图表
"""

import pandas as pd
import matplotlib.pyplot as plt
import matplotlib
import seaborn as sns
import argparse
import os
import glob
from pathlib import Path
from typing import List, Dict
import json

# 设置中文字体
import platform
import matplotlib.font_manager as fm

def setup_chinese_font():
    """设置中文字体"""
    system = platform.system()
    
    # 获取所有可用字体
    available_fonts = [f.name for f in fm.fontManager.ttflist]
    
    if system == 'Darwin':  # macOS
        # 优先使用的字体列表
        chinese_fonts = ['PingFang SC', 'STHeiti', 'Arial Unicode MS', 'Hiragino Sans GB', 'Heiti SC']
        selected_font = None
        for font in chinese_fonts:
            if font in available_fonts:
                selected_font = font
                break
        
        if selected_font:
            # 强制设置字体
            matplotlib.rcParams['font.sans-serif'] = [selected_font]
            matplotlib.rcParams['font.family'] = 'sans-serif'
            print(f"使用字体: {selected_font}")
        else:
            # 如果找不到，尝试使用 STHeiti（macOS 通常都有）
            matplotlib.rcParams['font.sans-serif'] = ['STHeiti', 'Arial Unicode MS']
            print("使用默认字体: STHeiti")
    elif system == 'Windows':
        matplotlib.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei']
        matplotlib.rcParams['font.family'] = 'sans-serif'
    else:  # Linux
        matplotlib.rcParams['font.sans-serif'] = ['WenQuanYi Micro Hei', 'WenQuanYi Zen Hei']
        matplotlib.rcParams['font.family'] = 'sans-serif'
    
    matplotlib.rcParams['axes.unicode_minus'] = False
    
    # 创建字体属性对象
    if system == 'Darwin':
        font_name = selected_font if selected_font else 'STHeiti'
    elif system == 'Windows':
        font_name = 'SimHei'
    else:
        font_name = 'WenQuanYi Micro Hei'
    
    font_prop = fm.FontProperties(family=font_name)
    
    # 禁用字体警告
    import warnings
    warnings.filterwarnings('ignore', category=UserWarning, module='matplotlib')
    
    return font_prop

# 设置字体并获取字体属性
CHINESE_FONT_PROP = setup_chinese_font()

# 设置图表样式
sns.set_style("whitegrid")
plt.rcParams['figure.figsize'] = (14, 8)


def load_summary_report(csv_path: str) -> Dict:
    """
    加载汇总报告 CSV 文件
    
    Returns:
        包含所有指标的字典
    """
    try:
        df = pd.read_csv(csv_path)
        data = {}
        for _, row in df.iterrows():
            metric = row['metric']
            value = row['value']
            # 尝试转换为数字
            try:
                if isinstance(value, str) and '.' in value:
                    value = float(value)
                else:
                    value = int(value)
            except (ValueError, TypeError):
                pass
            data[metric] = value
        
        # 添加文件名作为标识
        data['_filename'] = os.path.basename(csv_path).replace('.csv', '')
        data['_filepath'] = csv_path
        
        # 提取模型大小信息（从路径中提取，如 14B, 30B, 32B）
        path_parts = Path(csv_path).parts
        model_size = None
        for part in path_parts:
            if 'B' in part and any(c.isdigit() for c in part):
                # 提取类似 14B, 30B, 32B 的模型大小
                import re
                match = re.search(r'(\d+\.?\d*[BM])', part)
                if match:
                    model_size = match.group(1)
                    break
        
        data['_model_size'] = model_size if model_size else 'Unknown'
        
        # 创建显示标签：模型大小 + 配置名称
        if model_size:
            data['_display_label'] = f"{model_size}-{data['_filename']}"
        else:
            data['_display_label'] = data['_filename']
        
        return data
    except Exception as e:
        print(f"警告: 无法加载报告 {csv_path}: {e}")
        return None


def load_detail_report(csv_path: str) -> pd.DataFrame:
    """
    加载详细报告 CSV 文件
    
    Returns:
        DataFrame
    """
    try:
        df = pd.read_csv(csv_path)
        return df
    except Exception as e:
        print(f"警告: 无法加载详细报告 {csv_path}: {e}")
        return None


def find_reports(reports_dir: str = "reports", pattern: str = "*summary*.csv") -> List[str]:
    """
    查找所有汇总报告文件
    
    Args:
        reports_dir: 报告目录
        pattern: 文件匹配模式
    
    Returns:
        报告文件路径列表
    """
    reports = []
    # 查找所有匹配的 CSV 文件
    for csv_file in glob.glob(os.path.join(reports_dir, "**", pattern), recursive=True):
        reports.append(csv_file)
    
    # 如果没有找到 summary，尝试查找所有 CSV（可能是汇总报告）
    if not reports:
        for csv_file in glob.glob(os.path.join(reports_dir, "**", "*.csv"), recursive=True):
            # 检查是否是汇总报告（包含 metric,value,unit 列）
            try:
                df = pd.read_csv(csv_file, nrows=1)
                if 'metric' in df.columns and 'value' in df.columns:
                    reports.append(csv_file)
            except:
                pass
    
    return sorted(reports)


def create_comparison_charts(reports_data: List[Dict], output_dir: str = "visualizations"):
    """
    创建对比图表
    
    Args:
        reports_data: 报告数据列表
        output_dir: 输出目录
    """
    os.makedirs(output_dir, exist_ok=True)
    
    # 提取关键指标（移除TPS，只保留Tokens/s）
    metrics_to_plot = [
        ('Tokens/秒', 'Tokens/sec', 'tokens/sec'),
        ('平均响应时间', 'Avg Response Time', '秒'),
        ('中位数响应时间', 'Median Response Time', '秒'),
        ('最小响应时间', 'Min Response Time', '秒'),
        ('最大响应时间', 'Max Response Time', '秒'),
    ]
    
    # 准备数据 - 使用带模型大小的格式化标签（换行显示）
    labels = [f"{r['_model_size']}\n{r['_filename']}" for r in reports_data]
    
    # 创建多个子图（2行3列布局，但只用到5个）
    fig, axes = plt.subplots(2, 3, figsize=(20, 10))
    axes = axes.flatten()
    # 隐藏最后一个空的子图
    axes[-1].set_visible(False)
    
    for idx, (metric_key, metric_name, unit) in enumerate(metrics_to_plot):
        if idx >= len(axes):
            break
        
        values = []
        for report in reports_data:
            value = report.get(metric_key, 0)
            values.append(value if isinstance(value, (int, float)) else 0)
        
        ax = axes[idx]
        bars = ax.bar(range(len(labels)), values, color=sns.color_palette("husl", len(labels)))
        ax.set_title(f'{metric_name} ({unit})', fontsize=12, fontweight='bold', fontproperties=CHINESE_FONT_PROP)
        ax.set_xticks(range(len(labels)))
        ax.set_xticklabels(labels, rotation=45, ha='right', fontsize=8, fontproperties=CHINESE_FONT_PROP)
        ax.set_ylabel(unit, fontproperties=CHINESE_FONT_PROP)
        ax.grid(True, alpha=0.3)
        
        # 添加数值标签
        for i, (bar, val) in enumerate(zip(bars, values)):
            height = bar.get_height()
            ax.text(bar.get_x() + bar.get_width()/2., height,
                   f'{val:.2f}' if isinstance(val, float) else f'{val}',
                   ha='center', va='bottom', fontsize=7)
    
    plt.tight_layout()
    output_file = os.path.join(output_dir, 'performance_comparison.png')
    plt.savefig(output_file, dpi=300, bbox_inches='tight')
    print(f"✓ 对比图表已保存: {output_file}")
    plt.close()


def create_tokens_comparison(reports_data: List[Dict], output_dir: str = "visualizations"):
    """
    创建 Tokens/秒 对比图表（重点突出）
    
    Args:
        reports_data: 报告数据列表
        output_dir: 输出目录
    """
    os.makedirs(output_dir, exist_ok=True)
    
    # 使用带模型大小的格式化标签（换行显示）
    labels = [f"{r['_model_size']}\n{r['_filename']}" for r in reports_data]
    tokens_per_sec = [r.get('Tokens/秒', 0) for r in reports_data]
    
    fig, ax = plt.subplots(figsize=(14, 6))
    
    # Tokens/秒 对比
    colors = sns.color_palette("viridis", len(labels))
    bars = ax.bar(range(len(labels)), tokens_per_sec, color=colors)
    ax.set_title('Tokens/秒 对比', fontsize=14, fontweight='bold', fontproperties=CHINESE_FONT_PROP)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=45, ha='right', fontsize=9, fontproperties=CHINESE_FONT_PROP)
    ax.set_ylabel('Tokens/sec', fontproperties=CHINESE_FONT_PROP)
    ax.grid(True, alpha=0.3, axis='y')
    
    for i, (bar, val) in enumerate(zip(bars, tokens_per_sec)):
        height = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2., height,
                f'{val:.2f}',
                ha='center', va='bottom', fontsize=9, fontweight='bold')
    
    plt.tight_layout()
    output_file = os.path.join(output_dir, 'tokens_comparison.png')
    plt.savefig(output_file, dpi=300, bbox_inches='tight')
    print(f"✓ Tokens/秒 对比图表已保存: {output_file}")
    plt.close()


def create_response_time_chart(reports_data: List[Dict], output_dir: str = "visualizations"):
    """
    创建响应时间对比图表
    
    Args:
        reports_data: 报告数据列表
        output_dir: 输出目录
    """
    os.makedirs(output_dir, exist_ok=True)
    
    # 使用带模型大小的格式化标签（换行显示）
    labels = [f"{r['_model_size']}\n{r['_filename']}" for r in reports_data]
    avg_times = [r.get('平均响应时间', 0) for r in reports_data]
    min_times = [r.get('最小响应时间', 0) for r in reports_data]
    max_times = [r.get('最大响应时间', 0) for r in reports_data]
    median_times = [r.get('中位数响应时间', 0) for r in reports_data]
    
    x = range(len(labels))
    width = 0.2
    
    fig, ax = plt.subplots(figsize=(16, 8))
    
    ax.bar([i - 1.5*width for i in x], min_times, width, label='最小响应时间', color='#2ecc71')
    ax.bar([i - 0.5*width for i in x], avg_times, width, label='平均响应时间', color='#3498db')
    ax.bar([i + 0.5*width for i in x], median_times, width, label='中位数响应时间', color='#9b59b6')
    ax.bar([i + 1.5*width for i in x], max_times, width, label='最大响应时间', color='#e74c3c')
    
    ax.set_title('响应时间对比', fontsize=14, fontweight='bold', fontproperties=CHINESE_FONT_PROP)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=45, ha='right', fontsize=9, fontproperties=CHINESE_FONT_PROP)
    ax.set_ylabel('响应时间 (秒)', fontproperties=CHINESE_FONT_PROP)
    legend = ax.legend(prop=CHINESE_FONT_PROP)
    ax.grid(True, alpha=0.3, axis='y')
    
    plt.tight_layout()
    output_file = os.path.join(output_dir, 'response_time_comparison.png')
    plt.savefig(output_file, dpi=300, bbox_inches='tight')
    print(f"✓ 响应时间对比图表已保存: {output_file}")
    plt.close()


def create_summary_table(reports_data: List[Dict], output_dir: str = "visualizations"):
    """
    创建汇总对比表格
    
    Args:
        reports_data: 报告数据列表
        output_dir: 输出目录
    """
    os.makedirs(output_dir, exist_ok=True)
    
    # 提取关键指标
    key_metrics = [
        '模型名称',
        '总请求数',
        '成功请求数',
        '平均响应时间',
        'TPS (每秒事务数)',
        'Tokens/秒',
        '总 Tokens'
    ]
    
    # 构建表格数据
    table_data = []
    for report in reports_data:
        row = {
            '模型大小': report.get('_model_size', 'Unknown'),
            '配置': report['_filename']
        }
        for metric in key_metrics:
            value = report.get(metric, 'N/A')
            if isinstance(value, (int, float)):
                if metric in ['TPS (每秒事务数)', 'Tokens/秒', '平均响应时间']:
                    row[metric] = f'{value:.4f}' if 'TPS' in metric else f'{value:.2f}'
                else:
                    row[metric] = str(value)
            else:
                row[metric] = str(value)
        table_data.append(row)
    
    df = pd.DataFrame(table_data)
    
    # 按模型大小排序
    df = df.sort_values(by='模型大小')
    
    # 保存为 CSV
    csv_file = os.path.join(output_dir, 'summary_comparison.csv')
    df.to_csv(csv_file, index=False, encoding='utf-8-sig')
    print(f"✓ 汇总对比表格已保存: {csv_file}")
    
    # 创建 HTML 表格
    html_file = os.path.join(output_dir, 'summary_comparison.html')
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>性能测试对比报告</title>
        <style>
            body {{ font-family: Arial, sans-serif; margin: 20px; }}
            table {{ border-collapse: collapse; width: 100%; margin: 20px 0; }}
            th, td {{ border: 1px solid #ddd; padding: 12px; text-align: left; }}
            th {{ background-color: #4CAF50; color: white; font-weight: bold; }}
            tr:nth-child(even) {{ background-color: #f2f2f2; }}
            tr:hover {{ background-color: #f5f5f5; }}
            h1 {{ color: #333; }}
        </style>
    </head>
    <body>
        <h1>性能测试对比报告</h1>
        {df.to_html(index=False, escape=False, classes='table')}
        <p>生成时间: {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
    </body>
    </html>
    """
    with open(html_file, 'w', encoding='utf-8') as f:
        f.write(html_content)
    print(f"✓ HTML 对比报告已保存: {html_file}")


def create_detailed_analysis(reports_data: List[Dict], output_dir: str = "visualizations"):
    """
    创建详细分析报告
    
    Args:
        reports_data: 报告数据列表
        output_dir: 输出目录
    """
    os.makedirs(output_dir, exist_ok=True)
    
    # 创建综合对比图
    fig, axes = plt.subplots(2, 2, figsize=(16, 12))
    
    # 使用带模型大小的格式化标签（换行显示）
    labels = [f"{r['_model_size']}\n{r['_filename']}" for r in reports_data]
    
    # 1. Tokens/秒 对比图
    ax1 = axes[0, 0]
    tokens_values = [r.get('Tokens/秒', 0) for r in reports_data]
    
    colors = sns.color_palette("viridis", len(labels))
    bars = ax1.bar(range(len(labels)), tokens_values, color=colors)
    ax1.set_ylabel('Tokens/秒', fontweight='bold', fontproperties=CHINESE_FONT_PROP)
    ax1.set_title('Tokens/秒 对比', fontsize=12, fontweight='bold', fontproperties=CHINESE_FONT_PROP)
    ax1.set_xticks(range(len(labels)))
    ax1.set_xticklabels(labels, rotation=45, ha='right', fontproperties=CHINESE_FONT_PROP)
    ax1.grid(True, alpha=0.3)
    
    for bar, val in zip(bars, tokens_values):
        height = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width()/2., height,
                f'{val:.2f}', ha='center', va='bottom', fontsize=8, fontweight='bold')
    
    # 2. 响应时间箱线图数据准备
    ax2 = axes[0, 1]
    response_data = []
    for report in reports_data:
        response_data.append({
            '配置': f"{report['_model_size']}\n{report['_filename']}",
            '最小': report.get('最小响应时间', 0),
            '平均': report.get('平均响应时间', 0),
            '中位数': report.get('中位数响应时间', 0),
            '最大': report.get('最大响应时间', 0)
        })
    
    df_response = pd.DataFrame(response_data)
    df_response.set_index('配置', inplace=True)
    df_response.plot(kind='bar', ax=ax2, width=0.8)
    ax2.set_title('响应时间分布', fontsize=12, fontweight='bold', fontproperties=CHINESE_FONT_PROP)
    ax2.set_ylabel('响应时间 (秒)', fontproperties=CHINESE_FONT_PROP)
    ax2.set_xlabel('', fontproperties=CHINESE_FONT_PROP)
    ax2.legend(prop=CHINESE_FONT_PROP)
    ax2.grid(True, alpha=0.3, axis='y')
    ax2.tick_params(axis='x', rotation=45)
    # 设置 x 轴标签字体
    for label in ax2.get_xticklabels():
        label.set_fontproperties(CHINESE_FONT_PROP)
    
    # 3. 吞吐量对比（总 Tokens）
    ax3 = axes[1, 0]
    total_tokens = [r.get('总 Tokens', 0) for r in reports_data]
    completion_tokens = [r.get('总 Completion Tokens', 0) for r in reports_data]
    
    x = range(len(labels))
    width = 0.35
    ax3.bar([i - width/2 for i in x], total_tokens, width, label='总 Tokens', color='#9b59b6', alpha=0.7)
    ax3.bar([i + width/2 for i in x], completion_tokens, width, label='Completion Tokens', color='#f39c12', alpha=0.7)
    ax3.set_title('Token 使用量对比', fontsize=12, fontweight='bold', fontproperties=CHINESE_FONT_PROP)
    ax3.set_xticks(x)
    ax3.set_xticklabels(labels, rotation=45, ha='right', fontproperties=CHINESE_FONT_PROP)
    ax3.set_ylabel('Tokens', fontproperties=CHINESE_FONT_PROP)
    ax3.legend(prop=CHINESE_FONT_PROP)
    ax3.grid(True, alpha=0.3, axis='y')
    
    # 4. 效率对比（Tokens/秒 vs 平均响应时间）
    ax4 = axes[1, 1]
    scatter_tokens = [r.get('Tokens/秒', 0) for r in reports_data]
    scatter_avg_time = [r.get('平均响应时间', 0) for r in reports_data]
    
    scatter = ax4.scatter(scatter_avg_time, scatter_tokens, s=200, alpha=0.6, 
                         c=range(len(labels)), cmap='viridis')
    for i, report in enumerate(reports_data):
        # 在散点图标注中显示模型大小和配置名
        display_label = f"{report['_model_size']}: {report['_filename'][:15]}"
        ax4.annotate(display_label, (scatter_avg_time[i], scatter_tokens[i]), 
                    fontsize=7, ha='center', fontproperties=CHINESE_FONT_PROP)
    ax4.set_xlabel('平均响应时间 (秒)', fontproperties=CHINESE_FONT_PROP)
    ax4.set_ylabel('Tokens/秒', fontproperties=CHINESE_FONT_PROP)
    ax4.set_title('效率对比: Tokens/秒 vs 响应时间', fontsize=12, fontweight='bold', fontproperties=CHINESE_FONT_PROP)
    ax4.grid(True, alpha=0.3)
    
    plt.tight_layout()
    output_file = os.path.join(output_dir, 'detailed_analysis.png')
    plt.savefig(output_file, dpi=300, bbox_inches='tight')
    print(f"✓ 详细分析图表已保存: {output_file}")
    plt.close()


def print_unified_report(reports_data: List[Dict]):
    """
    打印统一的报告汇总，将所有不同模型的数据以表格形式展示
    
    Args:
        reports_data: 报告数据列表
    """
    if not reports_data:
        print("没有可用的报告数据")
        return
    
    # 按模型大小分组
    model_groups = {}
    for report in reports_data:
        model_size = report.get('_model_size', 'Unknown')
        if model_size not in model_groups:
            model_groups[model_size] = []
        model_groups[model_size].append(report)
    
    # 打印分隔线和标题
    separator = "=" * 120
    thin_separator = "-" * 120
    
    print("\n")
    print(separator)
    print("                           📊 LLM 性能基准测试统一报告")
    print(separator)
    print(f"  报告生成时间: {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  总测试配置数: {len(reports_data)}")
    print(f"  模型规模: {', '.join(sorted(model_groups.keys()))}")
    print(separator)
    
    # 按模型大小排序输出
    sorted_model_sizes = sorted(model_groups.keys(), key=lambda x: float(x.replace('B', '').replace('M', '')) if x != 'Unknown' else 0)
    
    for model_size in sorted_model_sizes:
        reports = model_groups[model_size]
        print(f"\n  🔹 模型规模: {model_size}")
        print(thin_separator)
        
        # 创建表格头（移除TPS）
        headers = ["配置名称", "Tokens/秒", "平均响应(s)", "中位数(s)", "最小(s)", "最大(s)", "成功率", "总Tokens"]
        col_widths = [35, 12, 12, 10, 10, 10, 8, 10]
        
        # 打印表头
        header_line = "  "
        for header, width in zip(headers, col_widths):
            header_line += f"{header:<{width}}"
        print(header_line)
        print("  " + "-" * sum(col_widths))
        
        # 打印每个配置的数据（移除TPS）
        for report in reports:
            config_name = report['_filename'][:33]  # 限制名称长度
            tokens_per_sec = report.get('Tokens/秒', 0)
            avg_time = report.get('平均响应时间', 0)
            median_time = report.get('中位数响应时间', 0)
            min_time = report.get('最小响应时间', 0)
            max_time = report.get('最大响应时间', 0)
            success = report.get('成功请求数', 0)
            total = report.get('总请求数', 0)
            success_rate = f"{(success/total*100):.0f}%" if total > 0 else "N/A"
            total_tokens = report.get('总 Tokens', 0)
            
            row = f"  {config_name:<35}"
            row += f"{tokens_per_sec:<12.2f}"
            row += f"{avg_time:<12.2f}"
            row += f"{median_time:<10.2f}"
            row += f"{min_time:<10.2f}"
            row += f"{max_time:<10.2f}"
            row += f"{success_rate:<8}"
            row += f"{total_tokens:<10}"
            print(row)
    
    # 打印性能排行榜
    print("\n")
    print(separator)
    print("                              🏆 性能排行榜")
    print(separator)
    
    # 按 Tokens/秒 排序
    sorted_by_tokens = sorted(reports_data, key=lambda x: x.get('Tokens/秒', 0), reverse=True)
    print("\n  📈 Tokens/秒 排名:")
    print("  " + "-" * 70)
    for i, report in enumerate(sorted_by_tokens[:10], 1):
        tokens_per_sec = report.get('Tokens/秒', 0)
        model_size = report.get('_model_size', 'Unknown')
        name = report['_filename'][:40]
        medal = "🥇" if i == 1 else "🥈" if i == 2 else "🥉" if i == 3 else f" {i}."
        print(f"  {medal} [{model_size:>4}] {name:<42} Tokens/s: {tokens_per_sec:.2f}")
    
    # 按平均响应时间排序（越小越好）
    sorted_by_response = sorted(reports_data, key=lambda x: x.get('平均响应时间', float('inf')))
    print("\n  ⚡ 响应时间排名 (越快越好):")
    print("  " + "-" * 70)
    for i, report in enumerate(sorted_by_response[:10], 1):
        avg_time = report.get('平均响应时间', 0)
        model_size = report.get('_model_size', 'Unknown')
        name = report['_filename'][:40]
        medal = "🥇" if i == 1 else "🥈" if i == 2 else "🥉" if i == 3 else f" {i}."
        print(f"  {medal} [{model_size:>4}] {name:<42} 平均: {avg_time:.2f}s")
    
    # 统计摘要
    print("\n")
    print(separator)
    print("                              📋 统计摘要")
    print(separator)
    
    all_tokens = [r.get('Tokens/秒', 0) for r in reports_data]
    all_avg_time = [r.get('平均响应时间', 0) for r in reports_data]
    
    print(f"\n  Tokens/秒 统计:")
    print(f"    - 最高: {max(all_tokens):.2f}")
    print(f"    - 最低: {min(all_tokens):.2f}")
    print(f"    - 平均: {sum(all_tokens)/len(all_tokens):.2f}")
    
    print(f"\n  响应时间统计:")
    print(f"    - 最快: {min(all_avg_time):.2f}s")
    print(f"    - 最慢: {max(all_avg_time):.2f}s")
    print(f"    - 平均: {sum(all_avg_time)/len(all_avg_time):.2f}s")
    
    print("\n" + separator)
    print("                              报告结束")
    print(separator + "\n")


def main():
    parser = argparse.ArgumentParser(description="生成报告可视化图表")
    parser.add_argument(
        "--reports-dir",
        type=str,
        default="reports",
        help="报告目录 (默认: reports)"
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="visualizations",
        help="输出目录 (默认: visualizations)"
    )
    parser.add_argument(
        "--pattern",
        type=str,
        default="*summary*.csv",
        help="文件匹配模式 (默认: *summary*.csv)"
    )
    parser.add_argument(
        "--files",
        type=str,
        nargs="+",
        help="指定要可视化的文件列表（可选）"
    )
    
    args = parser.parse_args()
    
    # 查找报告文件
    if args.files:
        report_files = args.files
    else:
        report_files = find_reports(args.reports_dir, args.pattern)
    
    if not report_files:
        print(f"错误: 在 {args.reports_dir} 中未找到报告文件")
        return
    
    print(f"找到 {len(report_files)} 个报告文件:")
    for f in report_files:
        print(f"  - {f}")
    
    # 加载所有报告
    reports_data = []
    for report_file in report_files:
        data = load_summary_report(report_file)
        if data:
            reports_data.append(data)
    
    if not reports_data:
        print("错误: 无法加载任何报告数据")
        return
    
    print(f"\n成功加载 {len(reports_data)} 个报告")
    
    # 首先打印统一的控制台报告
    print_unified_report(reports_data)
    
    print("\n开始生成可视化图表...\n")
    
    # 生成各种图表
    create_tokens_comparison(reports_data, args.output_dir)
    create_response_time_chart(reports_data, args.output_dir)
    create_comparison_charts(reports_data, args.output_dir)
    create_detailed_analysis(reports_data, args.output_dir)
    create_summary_table(reports_data, args.output_dir)
    
    print(f"\n✓ 所有可视化图表已生成到: {args.output_dir}/")


if __name__ == "__main__":
    main()

