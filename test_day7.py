import os
import sys

os.environ["LLM_MOCK"] = "1"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from proposal import build_proposal  # noqa: E402


def run(brief, location, budget):
    p = build_proposal(brief=brief, location=location)
    names = [i.name.lower() for i in p.line_items]
    item_sum = sum(int(i.price_min) for i in p.line_items)
    print(f"=== {location} | budget R{budget:,} ===")
    print(f"  currency={p.currency}  price_range={p.estimated_price_range}")
    print(f"  price_min={p.price_min} price_max={p.price_max}")
    print(f"  item_sum={item_sum}  total==budget: {item_sum == budget == p.price_min}")
    print(f"  items: {[(i.name, i.price_min) for i in p.line_items]}")
    has_menu = any("menu" in n for n in names)
    print(f"  has_menu_item: {has_menu}")
    return p


def check(name, p, budget, expect_items=None, no_menu=True):
    ok = True
    if p.currency != "ZAR":
        print(f"  FAIL {name}: currency={p.currency} (want ZAR)"); ok = False
    if p.price_min != budget or p.price_max != budget:
        print(f"  FAIL {name}: price {p.price_min}/{p.price_max} (want {budget})"); ok = False
    item_sum = sum(int(i.price_min) for i in p.line_items)
    if item_sum != budget:
        print(f"  FAIL {name}: item_sum {item_sum} (want {budget})"); ok = False
    if no_menu and any("menu" in i.name.lower() for i in p.line_items):
        print(f"  FAIL {name}: menu item leaked"); ok = False
    if expect_items:
        for kw in expect_items:
            if not any(kw in i.name.lower() for i in p.line_items):
                print(f"  FAIL {name}: missing item '{kw}'"); ok = False
    if ok:
        print(f"  PASS {name}")
    return ok


all_ok = True
p = run("Church website in Pretoria with R12,000 budget", "Pretoria", 12000)
all_ok &= check("church", p, 12000, expect_items=["giving", "events"], no_menu=True)

p = run("School website in Soweto with R18,000 budget", "Soweto", 18000)
all_ok &= check("school", p, 18000, expect_items=["course", "enrol"], no_menu=True)

p = run("E-commerce website in Cape Town with R20,000 budget", "Cape Town", 20000)
all_ok &= check("ecommerce", p, 20000, expect_items=["catalogue", "cart", "delivery"], no_menu=True)

print()
print("ALL PASS" if all_ok else "SOME FAILED")
sys.exit(0 if all_ok else 1)
