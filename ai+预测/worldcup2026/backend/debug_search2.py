"""深度调试搜索 - 查看Bing结果中的比分文本"""
import sys, re
sys.path.insert(0, "/home/ubuntu/worldcup2026/backend")

import urllib.request, urllib.parse

q = urllib.parse.quote("2026世界杯 荷兰 瑞典 比分")
url = "https://www.bing.com/search?q=" + q

req = urllib.request.Request(url, headers={
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
})
resp = urllib.request.urlopen(req, timeout=10)
html = resp.read().decode("utf-8", errors="ignore")

# 提取所有p标签内容
paragraphs = re.findall(r'<p[^>]*>(.*?)</p>', html, re.DOTALL)
print("=== <p> tags with scores ===")
for p in paragraphs:
    clean = re.sub(r'<[^>]+>', '', p).strip()
    if any(kw in clean for kw in ["荷兰", "瑞典", "比分", "进球", "球"]):
        if len(clean) > 20:
            print(f"  {clean[:200]}")

print()
# 提取所有标题
titles = re.findall(r'<h2>(.*?)</h2>', html, re.DOTALL)
print("=== <h2> titles ===")
for t in titles:
    clean = re.sub(r'<[^>]+>', '', t).strip()
    if "荷兰" in clean or "瑞典" in clean:
        print(f"  {clean[:200]}")

print()
# 在全文搜索比分模式 "X-Y" 或 "X:Y" 附近包含荷兰/瑞典的
scores = re.findall(r'[^。]*?(?:荷兰|瑞典).*?(\d+)[:-](\d+).*?(?:荷兰|瑞典)?[^。]*。', html)
print(f"=== Found {len(scores)} score contexts ===")
for s in scores[:10]:
    print(f"  {s}")
