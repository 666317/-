import paramiko, os, time

HOST = "106.54.233.214"
USER = "ubuntu"
PASSWORD = "Mqw200488"
REMOTE = "/home/ubuntu/worldcup2026"
LOCAL = "D:/download/ai+预测/worldcup2026"

transport = paramiko.Transport((HOST, 22))
transport.connect(username=USER, password=PASSWORD)
sftp = paramiko.SFTPClient.from_transport(transport)

local = os.path.join(LOCAL, "backend/chat_service.py")
sftp.put(local, REMOTE + "/backend/chat_service.py")
print("OK " + str(os.path.getsize(local)) + " bytes")
sftp.close()
transport.close()

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ssh.connect(HOST, 22, USER, PASSWORD)
ssh.exec_command("sudo systemctl restart worldcup 2>&1")
time.sleep(3)

stdin, stdout, stderr = ssh.exec_command("curl -s http://localhost:9133/api/health")
out = stdout.read().decode().strip()
if out:
    print("Service OK - " + out)
else:
    print("FAIL")
ssh.close()
