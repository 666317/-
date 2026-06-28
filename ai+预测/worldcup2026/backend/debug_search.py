"""调试搜索功能"""
import sys
sys.path.insert(0, "/home/ubuntu/worldcup2026/backend")

import urllib.request, urllib.parse

# 测试Bing搜索
q = urllib.parse.quote("2026世界杯 荷兰 瑞典 比分 战报")
url = "https://www.bing.com/search?q=" + q + "&count=5"
print("URL:", url[:80])

try:
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    })
    resp = urllib.request.urlopen(req, timeout=10)
    html = resp.read().decode("utf-8", errors="ignore")
    print("Status:", resp.status)
    print("Length:", len(html))
    # 打印前面2000个字符看内容
    print("Content preview:")
    print(html[:2000])
except Exception as e:
    print("Error:", e)
