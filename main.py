import sys

from proposal import build_proposal
from utils import detect_currency, save_proposal


def main():
    print("Client name (optional):")
    client_name = sys.stdin.readline().strip()
    print("Location hint (optional):")
    location = sys.stdin.readline().strip()
    print("Paste client brief:")
    brief = sys.stdin.readline().strip()
    if not brief:
        print("Empty brief.")
        return
    currency = detect_currency(location + " " + brief)
    print(f"Detected currency: {currency}")
    data = build_proposal(brief, location, client_name)
    path = save_proposal(data, "day2-test.json")
    print(f"Saved to {path}")
    print(f"Price: {data.get('estimated_price_range')}")


if __name__ == "__main__":
    main()
