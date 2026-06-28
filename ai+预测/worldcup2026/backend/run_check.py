"""在服务器上运行自动获取器测试"""
import sys
sys.path.insert(0, "/home/ubuntu/worldcup2026/backend")

from auto_fetcher import _check_and_update
import logging
logging.basicConfig(level=logging.INFO, force=True)

print("Running auto-fetcher check...")
count = _check_and_update()
print("Updated:", count)

from worldcup_data import SCHEDULE
for m in SCHEDULE:
    if m.date == "2026-06-21":
        print(f"  {m.home_team} vs {m.away_team}: {m.status}, {m.home_score}-{m.away_score}")
