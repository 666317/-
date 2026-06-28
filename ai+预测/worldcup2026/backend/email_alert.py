"""
邮件告警模块 - 当系统检测到攻击时自动发送通知
==============================================
使用QQ邮箱SMTP服务发送告警邮件
QQ邮箱SMTP: smtp.qq.com, 端口465(SSL)
"""

import smtplib
import logging
import threading
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime

logger = logging.getLogger("worldcup.email")

# ===================== 邮箱配置 =====================
SMTP_HOST = "smtp.qq.com"
SMTP_PORT = 465  # SSL
SENDER_EMAIL = "3244837610@qq.com"
SENDER_AUTH_CODE = "giidshbtoiqndcaf"
RECEIVER_EMAIL = "3244837610@qq.com"

# ===================== 状态控制 =====================
_last_alert_time = {}       # attack_type -> timestamp
_alert_cooldown = 300       # 同类告警冷却时间（秒）
_email_inited = False


def _send_email_sync(subject: str, body: str) -> bool:
    """同步发送邮件（由线程执行）"""
    try:
        msg = MIMEMultipart('alternative')
        msg['From'] = SENDER_EMAIL
        msg['To'] = RECEIVER_EMAIL
        msg['Subject'] = subject

        # 纯文本+HTML双版本
        text_part = MIMEText(body, 'plain', 'utf-8')
        html_content = body.replace('\n', '<br>')
        html_part = MIMEText(
            f"<div style='font-family:Microsoft YaHei,sans-serif;padding:20px;max-width:600px;'>"
            f"<h2 style='color:#c62828;'>⚠️ 世界杯预测系统 - 安全告警</h2>"
            f"<div style='background:#ffebee;border-left:4px solid #c62828;padding:12px;margin:12px 0;'>"
            f"{html_content}</div>"
            f"<hr style='border:none;border-top:1px solid #e0e0e0;margin:16px 0;'>"
            f"<p style='color:#757575;font-size:12px;'>"
            f"2026美加墨世界杯AI预测系统 · 自动安全告警<br>"
            f"发送时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p></div>",
            'html', 'utf-8'
        )
        msg.attach(text_part)
        msg.attach(html_part)

        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=10) as server:
            server.login(SENDER_EMAIL, SENDER_AUTH_CODE)
            server.sendmail(SENDER_EMAIL, RECEIVER_EMAIL, msg.as_string())

        logger.info(f"📧 告警邮件发送成功: {subject}")
        return True

    except smtplib.SMTPAuthenticationError:
        logger.error("❌ 邮箱认证失败，请检查授权码是否正确")
        return False
    except smtplib.SMTPException as e:
        logger.error(f"❌ SMTP发送失败: {e}")
        return False
    except Exception as e:
        logger.error(f"❌ 邮件发送异常: {e}")
        return False


def send_alert(attack_type: str, ip: str, path: str, detail: str = ""):
    """发送攻击告警邮件（异步，带冷却控制）"""
    import time
    now = time.time()

    # 同类告警冷却
    key = f"{attack_type}|{ip}"
    if key in _last_alert_time and now - _last_alert_time[key] < _alert_cooldown:
        return  # 冷却期内不重复发送

    _last_alert_time[key] = now

    # 构造邮件内容
    subject = f"⚠️ 安全告警 - {attack_type}攻击 - {ip}"
    body = (
        f"🚨 检测到安全攻击！\n\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"攻击类型: {attack_type}\n"
        f"来源IP: {ip}\n"
        f"目标路径: {path}\n"
        f"详细信息: {detail[:300] if detail else '无'}\n"
        f"攻击时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"━━━━━━━━━━━━━━━━━━\n\n"
        f"已自动封禁该IP 5分钟。"
    )

    # 异步发送，不阻塞主流程
    thread = threading.Thread(target=_send_email_sync, args=(subject, body), daemon=True)
    thread.start()
    logger.info(f"📧 已触发告警邮件: {attack_type} from {ip}")
