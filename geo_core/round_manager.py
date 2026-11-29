from __future__ import annotations

import time
from typing import Any

VALID_STATES = {"lobby", "in_round", "round_result", "unknown"}


class RoundManager:
    """Conservative game-state tracker. Unknown frames never clear round memory."""

    def __init__(self, session: dict[str, Any]):
        self.session = session
        self.session.setdefault("game_state", "unknown")
        self.session.setdefault("pending_game_state", "")
        self.session.setdefault("pending_state_count", 0)
        self.session.setdefault("game_round_number", 0)

    def observe(self, state: str, confidence: float = 0.0, game: str = "unknown", reason: str = "") -> dict[str, Any]:
        state = state if state in VALID_STATES else "unknown"
        confidence = max(0.0, min(1.0, float(confidence)))
        if game in {"tuxun", "geoguessr"}:
            self.session["game"] = game
        if state == "unknown" or confidence < 0.65:
            self.session["pending_game_state"] = ""
            self.session["pending_state_count"] = 0
            return {"accepted": False, "state": self.session.get("game_state", "unknown"), "reason": "low_confidence_or_unknown"}

        current = self.session.get("game_state", "unknown")
        if state == current:
            self.session["pending_game_state"] = ""
            self.session["pending_state_count"] = 0
            self.session["last_state_reason"] = reason[:500]
            self.session["last_state_at"] = time.time()
            return {"accepted": True, "state": current, "transition": False}

        pending = self.session.get("pending_game_state", "")
        count = int(self.session.get("pending_state_count", 0)) + 1 if pending == state else 1
        self.session["pending_game_state"] = state
        self.session["pending_state_count"] = count
        # Require two consistent model observations before changing lifecycle state.
        if count < 2:
            return {"accepted": True, "state": current, "transition": False, "pending": state, "confirmations": count}

        previous = current
        self.session["game_state"] = state
        self.session["pending_game_state"] = ""
        self.session["pending_state_count"] = 0
        self.session["last_state_reason"] = reason[:500]
        self.session["last_state_at"] = time.time()

        new_round = False
        if state == "in_round" and previous in {"unknown", "lobby", "round_result"}:
            self.start_new_round(game=game)
            new_round = True
        elif state == "in_round" and not self.session.get("round_id"):
            self.start_new_round(game=game)
            new_round = True
        return {"accepted": True, "state": state, "previous_state": previous, "transition": True, "new_round": new_round}

    def start_new_round(self, game: str = "unknown") -> None:
        self.session["game_round_number"] = int(self.session.get("game_round_number", 0)) + 1
        self.session["round_id"] = f"round-{int(time.time())}-{self.session['game_round_number']}"
        self.session["game"] = game if game in {"tuxun", "geoguessr"} else self.session.get("game", "unknown")
        self.session["started_at"] = time.time()
        self.session["evidence"] = []
        self.session["evidence_relations"] = []
        self.session["evidence_sequence"] = 0
        self.session["evidence_relation_sequence"] = 0
        self.session["round_frames"] = 0
