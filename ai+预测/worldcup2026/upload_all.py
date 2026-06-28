import paramiko, os, time

HOST = "106.54.233.214"
USER = "ubuntu"
PASSWORD = "Mqw200488"
REMOTE = "/home/ubuntu/worldcup2026"
LOCAL = "D:/download/ai+预测/worldcup2026"

transport = paramiko.Transport((HOST, 22))
transport.connect(username=USER, password=PASSWORD)
sftp = paramiko.SFTPClient.from_transport(transport)

for rel in ["backend/main.py", "backend/auto_fetcher.py"]:
    p = os.path.join(LOCAL, rel)
    sftp.put(p, REMOTE + "/" + rel)
    print("OK", rel, os.path.getsize(p), "bytes")
sftp.close()
transport.close()

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ssh.connect(HOST, 22, USER, PASSWORD, timeout=10)
ssh.exec_command("sudo systemctl restart worldcup 2>&1")
time.sleep(4)
stdin, stdout, stderr = ssh.exec_command("curl -s http://localhost:9133/api/health", timeout=10)
print("Service:", stdout.read().decode().strip()[:80])
ssh.close()
