import sys
import json
from proposal import build_proposal, ProposalError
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
        data = build_proposal(brief=brief, location=location, client_name=client_name)
    except ProposalError as e:
        print("Proposal error:", e)
        return
    except Exception as e:
        print("Unexpected error:", e)
        return
    print(data.model_dump_json(indent=2, ensure_ascii=False))
    save_proposal(data.model_dump(mode='json'), "outputs/latest.json")


if __name__ == "__main__":
    main()
