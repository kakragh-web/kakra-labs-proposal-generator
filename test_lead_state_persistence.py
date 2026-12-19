import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import lead_state  # noqa: E402


def main():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    try:
        lead_state.DB_PATH = path
        lead_state.init_db()

        # Write a lead as if a brief just arrived.
        row = lead_state.upsert_lead(
            "15556336811",
            brief="Church in Pretoria, budget R12,000",
            stage="brief_complete",
            quote_amount="R12,000",
        )
        assert row["phone"] == "15556336811"
        assert row["stage"] == "brief_complete"
        assert row["brief"] == "Church in Pretoria, budget R12,000"

        # Simulate a Render restart: drop all in-memory state, open a brand
        # new connection to the same file, and read the lead back.
        lead_state.init_db()
        again = lead_state.get_lead("15556336811")
        assert again is not None, "lead did not survive reconnect"
        assert again["stage"] == "brief_complete"
        assert again["brief"] == "Church in Pretoria, budget R12,000"

        # Stage transition must also persist across reconnects.
        lead_state.set_stage("15556336811", "proposal_sent")
        after_stage = lead_state.get_lead("15556336811")
        assert after_stage["stage"] == "proposal_sent", after_stage

        # count_leads must see the persisted row.
        assert lead_state.count_leads() == 1

        print("Day 8 persistence test: PASS (write -> reconnect -> readback OK)")
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


if __name__ == "__main__":
    main()
