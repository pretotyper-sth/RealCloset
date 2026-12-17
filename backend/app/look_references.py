import json
import random
import threading
from collections import Counter, OrderedDict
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
    "walking step": "Walk diagonally toward the right edge of the photograph, chest in a slight three-quarter view. Look back to camera. Place the leading heel to the right, trailing heel lifted to the left, clear space between the shoes. Let the arms swing gently.",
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


# 정면 스냅의 손 위치가 비슷한 동작은 연속으로 뽑지 않는다.
# 같은 스냅을 다시 쓸 때는 손과 지지하는 발의 조합을 바꾼다.
_FRONT_VARIANTS = {
    "relaxed front stance": ("arms", "Let both arms hang straight with a small gap from the sides. Set feet hip-width apart and square the shoulders."),
    "casual front stance": ("pocket", "Rest the right thumb just inside the waistband at the side, left hand down, right foot planted slightly wider."),
    "one hand in pocket": ("pocket", "Keep the right hand in the pocket, left arm loose, weight on the left leg with the right heel lifted slightly."),
    "hands in pockets": ("pocket", "Rest both thumbs lightly at the side pocket openings, elbows close to the body, feet parallel and evenly spaced."),
    "relaxed pocket stance": ("pocket", "Keep the left fingertips at a side pocket, right hand low by the thigh, shift the left hip out slightly."),
    "hand behind neck": ("raised", "Rest the left hand at the nape, elbow pointing out. Right hand loose by the thigh, right foot forward a few inches."),
    "hand behind head": ("raised", "Brush back the hair above the right ear with the right fingertips. Let the left arm hang, feet level, chin down slightly."),
    "one hand at hip": ("hip", "Set the right palm on the side of the waist, elbow out, left hand down, left foot a small step out to the side."),
    "one hand on hip": ("hip", "Left hand just above the hip, elbow angled back, right arm straight. Keep weight over the right heel."),
    "one hand near lapel": ("collar", "Lightly touch the left collar edge with the left fingertips. Right arm down, chin level, left toe turned out."),
    "ankles crossed": ("stagger", "Place one foot just ahead of the other, ankles separate. Let the arms hang naturally and soften the forward knee."),
    "hand near hair": ("raised", "Tuck the hair near the left ear with the left hand, right arm down, right knee relaxed."),
    "hand resting by waist": ("hip", "Bend the right elbow back, fingertips at the side seam above the hip, left hand down, feet parallel."),
    "relaxed hip shift": ("arms", "Shift the pelvis slightly right, extend the left foot sideways with the toe turned out, hands open beside the thighs."),
    "one shoulder lowered": ("shoulder", "Ease the left shoulder down. Keep the right elbow slightly bent behind the waist and step the right foot forward a few inches."),
    "weight on one leg": ("stagger", "Stand on the right leg, left toe lightly touching the floor to the side. Keep the left shoulder low, arms relaxed."),
    "head tilted slightly": ("raised", "Tip the head subtly toward the right shoulder, right hand at the hairline, left hand beside the hip."),
    "soft weight shift": ("stagger", "Keep the weight on the left foot. Set the right foot diagonally forward, arms loose and shoulders level."),
}


def _front_deck(rows, previous):
    # 한 종류가 남은 수의 절반을 넘을 때에만 우선해서 끝까지 교차 배치한다.
    def family(label):
        return _FRONT_VARIANTS[label][0] if label in _FRONT_VARIANTS else label

    remaining = rows[:]
    _RANDOM.shuffle(remaining)
    order = []
    last = family(previous)
    counts = Counter(family(row["pose"]) for row in remaining)
    while remaining:
        common, count = counts.most_common(1)[0]
        required = common if count * 2 > len(remaining) else None
        selected = next((row for row in remaining if family(row["pose"]) != last
                         and (not required or family(row["pose"]) == required)), remaining[0])
        last = family(selected["pose"])
        counts[last] -= 1
        remaining.remove(selected)
        order.append(selected)
    return order[::-1]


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
        order, decks, previous, variants = _DECKS.pop(key, ([], {}, None, {}))
        group = _MANUAL_POSES.get(pose)
        if group not in groups:
            if not order:
                order = [g for g in groups for _ in range(_POSE_COUNTS[g])]
                _RANDOM.shuffle(order)
                if previous == "walk" and order[-1] == "walk" and len(order) > 1:
                    order[0], order[-1] = order[-1], order[0]
            group = order.pop()
        deck, last_pose = decks.get(group, ([], None))
        if not deck and group == "front":
            deck = _front_deck(groups[group], last_pose)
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
        label = reference["pose"]
        alternate = False
        if group == "front" and label in _FRONT_VARIANTS:
            alternate = variants[label] if label in variants else _RANDOM.choice((False, True))
            variants[label] = not alternate
        _DECKS[key] = (order, decks, group, variants)
        if len(_DECKS) > 256:
            _DECKS.popitem(last=False)
    direction = _FRONT_VARIANTS[label][1] if alternate else _STANCE.get(label, "Stand relaxed with a natural weight shift and hands apart.")
    note = _POSE_NOTES[group] + " " + direction
    if pose == "편안하게 기대기":
        note = "Lean comfortably to one side with a relaxed shoulder and both feet grounded."
    return {**reference, "path": REFERENCE_DIR / reference["file"], "group": group, "pose_note": note, "alternate": alternate}
