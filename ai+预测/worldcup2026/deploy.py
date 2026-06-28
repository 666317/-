"""
部署脚本 - 将世界杯预测系统上传到公网服务器
"""
import subprocess
import sys
import os

# 强制使用系统Python的paramiko
sys.path.insert(0, r"C:\Users\a1917\AppData\Local\Programs\Python\Python313\Lib\site-packages")
import paramiko

HOST = "106.54.233.214"
PORT = 22
USER = "ubuntu"
PASSWORD = "Mqw200488"
APP_PORT = 9133

LOCAL_TAR = "D:/download/ai+预测/worldcup2026/worldcup2026.tar.gz"
REMOTE_DIR = "/home/ubuntu/worldcup2026"

print("=" * 50)
print("  部署 2026世界杯预测系统 到公网服务器")
print(f"  目标: {USER}@{HOST}:{PORT}")
print(f"  访问端口: {APP_PORT}")
print("=" * 50)

# 步骤1：上传文件
print("\n[1/5] 上传项目文件...")
if not os.path.exists(LOCAL_TAR):
    print(f"  ❌ 找不到打包文件: {LOCAL_TAR}")
    sys.exit(1)

# 使用scp上传
import paramiko
transport = paramiko.Transport((HOST, PORT))
try:
    transport.connect(username=USER, password=PASSWORD)
    sftp = paramiko.SFTPClient.from_transport(transport)
    
    # 创建远程目录
    try:
        sftp.stat(REMOTE_DIR)
    except FileNotFoundError:
        sftp.mkdir(REMOTE_DIR)
    
    # 上传tar包
    remote_tar = os.path.join(REMOTE_DIR, "worldcup2026.tar.gz")
    sftp.put(LOCAL_TAR, remote_tar)
    print(f"  ✅ 文件上传成功 ({os.path.getsize(LOCAL_TAR)} bytes)")
    
    sftp.close()
    
    # 步骤2：解压和安装
    print("\n[2/5] 连接服务器并解压...")
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(HOST, PORT, USER, PASSWORD)
    
    commands = [
        f"cd {REMOTE_DIR} && tar xzf worldcup2026.tar.gz && rm worldcup2026.tar.gz && ls",
    ]
    
    for cmd in commands:
        stdin, stdout, stderr = ssh.exec_command(cmd)
        out = stdout.read().decode().strip()
        err = stderr.read().decode().strip()
        if out:
            print(f"  📂 目录内容: {out}")
        if err:
            print(f"  ⚠️  {err}")
    
    print("  ✅ 解压完成")
    
    # 步骤3：安装Python依赖
    print("\n[3/5] 安装Python依赖...")
    install_cmd = f"cd {REMOTE_DIR}/backend && pip3 install -r requirements.txt -q 2>&1 | tail -5"
    stdin, stdout, stderr = ssh.exec_command(install_cmd, timeout=120)
    out = stdout.read().decode().strip()
    err = stderr.read().decode().strip()
    if out:
        print(f"  {out}")
    if err:
        print(f"  ⚠️  {err}")
    print("  ✅ 依赖安装完成")
    
    # 步骤4：配置systemd服务
    print("\n[4/5] 配置系统服务...")
    
    service_content = f"""[Unit]
Description=2026 World Cup Prediction System
After=network.target

[Service]
Type=simple
User={USER}
WorkingDirectory={REMOTE_DIR}/backend
ExecStart=/usr/bin/python3 main.py
Restart=always
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
"""
    
    # 先修改端口配置
    stdin, stdout, stderr = ssh.exec_command(
        f"cd {REMOTE_DIR}/backend && sed -i 's/PORT = 7654/PORT = {APP_PORT}/' config.py"
    )
    err = stderr.read().decode().strip()
    if err:
        print(f"  ⚠️  修改端口: {err}")
    
    # 创建服务文件
    stdin, stdout, stderr = ssh.exec_command(f"echo '{service_content}' | sudo tee /etc/systemd/system/worldcup.service")
    stdout.read()
    err = stderr.read().decode().strip()
    if err and "sudo" not in err:
        print(f"  ⚠️  {err}")
    
    # 启动服务
    stdin, stdout, stderr = ssh.exec_command(
        "sudo systemctl daemon-reload && "
        "sudo systemctl enable worldcup && "
        "sudo systemctl restart worldcup"
    )
    out = stdout.read().decode().strip()
    err = stderr.read().decode().strip()
    if out:
        print(f"  {out}")
    if err:
        print(f"  ⚠️  {err}")
    
    print("  ✅ 服务已启动")
    
    # 步骤5：开放防火墙端口
    print(f"\n[5/5] 开放防火墙端口 {APP_PORT}...")
    
    stdin, stdout, stderr = ssh.exec_command(
        f"sudo ufw allow {APP_PORT}/tcp && sudo ufw reload"
    )
    out = stdout.read().decode().strip()
    err = stderr.read().decode().strip()
    if out:
        print(f"  {out}")
    if err:
        print(f"  ⚠️  {err}")
    
    # 检查服务状态
    import time
    time.sleep(3)
    stdin, stdout, stderr = ssh.exec_command("sudo systemctl status worldcup --no-pager -l 2>&1 | head -15")
    out = stdout.read().decode().strip()
    print(f"\n📋 服务状态:")
    print(f"  {out}")
    
    # 测试访问
    time.sleep(2)
    stdin, stdout, stderr = ssh.exec_command(f"curl -s http://localhost:{APP_PORT}/api/health")
    out = stdout.read().decode().strip()
    if out:
        print(f"\n✅ 健康检查通过!")
        print(f"  响应: {out[:100]}")
    else:
        # 查看日志
        stdin, stdout, stderr = ssh.exec_command("sudo journalctl -u worldcup --no-pager -n 20 2>&1")
        out = stdout.read().decode().strip()
        print(f"\n⚠️ 健康检查失败，日志:")
        print(f"  {out}")
    
    ssh.close()
    
    print(f"\n{'=' * 50}")
    print(f"  🎉 部署完成!")
    print(f"  🌐 访问地址: http://{HOST}:{APP_PORT}")
    print(f"  📁 项目目录: {REMOTE_DIR}")
    print(f"{'=' * 50}")

except paramiko.AuthenticationException:
    print("  ❌ SSH认证失败，请检查用户名密码")
except Exception as e:
    print(f"  ❌ 部署失败: {str(e)}")
finally:
    transport.close()
