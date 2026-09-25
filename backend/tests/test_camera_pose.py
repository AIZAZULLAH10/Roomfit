"""
Camera pose recovery tests.

The pose is verified by round trip: place a synthetic camera at a known
position, project the marker's corners through it, then solve and check the
original position comes back. Anything wrong with the corner ordering, the
marker-to-world basis, or the planar-ambiguity choice shows up as a large
position error, so these assertions are tight on purpose.
"""

import math

import cv2
import numpy as np
import pytest

from app.cv.camera_pose import (
    MAX_CAMERA_HEIGHT_M,
    CameraPoseEstimator,
    estimate_horizon_row,
    _MARKER_TO_WORLD,
)

IMAGE_W, IMAGE_H = 1280, 853
HFOV_DEG = 65.0
MARKER_CM = 20.0

#: Marker corners in world metres: flat on the floor, centred on the origin,
#: ordered to match `CameraPoseEstimator._object_points` through the
#: marker->world basis change.
_S = MARKER_CM / 200.0
MARKER_WORLD = np.array(
    [[-_S, 0, -_S], [_S, 0, -_S], [_S, 0, _S], [-_S, 0, _S]], dtype=np.float32
)


def _camera_matrix() -> np.ndarray:
    focal = (IMAGE_W / 2) / math.tan(math.radians(HFOV_DEG) / 2)
    return np.array(
        [[focal, 0, IMAGE_W / 2], [0, focal, IMAGE_H / 2], [0, 0, 1]], dtype=float
    )


def _project_marker(cam_pos: np.ndarray, look_at=(0.0, 0.0, 0.0)) -> np.ndarray:
    """Image points of the marker as seen by a camera at `cam_pos`."""
    look_at = np.asarray(look_at, dtype=float)
    zc = look_at - cam_pos
    zc = zc / np.linalg.norm(zc)
    # Build a true rotation (det=+1). The intuitive "right = up x forward"
    # yields a reflection, which Rodrigues turns into a meaningless pose.
    xc = np.cross(zc, [0.0, 1.0, 0.0])
    xc = xc / np.linalg.norm(xc)
    yc = np.cross(zc, xc)
    rotation = np.vstack([xc, yc, zc])
    assert abs(np.linalg.det(rotation) - 1.0) < 1e-6

    rvec, _ = cv2.Rodrigues(rotation)
    tvec = (-rotation @ cam_pos).reshape(3, 1)
    points, _ = cv2.projectPoints(
        MARKER_WORLD, rvec, tvec, _camera_matrix(), np.zeros((4, 1))
    )
    return points.reshape(-1, 2).astype(np.float32)


@pytest.fixture
def estimator() -> CameraPoseEstimator:
    return CameraPoseEstimator(marker_size_cm=MARKER_CM, hfov_deg=HFOV_DEG)


@pytest.mark.parametrize(
    "cam_pos",
    [
        (0.0, 1.5, -2.5),    # dead centre: the IPPE symmetry degeneracy
        (1.2, 1.6, -2.0),
        (-1.5, 1.2, -1.8),
        (0.5, 2.2, -3.5),
        (2.0, 1.4, -1.0),
    ],
)
def test_recovers_known_camera_position(estimator, cam_pos):
    truth = np.array(cam_pos, dtype=float)
    pose = estimator.estimate(_project_marker(truth), (IMAGE_H, IMAGE_W))

    assert pose is not None, "no pose returned for a valid marker view"
    error = float(np.linalg.norm(np.array(pose.position) - truth))
    assert error < 0.01, f"position off by {error:.4f} m"
    assert pose.reprojection_error_px < 1.0
    assert pose.camera_height_m == pytest.approx(truth[1], abs=0.01)


def test_marker_to_world_is_a_rotation():
    """A reflection here would silently mirror every placement."""
    assert np.linalg.det(_MARKER_TO_WORLD) == pytest.approx(1.0)
    assert _MARKER_TO_WORLD @ _MARKER_TO_WORLD.T == pytest.approx(np.eye(3))


def test_marker_normal_maps_to_world_up():
    """The marker lies on the floor, so its normal must become +Y."""
    normal_world = _MARKER_TO_WORLD @ np.array([0.0, 0.0, 1.0])
    assert normal_world == pytest.approx(np.array([0.0, 1.0, 0.0]))


def test_orbit_matches_cartesian_position(estimator):
    """The orbit triple must describe the same point as `position`."""
    truth = np.array([1.2, 1.6, -2.0])
    pose = estimator.estimate(_project_marker(truth), (IMAGE_H, IMAGE_W))
    assert pose is not None

    theta = math.radians(pose.orbit_theta_deg)
    phi = math.radians(pose.orbit_phi_deg)
    r = pose.orbit_radius_m
    rebuilt = np.array(pose.target) + np.array(
        [r * math.sin(phi) * math.sin(theta),
         r * math.cos(phi),
         r * math.sin(phi) * math.cos(theta)]
    )
    assert rebuilt == pytest.approx(np.array(pose.position), abs=1e-6)


def test_floor_target_lies_on_the_floor(estimator):
    """A pixel low in frame must back-project onto y=0, in front of the camera."""
    truth = np.array([0.0, 1.5, -2.5])
    pose = estimator.estimate(
        _project_marker(truth),
        (IMAGE_H, IMAGE_W),
        target_image_point=(IMAGE_W / 2, IMAGE_H * 0.8),
    )
    assert pose is not None
    assert pose.target[1] == pytest.approx(0.0, abs=1e-9)
    # Nearer the camera than the marker at the origin.
    assert truth[2] < pose.target[2] < 0.0


def test_rejects_camera_below_the_floor(estimator):
    """The mirrored planar twin puts the camera underground — never accept it."""
    pose = estimator.estimate(
        _project_marker(np.array([0.0, -1.5, -2.5]), look_at=(0.0, 0.0, 0.0)),
        (IMAGE_H, IMAGE_W),
    )
    assert pose is None or pose.camera_height_m > 0


@pytest.mark.parametrize(
    "corners",
    [
        None,
        [[0, 0], [1, 1]],                                  # too few points
        [[0, 0], [0, 0], [0, 0], [0, 0]],                  # degenerate
        [[float("nan"), 0], [1, 0], [1, 1], [0, 1]],       # non-finite
        [[0, 0], [4, 0], [4, 4], [0, 4]],                  # far too small in frame
    ],
)
def test_malformed_markers_return_none_instead_of_raising(estimator, corners):
    assert estimator.estimate(corners, (IMAGE_H, IMAGE_W)) is None


def test_far_camera_is_rejected(estimator):
    """Guards against a near-horizon solve placing the camera absurdly far."""
    truth = np.array([0.0, MAX_CAMERA_HEIGHT_M + 5.0, -2.0])
    assert estimator.estimate(_project_marker(truth), (IMAGE_H, IMAGE_W)) is None


class TestAssumedPose:
    """Marker-free fallback: plausible geometry, never claimed as measured."""

    def test_is_tagged_as_assumed(self, estimator):
        pose = estimator.estimate_assumed((IMAGE_H, IMAGE_W), (IMAGE_W / 2, IMAGE_H * 0.85))
        assert pose is not None
        assert pose.source == "assumed"
        assert pose.camera_height_m == pytest.approx(1.5)

    def test_lower_target_means_nearer_camera(self, estimator):
        """Floor closer to the bottom of frame is closer to the photographer."""
        high = estimator.estimate_assumed((IMAGE_H, IMAGE_W), (IMAGE_W / 2, IMAGE_H * 0.65))
        low = estimator.estimate_assumed((IMAGE_H, IMAGE_W), (IMAGE_W / 2, IMAGE_H * 0.98))
        assert high is not None and low is not None
        assert low.orbit_radius_m < high.orbit_radius_m

    def test_lateral_offset_swings_the_bearing(self, estimator):
        """A target left of centre must place the camera to its right."""
        left = estimator.estimate_assumed((IMAGE_H, IMAGE_W), (IMAGE_W * 0.2, IMAGE_H * 0.85))
        right = estimator.estimate_assumed((IMAGE_H, IMAGE_W), (IMAGE_W * 0.8, IMAGE_H * 0.85))
        assert left is not None and right is not None
        assert left.position[0] > 0 > right.position[0]

    def test_target_above_horizon_has_no_floor_point(self, estimator):
        assert estimator.estimate_assumed((IMAGE_H, IMAGE_W), (IMAGE_W / 2, 5)) is None

    def test_explicit_horizon_is_honoured(self, estimator):
        """A lower horizon means a shallower view, so the floor reads further."""
        shallow = estimator.estimate_assumed(
            (IMAGE_H, IMAGE_W), (IMAGE_W / 2, IMAGE_H * 0.9), horizon_y=IMAGE_H * 0.48
        )
        steep = estimator.estimate_assumed(
            (IMAGE_H, IMAGE_W), (IMAGE_W / 2, IMAGE_H * 0.9), horizon_y=IMAGE_H * 0.2
        )
        assert shallow is not None and steep is not None
        assert steep.orbit_radius_m < shallow.orbit_radius_m

    def test_distance_is_clamped_near_the_horizon(self, estimator):
        """Just below the horizon the maths diverges; it must stay bounded."""
        pose = estimator.estimate_assumed(
            (IMAGE_H, IMAGE_W), (IMAGE_W / 2, IMAGE_H * 0.5 + 1), horizon_y=IMAGE_H * 0.5
        )
        assert pose is not None
        assert pose.orbit_radius_m < 10.0

    @pytest.mark.parametrize("bad", [(0, 0), (-10, 100)])
    def test_degenerate_image_shape_returns_none(self, estimator, bad):
        assert estimator.estimate_assumed(bad, (10, 20)) is None


def test_constructor_validates_arguments():
    with pytest.raises(ValueError):
        CameraPoseEstimator(marker_size_cm=0)
    with pytest.raises(ValueError):
        CameraPoseEstimator(hfov_deg=200)


class TestUprightFilter:
    """A height prior only holds while the object is standing up."""

    IMAGE = (720, 1280)

    def _person(self, w: float, h: float) -> dict:
        return {"label": "Person", "confidence": 0.9, "x": 100, "y": 300, "w": w, "h": h}

    def test_a_standing_person_is_used(self):
        row = estimate_horizon_row([self._person(90, 260)], self.IMAGE)
        assert row is not None

    def test_a_lying_person_is_ignored(self):
        """The real case: someone on a bed, detected 1.9x wider than tall."""
        assert estimate_horizon_row([self._person(481, 251)], self.IMAGE) is None

    def test_a_lying_person_does_not_drag_a_good_estimate(self):
        chair = {"label": "Chair", "confidence": 0.9, "x": 600, "y": 380, "w": 129, "h": 154}
        alone = estimate_horizon_row([chair], self.IMAGE)
        with_lier = estimate_horizon_row([chair, self._person(481, 251)], self.IMAGE)
        assert alone is not None
        assert with_lier == pytest.approx(alone, abs=1.0)

    def test_a_wide_sofa_is_still_accepted(self):
        """The filter must not reject furniture that is legitimately wide."""
        sofa = {"label": "Sofa / Couch", "confidence": 0.9, "x": 200, "y": 400, "w": 520, "h": 180}
        assert estimate_horizon_row([sofa], self.IMAGE) is not None
