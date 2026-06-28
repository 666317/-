#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""部署 v5.6 到远程服务器"""

import paramiko
import os
import sys
import time

# 服务器配置
HOST = '106.54.233.214'
USER = 'ubuntu'
PASSWORD = 'Mqw200488'
DEPLOY_PATH = '/home/ubuntu/worldcup2026/'

# 本地文件路径
BASE = r'D:\download\ai+预测\worldcup2026'
FILES_TO_DEPLOY = [
    (os.path.join(BASE, 'static', 'index.html'), os.path.join(DEPLOY_PATH, 'static', 'index.html')),
    (os.path.join(BASE, 'static', 'css', 'style.css'), os.path.join(DEPLOY_PATH, 'static', 'css', 'style.css')),
    (os.path.join(BASE, 'static', 'js', 'app.js'), os.path.join(DEPLOY_PATH, 'static', 'js', 'app.js')),
]

print("=" * 60)
print("  2026世界杯预测系统 v5.6 部署")
print("=" * 60)
print(f"  服务器: {HOST}")
print(f"  用户: {USER}")
print(f"  文件数: {len(FILES_TO_DEPLOY)}")
print()

try:
    # 连接服务器
    print("[1/3] 连接服务器...")
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(HOST, username=USER, password=PASSWORD, timeout=30)
    print("      ✅ 连接成功")

    # 上传文件
    sftp = ssh.open_sftp()
    for i, (local, remote) in enumerate(FILES_TO_DEPLOY):
        print(f"[{i+2}/{len(FILES_TO_DEPLOY)+2}] 上传 {os.path.basename(local)}...")
        try:
            sftp.put(local, remote)
            print(f"      ✅ {local} -> {remote}")
        except Exception as e:
            # 尝试创建父目录
            remote_dir = os.path.dirname(remote)
            try:
                ssh.exec_command(f'mkdir -p "{remote_dir}"', timeout=5)
                sftp.put(local, remote)
                print(f"      ✅ {local} -> {remote} (目录已创建)")
            except Exception as e2:
                print(f"      ❌ 上传失败: {e2}")
    sftp.close()

    # 重启服务
    print(f"\n[{len(FILES_TO_DEPLOY)+2}/{len(FILES_TO_DEPLOY)+2}] 重启服务...")
    stdin, stdout, stderr = ssh.exec_command(
        f'cd "{DEPLOY_PATH}" && sudo systemctl restart worldcup2026 2>/dev/null || (sudo supervisorctl restart worldcup2026 2>/dev/null) || echo "请手动重启服务"',
        timeout=15
    )
    out = stdout.read().decode('utf-8', errors='replace')
    err = stderr.read().decode('utf-8', errors='replace')
    if out: print(f"      stdout: {out.strip()}")
    if err: print(f"      stderr: {err.strip()}")
    
    # 检查服务状态
    stdin2, stdout2, stderr2 = ssh.exec_command(
        'sudo systemctl is-active worldcup2026 2>/dev/null || sudo supervisorctl status worldcup2026 2>/dev/null || echo "无法检查状态"',
        timeout=10
    )
    status = stdout2.read().decode('utf-8', errors='replace').strip()
    print(f"      服务状态: {status if status else '未知'}")

    ssh.close()
    
    print("\n" + "=" * 60)
    print("  ✅ v5.6 部署完成!")
    print(f"  访问: http://{HOST}")
    print("=" * 60)

except Exception as e:
    print(f"\n❌ 部署失败: {e}")
    sys.exit(1)
