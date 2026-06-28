"""
一键更新脚本 - 将本地修改同步到公网服务器
用法: python update.py
"""
import paramiko
import os
import sys
import time

HOST = "106.54.233.214"
PORT = 22
USER = "ubuntu"
PASSWORD = "Mqw200488"
REMOTE_DIR = "/home/ubuntu/worldcup2026"
LOCAL_DIR = "D:/download/ai+预测/worldcup2026"

# 需要同步的文件和目录
SYNC_ITEMS = [
    "backend/*.py",
    "backend/*.txt",
    "static/index.html",
    "static/css/style.css",
    "static/js/app.js",
]

print("=" * 50)
print("  2026世界杯预测系统 - 一键更新")
print(f"  本地: {LOCAL_DIR}")
print(f"  远程: {USER}@{HOST}:{REMOTE_DIR}")
print("=" * 50)

# 检查本地目录
if not os.path.exists(LOCAL_DIR):
    print(f"❌ 找不到本地项目目录: {LOCAL_DIR}")
    sys.exit(1)

# SSH连接
try:
    transport = paramiko.Transport((HOST, PORT))
    transport.connect(username=USER, password=PASSWORD)
    sftp = paramiko.SFTPClient.from_transport(transport)
except Exception as e:
    print(f"❌ SSH连接失败: {e}")
    sys.exit(1)

print("\n[1/3] 同步文件...")

# 前端文件
frontend_files = [
    ("static/index.html", "static/index.html"),
    ("static/css/style.css", "static/css/style.css"),
    ("static/js/app.js", "static/js/app.js"),
]

for local_rel, remote_rel in frontend_files:
    local_path = os.path.join(LOCAL_DIR, local_rel)
    remote_path = os.path.join(REMOTE_DIR, remote_rel)
    if os.path.exists(local_path):
        sftp.put(local_path, remote_path)
        print(f"  ✅ {local_rel}")
    else:
        print(f"  ⚠️  {local_rel} 不存在，跳过")

# 后端Python文件
import glob
backend_files = glob.glob(os.path.join(LOCAL_DIR, "backend", "*.py")) + \
                glob.glob(os.path.join(LOCAL_DIR, "backend", "*.txt"))

for local_path in backend_files:
    filename = os.path.basename(local_path)
    remote_path = os.path.join(REMOTE_DIR, "backend", filename)
    sftp.put(local_path, remote_path)
    print(f"  ✅ backend/{filename}")

sftp.close()
transport.close()

print("\n[2/3] 检测是否有依赖变更...")
needs_pip = False
requirements_local = os.path.join(LOCAL_DIR, "backend", "requirements.txt")
ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ssh.connect(HOST, PORT, USER, PASSWORD)

# 如果修改了requirements.txt则重新安装依赖
if os.path.exists(requirements_local):
    stdin, stdout, stderr = ssh.exec_command(
        f"cd {REMOTE_DIR}/backend && pip3 install -r requirements.txt --break-system-packages -q 2>&1 | tail -3",
        timeout=60
    )
    out = stdout.read().decode().strip()
    if out:
        print(f"  📦 依赖更新: {out}")

print("\n[3/3] 重启服务...")
stdin, stdout, stderr = ssh.exec_command("sudo systemctl restart worldcup 2>&1")
out = stdout.read().decode().strip()
err = stderr.read().decode().strip()
if err:
    print(f"  ⚠️ {err}")

time.sleep(2)

# 验证
stdin, stdout, stderr = ssh.exec_command("curl -s http://localhost:9133/api/health")
out = stdout.read().decode().strip()
if out:
    print(f"  ✅ 服务重启成功, 健康检查通过")
    print(f"  🌐 http://{HOST}:9133")
else:
    print(f"  ❌ 服务启动失败，请检查日志:")
    stdin, stdout, stderr = ssh.exec_command("sudo journalctl -u worldcup --no-pager -n 10")
    print(f"  {stdout.read().decode().strip()}")

ssh.close()
print("\n🎉 更新完成!")
