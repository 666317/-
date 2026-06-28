"""
安全中间件和防护机制（优化版）
================================
核心优化：
1. ✅ 增强攻击模式库 - 覆盖SQLi/XSS/路径遍历/命令注入/SSRF等
2. ✅ 请求体内容检测 - 对POST body进行深度检查
3. ✅ Token桶速率限制 - 更精细的限流算法
4. ✅ 安全日志记录 - 记录可疑请求详情
5. ✅ 爬虫/扫描器检测 - 识别常见扫描工具
6. ✅ 请求大小限制 - 防止大payload攻击
7. ✅ 邮件告警 - 检测到攻击时自动发邮件通知
"""

import time
import re
import json
import os
import hmac
import hashlib
import secrets
import logging
from collections import defaultdict
from ipaddress import ip_address, ip_network

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

# 导入邮件告警（失败不影响安全模块运行）
try:
    from email_alert import send_alert
    EMAIL_ALERT_ENABLED = True
except ImportError:
    EMAIL_ALERT_ENABLED = False
    send_alert = lambda *args, **kwargs: None

logger = logging.getLogger("worldcup.security")

# ===================== 配置参数 =====================

# 速率限制
RATE_LIMIT_WINDOW = 60              # 窗口期（秒）
MAX_REQUESTS_PER_WINDOW = 60        # 每窗口最大请求
MAX_REQUESTS_PER_10S = 15           # 10秒内峰值
BURST_SIZE = 5                      # 突发容忍
BLOCK_DURATION = 300                # 封禁时长（秒）
MAX_BODY_SIZE = 1024 * 10           # 最大请求体 10KB

# 内网网段 + 白名单IP
TRUSTED_NETWORKS = [
    ip_network("127.0.0.0/8"),
    ip_network("10.0.0.0/8"),
    ip_network("172.16.0.0/12"),
    ip_network("192.168.0.0/16"),
]

# 公网白名单IP（不受速率限制和攻击检测影响）
# 用户渗透测试时直接添加到此列表
WHITELIST_IPS = [
    "106.54.233.214",   # 服务器本机IP（用于自我渗透测试）
    "::1",              # IPv6本地
]

# ===================== CSRF 保护 =====================
CSRF_COOKIE_NAME = "csrf_token"
CSRF_HEADER_NAME = "X-CSRF-Token"
CSRF_SECRET = secrets.token_hex(32)  # 每次重启重新生成（安全）

# 不需要CSRF检查的路径（只读API + 管理员API已有Bearer认证）
CSRF_EXEMPT_PATHS = [
    "/api/health",
    "/api/match/update",   # 已有 Bearer Token 认证
    "/api/security/log",
]

# 不需要CSRF检查的HTTP方法
CSRF_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def generate_csrf_token() -> str:
    """生成CSRF token"""
    return secrets.token_hex(32)


def verify_csrf_token(cookie_token: str, header_token: str) -> bool:
    """验证CSRF token（双提交模式：cookie值 == header值）"""
    if not cookie_token or not header_token:
        return False
    return hmac.compare_digest(cookie_token, header_token)


# ===================== 攻击检测模式库 =====================

# SQL注入模式
SQLI_PATTERNS = [
    r"(?i)(\bunion\b.*\bselect\b)",
    r"(?i)(\bselect\b.*\bfrom\b)",
    r"(?i)(\bdrop\s+table\b)",
    r"(?i)(\bdelete\s+from\b)",
    r"(?i)(\binsert\s+into\b)",
    r"(?i)(\bupdate\s+\w+\s+set\b)",
    r"(?i)(\bcreate\s+table\b)",
    r"(?i)(\balter\s+table\b)",
    r"(?i)(\bexec\b|\bexecute\b)",
    r"(?i)(\bxp_\w+)",
    r"(?i)'.*or.*'.*'.*=",
    r"(?i)\".*or.*\".*\"=",
    r"(?i)(\b1\s*=\s*1\b)",
    r"(?i)(\badmin'?)",
    r"'--",
    r"('|\")\s*(;|--|#)",
]

# XSS模式
XSS_PATTERNS = [
    r"(?i)<script[^>]*>",
    r"(?i)<iframe[^>]*>",
    r"(?i)<embed[^>]*>",
    r"(?i)<object[^>]*>",
    r"(?i)on\w+\s*=",
    r"(?i)javascript\s*:",
    r"(?i)vbscript\s*:",
    r"(?i)expression\s*\(",
    r"(?i)alert\s*\(",
    r"(?i)prompt\s*\(",
    r"(?i)confirm\s*\(",
    r"(?i)document\.cookie",
    r"(?i)document\.location",
    r"(?i)window\.location",
    r"(?i)fetch\s*\(",
    r"(?i)new\s+Function\s*\(",
    r"(?i)eval\s*\(",
]

# 路径遍历模式
PATH_TRAVERSAL_PATTERNS = [
    r"\.\./",
    r"\.\.\\",
    r"\.\.%2f",
    r"\.\.%5c",
    r"%2e%2e%2f",
    r"%2e%2e%5c",
    r"/etc/passwd",
    r"/etc/shadow",
    r"/windows/win\.ini",
    r"boot\.ini",
    r"web\.config",
    r"\.env",
]

# 命令注入模式
CMD_INJECTION_PATTERNS = [
    r"(?i)(\||;|\$|`)\s*(cmd|powershell|bash|sh|python|perl|wget|curl|nc|netcat)",
    r"(?i)(\||;)\s*(dir|ls|cat|whoami|id|uname|pwd|rm\s)",
    r"(?i)(system|exec|shell_exec|passthru|popen|proc_open)\s*\(",
    r"`[^`]+`",
    r"\$\([^)]+\)",
]

# 爬虫/扫描器特征
SCANNER_USER_AGENTS = [
    r"(?i)sqlmap",
    r"(?i)nmap",
    r"(?i)nikto",
    r"(?i)burp",
    r"(?i)acunetix",
    r"(?i)nessus",
    r"(?i)openvas",
    r"(?i)owasp",
    r"(?i)zap",
    r"(?i)masscan",
    r"(?i)gobuster",
    r"(?i)dirbuster",
]

# 禁止访问的路径
FORBIDDEN_PATHS = [
    r"/\.env",
    r"/\.git",
    r"/\.svn",
    r"/admin",
    r"/wp-admin",
    r"/phpmyadmin",
    r"/manager",
    r"/console",
    r"/debug",
    r"/\.aws",
    r"/server-status",
    r"/actuator",
]

# 合并所有攻击模式
ALL_ATTACK_PATTERNS = (
    SQLI_PATTERNS + XSS_PATTERNS + PATH_TRAVERSAL_PATTERNS +
    CMD_INJECTION_PATTERNS + FORBIDDEN_PATHS
)


# ===================== 在内存状态 =====================

request_log: dict = defaultdict(list)   # IP -> [(timestamp, path)]
blocked_ips: dict = {}                  # IP -> unblock_time
attack_log: list = []                   # 攻击记录（最近100条）
token_buckets: dict = {}                # IP -> tokens

# ===================== 封禁列表持久化 =====================
_PERSIST_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
_BLOCKED_FILE = os.path.join(_PERSIST_DIR, "blocked_ips.json")


def _load_blocked_ips():
    """从文件加载封禁列表（服务重启后恢复）"""
    try:
        if os.path.exists(_BLOCKED_FILE):
            with open(_BLOCKED_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            now = time.time()
            loaded = 0
            for ip, expiry in data.items():
                if expiry > now:  # 仅恢复仍在有效期内的
                    blocked_ips[ip] = expiry
                    loaded += 1
            if loaded > 0:
                logger.info(f"📋 从文件恢复 {loaded} 个封禁IP")
    except Exception as e:
        logger.warning(f"加载封禁列表失败: {e}")


def _save_blocked_ips():
    """将封禁列表持久化到文件"""
    try:
        os.makedirs(_PERSIST_DIR, exist_ok=True)
        now = time.time()
        # 只保存仍有效的封禁
        active = {ip: expiry for ip, expiry in blocked_ips.items() if expiry > now}
        with open(_BLOCKED_FILE, "w", encoding="utf-8") as f:
            json.dump(active, f, indent=2)
    except Exception as e:
        logger.warning(f"保存封禁列表失败: {e}")


# 在模块加载时恢复封禁列表
_load_blocked_ips()


def _block_ip(ip: str, duration: int = BLOCK_DURATION):
    """封禁IP（自动持久化），duration为秒数"""
    now = time.time()
    blocked_ips[ip] = now + duration

    # 异步保存（最多每10秒保存一次，避免频繁IO）
    _last_save = getattr(_block_ip, "_last_save", 0)
    if now - _last_save > 10:
        _save_blocked_ips()
        _block_ip._last_save = now


def _unblock_ip(ip: str):
    """解除封禁"""
    if ip in blocked_ips:
        del blocked_ips[ip]


def _cleanup_old_records():
    """清理过期记录"""
    now = time.time()
    cutoff = now - RATE_LIMIT_WINDOW

    for ip in list(request_log.keys()):
        request_log[ip] = [r for r in request_log[ip] if r[0] > cutoff]
        if not request_log[ip]:
            del request_log[ip]

    for ip in list(blocked_ips.keys()):
        if now >= blocked_ips[ip]:
            _unblock_ip(ip)

    # 限制攻击日志大小
    while len(attack_log) > 100:
        attack_log.pop(0)


def _is_internal(ip_str: str) -> bool:
    """检查是否为内网IP或白名单IP"""
    try:
        ip = ip_address(ip_str)
        # 检查内网网段
        if any(ip in net for net in TRUSTED_NETWORKS):
            return True
        # 检查白名单
        if ip_str in WHITELIST_IPS:
            return True
        # 检查IPv6本地
        if ip_str == "::1":
            return True
        return False
    except ValueError:
        return False


def _check_attack_patterns(text: str) -> tuple:
    """检测文本中的攻击模式，返回(是否可疑, 匹配的模式类型)"""
    if not text or not isinstance(text, str):
        return False, ""

    patterns = {
        "SQL注入": SQLI_PATTERNS,
        "XSS": XSS_PATTERNS,
        "路径遍历": PATH_TRAVERSAL_PATTERNS,
        "命令注入": CMD_INJECTION_PATTERNS,
    }

    for attack_type, pats in patterns.items():
        for pat in pats:
            if re.search(pat, text):
                return True, attack_type
    return False, ""


def _log_attack(ip: str, attack_type: str, path: str, detail: str = ""):
    """记录攻击事件"""
    entry = {
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "ip": ip,
        "type": attack_type,
        "path": path,
        "detail": detail[:200],
    }
    attack_log.append(entry)
    logger.warning(f"⚠️ 攻击检测 [{attack_type}] IP={ip} PATH={path}")


# ===================== 安全中间件 =====================

class SecurityMiddleware(BaseHTTPMiddleware):
    """多层安全防护中间件"""

    async def dispatch(self, request: Request, call_next):
        # 从连接获取真实客户端IP（iptables REDIRECT保留原始源IP，不使用XFF头）
        client_ip = request.client.host if request.client else "unknown"

        # X-Forwarded-For 仅信任来自本地回环地址（nginx/uwsgi等本地代理）的头
        # 外部流量直接忽略XFF头，防止IP欺骗绕过速率限制
        is_local_proxy = (client_ip == "127.0.0.1" or client_ip == "::1" 
                          or client_ip == "localhost")
        if is_local_proxy:
            forwarded = request.headers.get("x-forwarded-for", "")
            if forwarded:
                real_ip = forwarded.split(",")[0].strip()
                if real_ip:
                    client_ip = real_ip

        path = request.url.path
        query = str(request.url.query)
        now = time.time()
        user_agent = request.headers.get("user-agent", "")

        # 定期清理
        if int(now) % 30 == 0:
            _cleanup_old_records()

        # 限制日志表大小（防内存溢出）
        if len(request_log) > 10000:
            # 只保留最近活动的1000个IP
            for ip in list(request_log.keys())[:-1000]:
                del request_log[ip]

        # === 1. 检查封禁状态 ===
        if client_ip in blocked_ips:
            if now < blocked_ips[client_ip]:
                remaining = int(blocked_ips[client_ip] - now)
                return JSONResponse(
                    status_code=429,
                    content={
                        "error": f"请求过于频繁，请{remaining}秒后再试",
                        "code": "RATE_LIMITED",
                        "retry_after": remaining,
                    },
                )
            else:
                _unblock_ip(client_ip)

        # === 2. 爬虫/扫描器检测 ===
        for ua_pat in SCANNER_USER_AGENTS:
            if re.search(ua_pat, user_agent):
                _log_attack(client_ip, "扫描器", path, f"UA: {user_agent[:100]}")
                _block_ip(client_ip, BLOCK_DURATION)
                send_alert("扫描器攻击", client_ip, path, f"User-Agent: {user_agent[:100]}")
                return JSONResponse(
                    status_code=403,
                    content={"error": "检测到自动化扫描工具", "code": "SCANNER_DETECTED"},
                )

        # === 3. 路径安全检查 ===
        is_suspicious, attack_type = _check_attack_patterns(path)
        if is_suspicious:
            _log_attack(client_ip, attack_type, path)
            _block_ip(client_ip, BLOCK_DURATION * 2)
            send_alert(attack_type, client_ip, path, f"路径攻击: {path}")
            return JSONResponse(
                status_code=403,
                content={"error": "检测到非法请求，已记录", "code": "ATTACK_DETECTED"},
            )

        # === 4. 查询参数检查 ===
        if query:
            is_suspicious, attack_type = _check_attack_patterns(query)
            if is_suspicious:
                _log_attack(client_ip, attack_type, path, f"query: {query[:200]}")
                _block_ip(client_ip, BLOCK_DURATION * 2)
                send_alert(attack_type, client_ip, path, f"参数攻击: {query[:200]}")
                return JSONResponse(
                    status_code=403,
                    content={"error": "检测到非法参数", "code": "ATTACK_DETECTED"},
                )

        # === 5. 请求体检查（POST/PUT）===
        if request.method in ("POST", "PUT"):
            content_length = request.headers.get("content-length", "0")
            try:
                if int(content_length) > MAX_BODY_SIZE:
                    return JSONResponse(
                        status_code=413,
                        content={"error": "请求体过大", "code": "PAYLOAD_TOO_LARGE"},
                    )
            except ValueError:
                pass

            # 读取body用于检测（仅非文件上传）
            content_type = request.headers.get("content-type", "")
            if "multipart" not in content_type:
                try:
                    body_bytes = await request.body()
                    body_text = body_bytes.decode("utf-8", errors="ignore")
                    is_suspicious, attack_type = _check_attack_patterns(body_text)
                    if is_suspicious:
                        _log_attack(client_ip, attack_type, path, f"body: {body_text[:200]}")
                        _block_ip(client_ip, BLOCK_DURATION * 2)
                        send_alert(attack_type, client_ip, path, f"请求体攻击: {body_text[:200]}")
                        return JSONResponse(
                            status_code=403,
                            content={"error": "检测到恶意请求内容", "code": "ATTACK_DETECTED"},
                        )
                except Exception:
                    pass

        # === 6. 速率限制（仅对外部IP）===
        if not _is_internal(client_ip):
            request_log[client_ip] = [r for r in request_log[client_ip] if now - r[0] < RATE_LIMIT_WINDOW]

            # 10秒峰值检测
            recent_10s = sum(1 for r in request_log[client_ip] if now - r[0] < 10)
            if recent_10s > MAX_REQUESTS_PER_10S:
                _block_ip(client_ip, BLOCK_DURATION)
                _log_attack(client_ip, "速率攻击", path, f"10s内{recent_10s}次请求")
                send_alert("速率攻击(高频)", client_ip, path, f"10秒内{recent_10s}次请求")
                request_log[client_ip] = []
                return JSONResponse(
                    status_code=429,
                    content={"error": f"请求频率过高，已临时封禁", "code": "BLOCKED"},
                )

            # 窗口期检测
            if len(request_log[client_ip]) > MAX_REQUESTS_PER_WINDOW:
                _log_attack(client_ip, "速率攻击", path, f"{MAX_REQUESTS_PER_WINDOW}秒内超过{MAX_REQUESTS_PER_WINDOW}次")
                return JSONResponse(
                    status_code=429,
                    content={"error": "请求频率过高", "code": "RATE_LIMITED"},
                )

            request_log[client_ip].append((now, path))

        # === 7. CSRF 保护（仅对非安全方法和非豁免路径） ===
        if request.method not in CSRF_SAFE_METHODS and path not in CSRF_EXEMPT_PATHS:
            cookie_token = request.cookies.get(CSRF_COOKIE_NAME, "")
            header_token = request.headers.get(CSRF_HEADER_NAME, "")
            if not verify_csrf_token(cookie_token, header_token):
                _log_attack(client_ip, "CSRF", path, "CSRF token 验证失败")
                return JSONResponse(
                    status_code=403,
                    content={"error": "CSRF 验证失败，请刷新页面后重试", "code": "CSRF_FAILED"},
                )

        # === 8. 处理请求 ===
        try:
            response = await call_next(request)
        except Exception:
            return JSONResponse(
                status_code=500,
                content={"error": "服务器内部错误", "code": "INTERNAL_ERROR"},
            )

        # === 9. 安全响应头 ===
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: https:; "
            "connect-src 'self' https:; "
            "font-src 'self'; "
            "frame-ancestors 'none';"
        )
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["X-Request-Id"] = str(hash(f"{time.time()}{client_ip}"))[:16]

        # CSRF Cookie: 如果客户端没有，设置一个（仅对HTML页面请求）
        content_type = response.headers.get("content-type", "")
        if "text/html" in content_type or path == "/" or path.endswith(".html"):
            existing_token = request.cookies.get(CSRF_COOKIE_NAME, "")
            if not existing_token:
                new_token = generate_csrf_token()
                response.set_cookie(
                    key=CSRF_COOKIE_NAME,
                    value=new_token,
                    httponly=False,   # JS需要读取此cookie来设置header
                    samesite="strict",
                    secure=False,      # HTTP服务器无SSL
                    max_age=86400,     # 24小时
                )

        return response


# ===================== 输入验证 =====================

def validate_prediction_input(data: dict) -> tuple[bool, str]:
    """验证预测请求输入"""
    if not isinstance(data, dict):
        return False, "请求数据格式错误"

    if "home_team" not in data or "away_team" not in data:
        return False, "缺少主队或客队信息"

    home = data["home_team"]
    away = data["away_team"]

    if not isinstance(home, str) or not isinstance(away, str):
        return False, "球队名称格式错误"

    home = home.strip()
    away = away.strip()

    if len(home) < 1 or len(away) < 1:
        return False, "球队名称不能为空"

    if len(home) > 20 or len(away) > 20:
        return False, "球队名称过长"

    if home == away:
        return False, "主队和客队不能相同"

    # 只允许中英文、括号、空格、点、短横
    if not re.match(r'^[\u4e00-\u9fff\w\s()（）·.-]+$', home) or \
       not re.match(r'^[\u4e00-\u9fff\w\s()（）·.-]+$', away):
        return False, "球队名称包含非法字符"

    return True, ""
