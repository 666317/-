import paramiko
import time

HOST = '106.54.233.214'
PORT = 22
USER = 'ubuntu'
PASSWORD = 'Mqw200488'

print("连接服务器...")
ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ssh.connect(HOST, PORT, USER, PASSWORD, timeout=10)
print("已连接!")

# 1. 查找SSL错误来源
print("\n1. 查找SSL引用...")
stdin, stdout, stderr = ssh.exec_command("grep -rl 'server.crt' /www/server/ 2>/dev/null | head -5", timeout=10)
ssl_refs = stdout.read().decode().strip()
print(f"SSL refs: {ssl_refs or '(无)'}")

# 2. 查看vhost目录
print("\n2. vhost目录...")
stdin, stdout, stderr = ssh.exec_command("ls -la /www/server/panel/vhost/nginx/ 2>/dev/null", timeout=10)
print(stdout.read().decode() or "(空)")

# 3. 写入反向代理配置
config = """server {
    listen 80;
    server_name 106.54.233.214;
    
    location / {
        proxy_pass http://127.0.0.1:9133;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_connect_timeout 60s;
        proxy_read_timeout 120s;
        proxy_send_timeout 60s;
    }
}
"""
stdin, stdout, stderr = ssh.exec_command("sudo tee /www/server/panel/vhost/nginx/worldcup.conf", timeout=10)
stdin.write(config)
stdin.close()
print(f"配置写入: {stdout.read().decode().strip()[:50]}")

# 4. 测试nginx
print("\n3. nginx -t...")
stdin, stdout, stderr = ssh.exec_command("sudo nginx -t 2>&1", timeout=10)
result = stdout.read().decode()
err = stderr.read().decode()
print(result)
if err: print(f"stderr: {err}")

# 5. 重载nginx
print("\n4. reload nginx...")
stdin, stdout, stderr = ssh.exec_command("sudo nginx -s reload 2>&1", timeout=10)
r = stdout.read().decode()
e = stderr.read().decode()
print(r or e or "OK")

# 6. 验证
time.sleep(2)
print("\n5. 验证80端口代理:")
stdin, stdout, stderr = ssh.exec_command("curl -s http://localhost:80/ --max-time 5 | head -5", timeout=15)
body = stdout.read().decode().strip()
print(f"响应(前100字): {body[:100]}")

ssh.close()
print("\n完成!")
