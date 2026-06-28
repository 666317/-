"""系统配置（优化版）"""
import os

# AI API 配置
AI_API_KEY = os.environ.get("AI_API_KEY", "sk-evohjjmddwwapnkhqdyonogmlhbyrupgbvgdkfkchlcpkrsh")
# ⚠️ 建议设置环境变量 AI_API_KEY 替代硬编码，避免密钥泄露
AI_BASE_URL = "https://api.siliconflow.cn/v1"

# 模型列表（按优先级排序）
AI_MODELS = [
    "Qwen/Qwen2.5-72B-Instruct-128K",  # 千问72B - 主模型，擅长复杂分析
    "deepseek-ai/DeepSeek-V3",         # DeepSeek V3 - 备用，响应快
]

AI_MODEL = AI_MODELS[0]  # 默认主模型

# 服务配置
HOST = "0.0.0.0"
PORT = 9133

# 缓存配置（秒）
MATCH_CACHE_TTL = 300       # 单场预测缓存5分钟
CHAMPION_CACHE_TTL = 300    # 冠军预测缓存5分钟

# 安全配置
RATE_LIMIT_WINDOW = 60      # 速率限制窗口（秒）
MAX_REQUESTS = 60           # 每分钟最大请求
BLOCK_DURATION = 300        # 封禁时长（秒）
MAX_BODY_SIZE = 10240       # 最大请求体（10KB）
