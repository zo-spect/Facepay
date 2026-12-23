"""Gesture and palm confirmation recognizer interface with 21-point hand landmark analysis."""

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple


Point = Tuple[float, float, float]


def _dist2d(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _angle_cos(a: Point, b: Point, c: Point) -> float:
    """Return cosine of angle ABC in [-1, 1] using 2D coordinates."""
    v1x, v1y = a[0] - b[0], a[1] - b[1]
    v2x, v2y = c[0] - b[0], c[1] - b[1]
    n1 = math.hypot(v1x, v1y)
    n2 = math.hypot(v2x, v2y)
    if n1 == 0.0 or n2 == 0.0:
        return 0.0
    return max(-1.0, min(1.0, (v1x * v2x + v1y * v2y) / (n1 * n2)))


def _parse_landmarks(raw_landmarks: Sequence[Any]) -> Optional[List[Point]]:
    if not isinstance(raw_landmarks, (list, tuple)) or len(raw_landmarks) != 21:
        return None
    pts: List[Point] = []
    for lm in raw_landmarks:
        if isinstance(lm, dict):
            try:
                pts.append((float(lm["x"]), float(lm["y"]), float(lm.get("z", 0.0))))
            except (KeyError, TypeError, ValueError):
                return None
        elif isinstance(lm, (list, tuple)) and len(lm) >= 2:
            try:
                pts.append((float(lm[0]), float(lm[1]), float(lm[2]) if len(lm) >= 3 else 0.0))
            except (TypeError, ValueError):
                return None
        else:
            return None
    return pts


class GestureRecognizer:
    """Evaluates explicit user confirmation gestures (CONFIRM, CANCEL, UNKNOWN) and hand landmarks."""

    VALID_CONFIRM_GESTURES = {
        "THUMBS_UP",
        "PALM_HOLD",
        "OPEN_PALM",
        "VICTORY_SIGN",
        "OK_SIGN",
        "CONFIRM",
    }
    VALID_CANCEL_GESTURES = {"CLOSED_FIST", "FIST", "PALM_STOP", "SWIPE_CANCEL", "CANCEL"}

    SELECTABLE_GESTURES = ("OPEN_PALM", "THUMBS_UP", "CLOSED_FIST", "VICTORY_SIGN")

    GESTURE_SPECS: Dict[str, Dict[str, Any]] = {
        "OPEN_PALM": {
            "id": "OPEN_PALM",
            "name": "Open Palm",
            "short": "Start payment mode",
            "action": "START_PAYMENT",
            "hold_ms": 1500,
        },
        "THUMBS_UP": {
            "id": "THUMBS_UP",
            "name": "Thumbs Up",
            "short": "Confirm the selected action",
            "action": "CONFIRM_ACTION",
            "hold_ms": 1300,
        },
        "CLOSED_FIST": {
            "id": "CLOSED_FIST",
            "name": "Closed Fist",
            "short": "Cancel the operation",
            "action": "CANCEL_OPERATION",
            "hold_ms": 1200,
        },
        "VICTORY_SIGN": {
            "id": "VICTORY_SIGN",
            "name": "Peace Sign",
            "short": "Open transaction history",
            "action": "OPEN_HISTORY",
            "hold_ms": 1300,
        },
    }

    def normalize(self, gesture: str) -> str:
        val = str(gesture or "").strip().upper()
        if val == "PALM_HOLD":
            return "OPEN_PALM"
        if val == "FIST":
            return "CLOSED_FIST"
        if val == "PEACE_SIGN":
            return "VICTORY_SIGN"
        return val

    def recognize(self, frame: Dict[str, Any]) -> str:
        if "landmarks" in frame and frame["landmarks"] is not None:
            classified = self.classify_landmarks(frame["landmarks"])
            g = classified["gesture"]
            if g in self.VALID_CANCEL_GESTURES:
                return "CANCEL"
            if g in self.VALID_CONFIRM_GESTURES:
                return "CONFIRM"
            return "UNKNOWN"
        gesture = self.normalize(frame.get("gesture", ""))
        if gesture in self.VALID_CANCEL_GESTURES:
            return "CANCEL"
        if gesture in self.VALID_CONFIRM_GESTURES:
            return "CONFIRM"
        return "UNKNOWN"

    def matches_registered(
        self, submitted_gesture: str, registered_gesture: Optional[str]
    ) -> bool:
        sub = self.normalize(submitted_gesture)
        if sub not in self.VALID_CONFIRM_GESTURES:
            return False
        if not registered_gesture:
            return True
        return sub == self.normalize(registered_gesture)

    def analyze_fingers(self, pts: List[Point]) -> Dict[str, Any]:
        """Compute scale-invariant finger extension and curl states from 21 MediaPipe landmarks."""
        wrist = pts[0]
        palm_scale = max(0.04, _dist2d(wrist, pts[9]))

        def finger_state(mcp_idx: int, pip_idx: int, dip_idx: int, tip_idx: int) -> Tuple[bool, bool, float]:
            mcp, pip, dip, tip = pts[mcp_idx], pts[pip_idx], pts[dip_idx], pts[tip_idx]
            d_tip_w = _dist2d(wrist, tip)
            d_pip_w = _dist2d(wrist, pip)
            d_tip_m = _dist2d(mcp, tip)
            d_pip_m = _dist2d(mcp, pip)
            # Straight finger: angle at PIP close to 180° => cos close to -1.
            pip_cos = _angle_cos(mcp, pip, tip)
            extended = (
                d_tip_w > d_pip_w * 1.12
                and d_tip_m > d_pip_m * 1.12
                and pip_cos < -0.25
            )
            curled = (
                d_tip_w < d_pip_w * 1.14
                or d_tip_m < d_pip_m * 1.18
                or pip_cos > 0.05
            ) and not extended
            ratio = round(d_tip_w / max(0.01, d_pip_w), 3)
            return extended, curled, ratio

        idx_ext, idx_curled, idx_ratio = finger_state(5, 6, 7, 8)
        mid_ext, mid_curled, mid_ratio = finger_state(9, 10, 11, 12)
        ring_ext, ring_curled, ring_ratio = finger_state(13, 14, 15, 16)
        pinky_ext, pinky_curled, pinky_ratio = finger_state(17, 18, 19, 20)

        thumb_cmc, thumb_mcp, thumb_ip, thumb_tip = pts[1], pts[2], pts[3], pts[4]
        index_mcp, pinky_mcp = pts[5], pts[17]

        d_thumb_idx_mcp = _dist2d(thumb_tip, index_mcp) / palm_scale
        d_thumb_pinky_mcp = _dist2d(thumb_tip, pinky_mcp) / palm_scale
        d_thumb_ip_pinky = _dist2d(thumb_ip, pinky_mcp) / palm_scale
        d_thumb_tip_w = _dist2d(thumb_tip, wrist)
        d_thumb_ip_w = _dist2d(thumb_ip, wrist)
        thumb_cos = _angle_cos(thumb_mcp, thumb_ip, thumb_tip)

        thumb_ext = (
            d_thumb_idx_mcp > 0.44
            and d_thumb_pinky_mcp > d_thumb_ip_pinky * 0.94
            and d_thumb_tip_w > d_thumb_ip_w * 1.04
            and thumb_cos < -0.25
        )
        thumb_dy = thumb_tip[1] - thumb_mcp[1]
        thumb_dx = thumb_tip[0] - thumb_mcp[0]
        thumb_pointing_up = (
            thumb_tip[1] < thumb_ip[1] - 0.03 * palm_scale
            and thumb_dy < -0.18 * palm_scale
            and abs(thumb_dy) > abs(thumb_dx) * 0.55
            and thumb_tip[1] < index_mcp[1]
        )

        pinch_dist = _dist2d(thumb_tip, pts[8]) / palm_scale
        v_spread = _dist2d(pts[8], pts[12]) / palm_scale
        idx_tip_mcp = _dist2d(pts[8], index_mcp) / palm_scale
        avg_tip_y = (pts[8][1] + pts[12][1] + pts[16][1] + pts[20][1]) / 4.0

        return {
            "palm_scale": round(palm_scale, 4),
            "thumb": thumb_ext,
            "thumb_up": thumb_pointing_up,
            "index": idx_ext,
            "middle": mid_ext,
            "ring": ring_ext,
            "pinky": pinky_ext,
            "curled": {
                "index": idx_curled,
                "middle": mid_curled,
                "ring": ring_curled,
                "pinky": pinky_curled,
            },
            "metrics": {
                "pinch_dist": round(pinch_dist, 3),
                "v_spread": round(v_spread, 3),
                "thumb_idx_mcp": round(d_thumb_idx_mcp, 3),
                "idx_tip_mcp": round(idx_tip_mcp, 3),
                "avg_tip_above_wrist": round((wrist[1] - avg_tip_y) / palm_scale, 3),
                "ratios": {
                    "index": idx_ratio,
                    "middle": mid_ratio,
                    "ring": ring_ratio,
                    "pinky": pinky_ratio,
                },
            },
        }

    def classify_landmarks(self, raw_landmarks: Sequence[Any]) -> Dict[str, Any]:
        """Classify 21 MediaPipe hand landmarks into one of the 4 FacePay gestures or UNKNOWN."""
        pts = _parse_landmarks(raw_landmarks)
        if not pts:
            return {
                "gesture": "UNKNOWN",
                "confidence": 0.0,
                "fingers": None,
                "reason": "Expected 21 valid hand landmarks.",
            }

        state = self.analyze_fingers(pts)
        m = state["metrics"]
        c = state["curled"]

        # 1. OK_SIGN: thumb-index pinch circle + middle, ring, pinky extended
        if (
            m["pinch_dist"] < 0.38
            and m["idx_tip_mcp"] > 0.28
            and state["middle"]
            and state["ring"]
            and state["pinky"]
        ):
            conf = round(max(0.65, min(0.99, 1.0 - (m["pinch_dist"] / 0.65) * 0.35)), 3)
            return {
                "gesture": "OK_SIGN",
                "confidence": conf,
                "fingers": state,
                "reason": "Thumb and index form a circle with three fingers extended.",
            }

        # 2. THUMBS_UP: thumb pointing up & extended, all 4 other fingers curled
        if (
            state["thumb_up"]
            and m["thumb_idx_mcp"] > 0.42
            and c["index"]
            and c["middle"]
            and c["ring"]
            and c["pinky"]
        ):
            conf = round(max(0.68, min(0.99, 0.72 + min(m["thumb_idx_mcp"] - 0.42, 0.5) * 0.5)), 3)
            return {
                "gesture": "THUMBS_UP",
                "confidence": conf,
                "fingers": state,
                "reason": "Thumb pointing upward with other four fingers curled.",
            }

        # 3. VICTORY_SIGN: index + middle extended in a V, ring + pinky curled
        if (
            state["index"]
            and state["middle"]
            and c["ring"]
            and c["pinky"]
            and m["v_spread"] > 0.26
            and not (state["ring"] or state["pinky"])
        ):
            conf = round(max(0.66, min(0.99, 0.70 + min(m["v_spread"] - 0.26, 0.4) * 0.7)), 3)
            return {
                "gesture": "VICTORY_SIGN",
                "confidence": conf,
                "fingers": state,
                "reason": "Index and middle fingers extended in a V shape.",
            }

        # 4. OPEN_PALM: all 5 fingers open & upright, no pinch
        if (
            state["thumb"]
            and state["index"]
            and state["middle"]
            and state["ring"]
            and state["pinky"]
            and m["pinch_dist"] > 0.45
            and m["avg_tip_above_wrist"] > 0.35
        ):
            conf = round(max(0.70, min(0.99, 0.75 + min(m["pinch_dist"] - 0.45, 0.4) * 0.5)), 3)
            return {
                "gesture": "OPEN_PALM",
                "confidence": conf,
                "action": "START_PAYMENT",
                "fingers": state,
                "reason": "Open palm with all five fingers extended.",
            }

        # 5. CLOSED_FIST: all 4 main fingers curled and thumb NOT pointing straight up
        if (
            c["index"]
            and c["middle"]
            and c["ring"]
            and c["pinky"]
            and not state["thumb_up"]
            and m["thumb_idx_mcp"] < 0.56
        ):
            conf = round(max(0.70, min(0.98, 0.76 + max(0.0, 0.56 - m["thumb_idx_mcp"]) * 0.45)), 3)
            return {
                "gesture": "CLOSED_FIST",
                "confidence": conf,
                "action": "CANCEL_OPERATION",
                "fingers": state,
                "reason": "All fingers curled into a closed fist.",
            }

        return {
            "gesture": "UNKNOWN",
            "confidence": 0.0,
            "action": None,
            "fingers": state,
            "reason": "Hand detected, but pose does not match a valid FacePay gesture.",
        }

    def verify_gesture_landmarks(
        self, expected_gesture: str, raw_landmarks: Sequence[Any]
    ) -> Dict[str, Any]:
        expected = self.normalize(expected_gesture)
        result = self.classify_landmarks(raw_landmarks)
        detected = self.normalize(result["gesture"])
        allowed = set(self.SELECTABLE_GESTURES) | {"OK_SIGN"}
        matched = expected in allowed and detected == expected
        spec = self.GESTURE_SPECS.get(expected, {})
        return {
            "verified": matched,
            "expected": expected,
            "detected": detected,
            "action": spec.get("action") if matched else None,
            "confidence": result["confidence"],
            "reason": result["reason"],
        }
