"""Biometrics module implementing FaceRecognizer and LivenessDetector interfaces."""

import hashlib
import math
from typing import Any, Dict, List, Sequence

from app.config import FACE_MATCH_THRESHOLD, MIN_LIVENESS_SCORE


def _normalize_vector(vec: Sequence[float]) -> List[float]:
    norm = math.sqrt(sum(float(x) * float(x) for x in vec))
    if norm == 0.0:
        return [0.0 for _ in vec]
    return [round(float(x) / norm, 6) for x in vec]


def verify_face_entropy(embedding: Sequence[float]) -> bool:
    """Reject blank, uniform-color, or degenerate zero-variance face descriptors."""
    if not embedding or len(embedding) < 16:
        return False
    mean = sum(float(x) for x in embedding) / len(embedding)
    variance = sum((float(x) - mean) ** 2 for x in embedding) / len(embedding)
    return math.sqrt(variance) >= 0.015


class FaceRecognizer:
    """Generates normalized facial feature embeddings and compares via cosine similarity."""

    def generate_embedding(self, face_payload: Dict[str, Any]) -> List[float]:
        """Accept client-computed 64-d descriptor or frame digest and return a normalized 64-d vector."""
        descriptor = face_payload.get("descriptor")
        if isinstance(descriptor, list) and len(descriptor) >= 16:
            floats = [float(x) for x in descriptor[:64]]
            while len(floats) < 64:
                floats.append(0.0)
            return _normalize_vector(floats)

        # Deterministic fallback embedding from frame signature for camera-less demo mode.
        seed_text = str(face_payload.get("frame_signature") or face_payload.get("seed") or "default")
        raw: List[float] = []
        counter = 0
        while len(raw) < 64:
            digest = hashlib.sha256(f"{seed_text}:{counter}".encode("utf-8")).digest()
            for b in digest:
                raw.append((b - 127.5) / 127.5)
                if len(raw) == 64:
                    break
            counter += 1
        return _normalize_vector(raw)

    def compare(self, live_embedding: Sequence[float], stored_embedding: Sequence[float]) -> float:
        """Compute cosine similarity in [-1.0, 1.0]."""
        if not live_embedding or not stored_embedding or len(live_embedding) != len(stored_embedding):
            return 0.0
        dot = sum(float(a) * float(b) for a, b in zip(live_embedding, stored_embedding))
        norm_a = math.sqrt(sum(float(a) * float(a) for a in live_embedding))
        norm_b = math.sqrt(sum(float(b) * float(b) for b in stored_embedding))
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
        return round(dot / (norm_a * norm_b), 4)

    def is_match(self, similarity: float) -> bool:
        return similarity >= FACE_MATCH_THRESHOLD


class LivenessDetector:
    """Evaluates multi-frame server-side motion/variance indicators to detect spoofing."""

    def check(self, frames: Dict[str, Any]) -> Dict[str, Any]:
        spoof_flag = bool(frames.get("spoof_simulated", False))
        if spoof_flag:
            return {
                "passed": False,
                "liveness_score": 0.18,
                "reason": "Presentation attack detected (static photo/screen spoof check failed).",
            }

        descriptors = frames.get("frames_descriptors")
        if isinstance(descriptors, list) and len(descriptors) > 0:
            if len(descriptors) < 3:
                return {
                    "passed": False,
                    "liveness_score": 0.35,
                    "reason": "At least 3 multi-frame biometric captures are required for liveness.",
                }
            norm_frames = [
                _normalize_vector([float(v) for v in d[:64]])
                for d in descriptors
                if isinstance(d, list) and len(d) >= 16
            ]
            if len(norm_frames) < 3:
                return {
                    "passed": False,
                    "liveness_score": 0.3,
                    "reason": "Malformed multi-frame biometric descriptors.",
                }
            if not all(verify_face_entropy(f) for f in norm_frames):
                return {
                    "passed": False,
                    "liveness_score": 0.18,
                    "reason": "Blank or low-contrast frame rejected. Center face in good lighting.",
                }
            deltas: List[float] = []
            for idx in range(1, len(norm_frames)):
                diff = math.sqrt(
                    sum((a - b) ** 2 for a, b in zip(norm_frames[idx - 1], norm_frames[idx]))
                )
                deltas.append(diff)
            avg_delta = sum(deltas) / len(deltas)
            if avg_delta < 0.004:
                return {
                    "passed": False,
                    "liveness_score": round(0.25 + avg_delta * 10, 3),
                    "reason": "Static photo detected: no live micro-motion across captured frames.",
                }
            if avg_delta > 0.72:
                return {
                    "passed": False,
                    "liveness_score": 0.38,
                    "reason": "Scene jump detected across frames. Keep camera steady and repeat liveness check.",
                }
            computed = round(
                min(0.98, 0.70 + min(len(norm_frames), 6) * 0.04 + min(avg_delta * 1.4, 0.14)),
                3,
            )
            passed = computed >= MIN_LIVENESS_SCORE
            return {
                "passed": passed,
                "liveness_score": computed,
                "motion_delta": round(avg_delta, 4),
                "frame_count": len(norm_frames),
                "reason": "Server multi-frame liveness verified." if passed else "Liveness score below threshold.",
            }

        score = float(frames.get("liveness_score", 0.0))
        frame_count = int(frames.get("frame_count", 0))
        motion_delta = float(frames.get("motion_delta", 0.0))
        is_demo = bool(frames.get("demo_mode", False))

        if is_demo:
            computed = round(max(0.0, min(1.0, score if score > 0 else 0.91)), 3)
            passed = computed >= MIN_LIVENESS_SCORE and frame_count >= 2
            return {
                "passed": passed,
                "liveness_score": computed,
                "reason": "Demo liveness verified." if passed else "Insufficient demo frames.",
            }

        if frame_count < 2 or (motion_delta > 0 and motion_delta < 0.005):
            return {
                "passed": False,
                "liveness_score": 0.25,
                "reason": "Insufficient live motion/frame depth for liveness.",
            }

        computed = score if score > 0 else min(0.96, 0.55 + (min(frame_count, 5) * 0.06) + min(motion_delta, 0.2))
        computed = round(max(0.0, min(1.0, computed)), 3)
        passed = computed >= MIN_LIVENESS_SCORE and frame_count >= 2
        reason = "Liveness verified." if passed else "Insufficient live motion/frame depth for liveness."
        return {"passed": passed, "liveness_score": computed, "reason": reason}
