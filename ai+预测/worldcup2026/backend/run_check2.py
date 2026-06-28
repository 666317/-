import sys
sys.path.insert(0, "/home/ubuntu/worldcup2026/backend")
from auto_fetcher import _check_and_update, _search_single_match
import logging
logging.basicConfig(level=logging.INFO)

# Test single match search
from worldcup_data import SCHEDULE
for m in SCHEDULE:
    if m.date == "2026-06-21" and m.status != "finished":
        print(f"Searching: {m.home_team} vs {m.away_team}")
        r = _search_single_match(m)
        print(f"  Result: {r}")

# Run full check
print("\nFull check:")
count = _check_and_update()
print(f"Updated: {count}")

# Show results
for m in SCHEDULE:
    if m.date == "2026-06-21":
        print(f"  {m.home_team} vs {m.away_team}: {m.status}, {m.home_score}-{m.away_score}")
