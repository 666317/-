"""测试自动比分获取器的搜索功能"""
import sys
sys.path.insert(0, "/home/ubuntu/worldcup2026/backend")

from auto_fetcher import _search_match, _check_and_update

# 测试搜索
print("=== 测试搜索 ===")
teams = [("荷兰", "瑞典"), ("德国", "科特迪瓦"), ("厄瓜多尔", "库拉索"), ("突尼斯", "日本")]
for h, a in teams:
    r = _search_match(h, a)
    print(f"{h} vs {a}: {r}")

print()
print("=== 测试自动检查 ===")
count = _check_and_update()
print(f"Updated: {count}")
