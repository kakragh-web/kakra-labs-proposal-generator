import sys
import json
from proposal import build_proposal
from utils import save_proposal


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
    try:
        data = build_proposal(brief, location)
    except Exception as e:
        print("Error:", e)
        return
    print(json.dumps(data, indent=2, ensure_ascii=False))
    save_proposal(data, "outputs/latest.json")


if __name__ == "__main__":
    main()
