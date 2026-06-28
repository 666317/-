import paramiko, os, time

HOST = "106.54.233.214"
USER = "ubuntu"
PASSWORD = "Mqw200488"
REMOTE = "/home/ubuntu/worldcup2026"
LOCAL = "D:/download/ai+预测/worldcup2026"

transport = paramiko.Transport((HOST, 22))
transport.connect(username=USER, password=PASSWORD)
sftp = paramiko.SFTPClient.from_transport(transport)

files = [
    ("static/index.html", "/static/index.html"),
    ("static/css/style.css", "/static/css/style.css"),
    ("static/js/app.js", "/static/js/app.js"),
]

for local_rel, remote_rel in files:
    local_path = os.path.join(LOCAL, local_rel)
    remote_path = REMOTE + remote_rel
    sftp.put(local_path, remote_path)
    print("OK " + local_rel + " (" + str(os.path.getsize(local_path)) + " bytes)")

sftp.close()
transport.close()

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ssh.connect(HOST, 22, USER, PASSWORD, timeout=10)
ssh.exec_command("sudo systemctl restart worldcup 2>&1")
time.sleep(4)

stdin, stdout, stderr = ssh.exec_command("curl -s http://localhost:9133/api/health", timeout=10)
out = stdout.read().decode().strip()
if out:
    print("Service OK")
else:
    print("FAIL")
ssh.close()
print("Done!")
