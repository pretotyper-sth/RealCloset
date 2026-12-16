import json
import random
import threading
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path


REFERENCE_DIR = Path(__file__).resolve().parents[1] / "assets" / "look-references"
REFERENCE_REV = "studio-varied-v4-wm1"
_DECKS: OrderedDict = OrderedDict()
_DECK_LOCK = threading.Lock()
_RANDOM = random.SystemRandom()


@lru_cache(maxsize=1)
def reference_catalog() -> tuple[dict, ...]:
    path = REFERENCE_DIR / "catalog.json"
    if not path.is_file():
        return ()
    data = json.loads(path.read_text())
    return tuple(
        row for row in data["references"]
        if row.get("gender") in ("m", "f")
        and Path(row["file"]).name == row["file"]
        and (REFERENCE_DIR / row["file"]).is_file()
    )


# Twenty automatic looks per user and gender. Each group rotates independently.
_POSE_COUNTS = {"front": 16, "angle": 3, "walk": 1}
_POSE_NOTES = {
    "front": "Look toward the camera and keep the outfit front visible.",
    "angle": "Stand still at a slight three-quarter angle, face toward the camera, front of the outfit visible.",
    "walk": "Take a natural short walking step, keeping both shoes in frame and the face visible.",
}
# Match the selected pose instead of giving every front view the same stance.
_STANCE = {
    "looking off camera": "Turn slightly to the right, one hand in a pocket, weight on the back leg.",
    "looking down to the side": "Turn slightly to the left with one foot forward, arms loose and chin slightly lowered.",
    "quiet three-quarter stance": "Set one foot slightly back and let both arms hang away from the body.",
    "subtle three-quarter stance": "Angle one shoulder toward the lens, hand resting on the near hip.",
    "relaxed side stance": "Bend the forward knee slightly and rest the far hand near the waist.",
    "mid-step": "Step forward with the left foot, arms swinging naturally.",
    "walking three-quarter": "Step diagonally with the right foot, one hand near a pocket.",
    "walking step": "Walk toward the lens with a gentle arm swing.",
    "relaxed front stance": "Rest both arms by your sides, left foot turned slightly out, weight on the right leg.",
    "casual front stance": "Rest one thumb at a pocket opening, bend the opposite knee slightly.",
    "one hand in pocket": "Left hand in a trouser pocket, right arm down, left foot half a shoe ahead.",
    "hands in pockets": "Put both hands in side pockets with elbows angled outward. Stand comfortably with feet apart.",
    "relaxed pocket stance": "Hook both thumbs at pocket openings, weight on one leg, one knee loose.",
    "hand behind neck": "Raise the right elbow out to the side, right hand at the nape. Left arm down, weight on left leg.",
    "hand behind head": "One hand behind the head, elbow lifted outward, other hand at hip level. Angle one foot outward.",
    "one hand at hip": "Rest the left hand on the hip, elbow out, right arm relaxed. Put weight on the right leg.",
    "one hand on hip": "Rest the right hand on the hip, elbow out, left arm relaxed. Put weight on the left leg.",
    "one hand near lapel": "Right hand lightly holding the neckline, left arm hanging freely. Feet slightly apart.",
    "ankles crossed": "Cross the ankles loosely, toes apart and both shoes visible. Rest hands at the pockets.",
    "hand near hair": "Lift one hand toward the hair near the ear. Keep the other down. Relax the opposite knee.",
    "hand resting by waist": "Rest one hand near the side of the waist, other arm loose. Stand with staggered feet.",
    "relaxed hip shift": "Shift hips to the left, right knee soft, both arms slightly away from the sides.",
    "one shoulder lowered": "Drop the right shoulder, opposite hand at waist height, left foot slightly forward.",
    "weight on one leg": "Balance on the left leg, right foot resting lightly out to the side. Let arms hang loosely.",
    "head tilted slightly": "Tilt the head subtly toward one shoulder. One hand rests near the hip, legs relaxed.",
    "soft weight shift": "Shift weight onto the back foot, near foot turned out, hands relaxed at different heights.",
}


_MANUAL_POSES = {
    "자연스럽게 서 있기": "front",
    "한 걸음 걷기": "walk",
    "편안하게 기대기": "angle",
}


def _pose_group(pose: str) -> str:
    if pose in ("walking step", "mid-step", "walking three-quarter"):
        return "walk"
    if "three-quarter" in pose or "side" in pose or pose == "looking off camera":
        return "angle"
    return "front"


def choose_studio_reference(gender: str, user_id: str, pose: str = "") -> dict | None:
    groups = {}
    for row in reference_catalog():
        label = row.get("pose", "")
        if row["gender"] != gender or "crossed arms" in label or label == "checking a cuff":
            continue
        groups.setdefault(_pose_group(label), []).append(row)
    if not groups:
        return None
    key = (user_id, gender)
    with _DECK_LOCK:
        order, decks, previous = _DECKS.pop(key, ([], {}, None))
        group = _MANUAL_POSES.get(pose)
        if group not in groups:
            if not order:
                order = [g for g in groups for _ in range(_POSE_COUNTS[g])]
                _RANDOM.shuffle(order)
                if previous == "walk" and order[-1] == "walk" and len(order) > 1:
                    order[0], order[-1] = order[-1], order[0]
            group = order.pop()
        deck, last_pose = decks.get(group, ([], None))
        if not deck:
            deck = groups[group][:]
            _RANDOM.shuffle(deck)
        # Several photos can have the same pose, even within one shuffled deck.
        if deck[-1]["pose"] == last_pose:
            for i, candidate in enumerate(deck):
                if candidate["pose"] != last_pose:
                    deck[i], deck[-1] = deck[-1], deck[i]
                    break
        reference = deck.pop()
        decks[group] = (deck, reference["pose"])
        _DECKS[key] = (order, decks, group)
        if len(_DECKS) > 256:
            _DECKS.popitem(last=False)
    note = _POSE_NOTES[group] + " " + _STANCE.get(reference["pose"], "Follow the hand positions and stance of image 2.")
    if pose == "편안하게 기대기":
        note = "Lean comfortably to one side with a relaxed shoulder and both feet grounded."
    return {**reference, "path": REFERENCE_DIR / reference["file"], "group": group, "pose_note": note}
