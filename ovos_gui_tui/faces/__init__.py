"""The faces. A face draws a ``Pose`` (face.py) on a canvas; it knows nothing about GUI-1 or time.

Faces are placed on visage's frame, 480 wide and 800 tall with y going down, as in
ovos-gui-web's face packs (docs/FACE_PACKS.md), so the numbers here are the same as
there. ``Place`` fits the part of the frame a face covers (its ``box``) into the
pixels the terminal has, without stretching.
"""
from .emkay import EmkayFace
from .mark1 import Mark1Face

FACES = {"emkay": EmkayFace, "mark1": Mark1Face}


class Place:
    """Frame coordinates to canvas pixels: ``box`` = (x, y, w, h) on the frame, fitted into width x height."""

    def __init__(self, box, width: int, height: int, margin: float = 0.06):
        bx, by, bw, bh = box
        self.k = min(width / bw, height / bh) * (1 - 2 * margin)
        self.ox = (width - bw * self.k) / 2 - bx * self.k
        self.oy = (height - bh * self.k) / 2 - by * self.k

    def x(self, fx: float) -> float:
        return self.ox + fx * self.k

    def y(self, fy: float) -> float:
        return self.oy + fy * self.k

    def s(self, length: float) -> float:
        return length * self.k
