"""
Camera pose recovery for 3D furniture placement.
─────────────────────────────────────────────────────────────────────────────
`FloorMetrology` answers "how big is the free floor?" using an image->floor
homography. Standing a 3D mesh in the photo needs strictly more than that: the
camera's position and orientation relative to the floor plane, plus its focal
length, so the renderer can reproduce the original shot.

Both come from the same ArUco marker. Its four corners are a known-size planar
square, which is exactly the configuration cv2.SOLVEPNP_IPPE_SQUARE solves.

World frame (chosen to match glTF, so results drop straight into the viewer):
    +Y up, floor at y = 0, marker centred at the origin, metres.

Focal length is not recoverable from a single square, so it is assumed from a
typical phone horizontal FOV. Errors there tilt the apparent depth of the
scene; the FOV actually used is returned so the renderer can match it exactly,
which keeps the render self-consistent even when the assumption is off.

No function raises — a failed solve returns None and the caller falls back to
2D compositing, matching the non-fatal convention used across this project.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Any, Final, Literal, Sequence

import cv2
import numpy as np

logger = logging.getLogger(__name__)

#: Assumed horizontal field of view for a typical phone camera, in degrees.
#: Most phone main cameras sit between 60 and 70 degrees.
DEFAULT_HFOV_DEG: Final[float] = 65.0

#: A marker occupying less than this fraction of the image diagonal gives
#: corner-localisation noise too much leverage over the solved pose.
MIN_MARKER_DIAGONAL_RATIO: Final[float] = 0.04

#: Reject poses that put the camera below or barely above the floor plane —
#: physically implausible for a room photo and a reliable sign of a bad solve.
MIN_CAMERA_HEIGHT_M: Final[float] = 0.20
MAX_CAMERA_HEIGHT_M: Final[float] = 6.0

#: Reject absurd camera distances.
MAX_CAMERA_DISTANCE_M: Final[float] = 30.0

#: A pose whose marker corners reproject further than this is not trustworthy
#: enough to anchor a 3D render; the caller falls back to 2D compositing.
MAX_ACCEPTABLE_REPROJECTION_PX: Final[float] = 4.0

#: Marker frame -> world frame. The marker is solved lying in its own z = 0
#: plane (see `_object_points`); on the floor its normal points up and its
#: in-plane +Y points away from the camera. So (x, y, z)_marker becomes
#: (x, z, -y)_world, giving the glTF-style +Y-up frame with the floor at y = 0.
_MARKER_TO_WORLD: Final[np.ndarray] = np.array(
    [
        [1.0, 0.0, 0.0],
        [0.0, 0.0, 1.0],
        [0.0, -1.0, 0.0],
    ]
)


#: Camera height assumed when no marker is present — roughly chest height for
#: someone photographing a room with a phone.
ASSUMED_CAMERA_HEIGHT_M: Final[float] = 1.50

#: Clamp for the assumed-pose floor distance. Pixels close to the horizon
#: solve to enormous distances, which would shrink the model to nothing.
ASSUMED_MIN_DISTANCE_M: Final[float] = 0.8
ASSUMED_MAX_DISTANCE_M: Final[float] = 8.0

#: Downward tilt assumed when the horizon cannot be read from the image.
#: A level camera at chest height cannot see floor nearer than ~3.5 m, which
#: is far behind where room photos actually frame the floor; people tilt down.
ASSUMED_DOWNTILT_DEG: Final[float] = 12.0


#: A detection must be at least this tall in frame to give a usable horizon —
#: a few pixels of box error on a small object swings the estimate wildly.
MIN_HORIZON_OBJECT_PX: Final[float] = 40.0


#: Widest a detection may be, relative to its own height, and still be read as
#: standing on the floor at its full reference height.
#:
#: A height prior says "this object is 1.7 m tall", which is only true while it
#: is upright. A person lying on a bed is still detected as a person, and using
#: their 1.7 m height against a bbox that is really their *length* puts the
#: horizon hundreds of pixels wrong — and the horizon fixes the camera tilt,
#: which sets the distance to every patch of floor. Bounds are generous: they
#: exist to catch objects that are lying down or badly clipped, not to second-
#: guess viewing angle.
_MAX_UPRIGHT_ASPECT: Final[dict[str, float]] = {
    "person": 1.1,        # standing is ~0.35; anything squarer is sitting or lying
    "door": 1.0,          # a door is always taller than wide
    "refrigerator": 1.2,
    "chair": 1.6,
    "toilet": 1.6,
    "sofa / couch": 3.5,  # legitimately wide, but not unboundedly
    "dining table": 4.0,
}

#: Used for any height prior not named above.
_DEFAULT_MAX_UPRIGHT_ASPECT: Final[float] = 3.0


def _is_upright(label: str, box_w: float, box_h: float) -> bool:
    """Whether a detection's proportions are consistent with it standing."""
    if box_h <= 0:
        return False
    limit = _MAX_UPRIGHT_ASPECT.get(label, _DEFAULT_MAX_UPRIGHT_ASPECT)
    return (box_w / box_h) <= limit


def estimate_horizon_row(
    detected_objects: Sequence[dict],
    image_shape: tuple[int, int],
    camera_height_m: float = ASSUMED_CAMERA_HEIGHT_M,
) -> float | None:
    """
    Image row of the horizon, inferred from objects standing on the floor.

    For anything resting on the floor, the camera's eye level cuts its vertical
    extent in the same proportion as the camera height cuts its real height:

        y_horizon = y_base - (y_base - y_top) * (camera_height / object_height)

    An object exactly as tall as the camera is high therefore has its top
    *on* the horizon. Real heights come from the same priors `FloorMetrology`
    uses for contextual scale, so the two stay consistent.

    This matters because the horizon fixes the camera's tilt, and tilt is what
    decides how far away a patch of floor is. Assuming a fixed tilt is the
    dominant error in markerless placement; reading it off the image removes
    that guess. Returns None when nothing usable is visible.
    """
    try:
        from app.cv.metrology import LABEL_ALIASES, REFERENCE_PRIORS
    except Exception:
        return None

    image_h = float(image_shape[0])
    if image_h <= 0 or camera_height_m <= 0:
        return None

    estimates: list[tuple[float, float]] = []
    for obj in detected_objects or ():
        try:
            label = str(obj.get("label", "")).strip().lower()
            label = LABEL_ALIASES.get(label, label)
            prior = REFERENCE_PRIORS.get(label)
            if prior is None or prior.dimension != "height":
                continue

            box_h = float(obj.get("h", 0.0))
            box_w = float(obj.get("w", 0.0))
            y_top = float(obj.get("y", 0.0))
            if box_h < MIN_HORIZON_OBJECT_PX:
                continue
            if not _is_upright(label, box_w, box_h):
                logger.debug(
                    "Horizon: ignoring %s, %.2fx wider than tall — not standing.",
                    label, box_w / max(box_h, 1.0),
                )
                continue

            object_height_m = prior.size_cm / 100.0
            if object_height_m <= 0.05:
                continue

            y_base = y_top + box_h
            horizon = y_base - box_h * (camera_height_m / object_height_m)
            if not math.isfinite(horizon):
                continue
            # A horizon below the object's own base, or far off-frame, means
            # the detection or the prior is wrong for this scene.
            if horizon >= y_base or horizon < -image_h:
                continue

            confidence = float(obj.get("confidence", 0.5) or 0.5)
            # Objects shorter than the camera is high force the horizon to be
            # extrapolated beyond their own top, which multiplies any error in
            # the box by camera_height/object_height. Weight that sensitivity
            # down: a door is a far better witness than a chair.
            sensitivity = min(1.0, object_height_m / camera_height_m)
            estimates.append((horizon, prior.reliability * confidence * sensitivity))
        except Exception:
            continue

    if not estimates:
        return None

    rows = np.array([e[0] for e in estimates], dtype=float)
    weights = np.array([max(e[1], 1e-3) for e in estimates], dtype=float)
    horizon = float(np.average(rows, weights=weights))
    logger.info(
        "Horizon estimated at row %.1f from %d object(s) (spread %.1f px).",
        horizon, len(estimates), float(rows.max() - rows.min()) if len(rows) > 1 else 0.0,
    )
    return horizon


@dataclass
class CameraPose:
    """Solved camera pose, in the glTF-compatible world frame."""

    #: Camera position in world metres (+Y up, floor y=0).
    position: tuple[float, float, float]
    #: Point on the floor the furniture should stand on, world metres.
    target: tuple[float, float, float]
    #: Spherical form of `position` about `target`, for <model-viewer>.
    orbit_theta_deg: float
    orbit_phi_deg: float
    orbit_radius_m: float
    #: Vertical FOV the renderer must use to match the photo.
    fov_deg: float
    #: Camera height above the floor — useful for sanity display.
    camera_height_m: float
    #: Reprojection error of the marker corners, in pixels.
    reprojection_error_px: float
    #: The target as a fraction of image width/height. A renderer that centres
    #: the camera target in its viewport (as <model-viewer> does) must offset
    #: itself by this, or the furniture lands mid-frame instead of on the floor
    #: patch it was placed on.
    target_pixel_pct: tuple[float, float] = (0.5, 0.5)
    #: "marker" when solved from an ArUco marker, "assumed" when inferred from
    #: a standing-height camera. The frontend labels these differently, and
    #: only "marker" carries trustworthy metric geometry.
    source: Literal["marker", "assumed"] = "marker"
    #: 3x3 homography mapping a floor point ``[X, Z, 1]`` in world metres to
    #: image pixels. Both pose paths produce one, which is what lets the floor
    #: grid be drawn (and therefore checked) the same way for either.
    floor_homography: Any = None

    def floor_to_pixels(self, points_xz: np.ndarray) -> np.ndarray | None:
        """Project floor points (metres, Nx2 as X,Z) to image pixels.

        Points at or behind the horizon have no image position and come back
        as NaN rather than as a wild finite number.
        """
        if self.floor_homography is None:
            return None
        pts = np.asarray(points_xz, dtype=float).reshape(-1, 2)
        homogeneous = np.hstack([pts, np.ones((len(pts), 1))])
        projected = homogeneous @ np.asarray(self.floor_homography).T
        w = projected[:, 2:3]
        with np.errstate(divide="ignore", invalid="ignore"):
            pixels = projected[:, :2] / w
        pixels[np.abs(w[:, 0]) < 1e-9] = np.nan
        return pixels

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "position": list(self.position),
            "target": list(self.target),
            "target_pixel_pct": [round(v, 5) for v in self.target_pixel_pct],
            "orbit_theta_deg": round(self.orbit_theta_deg, 3),
            "orbit_phi_deg": round(self.orbit_phi_deg, 3),
            "orbit_radius_m": round(self.orbit_radius_m, 4),
            "fov_deg": round(self.fov_deg, 3),
            "camera_height_m": round(self.camera_height_m, 3),
            "reprojection_error_px": round(self.reprojection_error_px, 3),
        }


class CameraPoseEstimator:
    """Recovers camera pose from one floor-lying ArUco marker."""

    def __init__(
        self,
        marker_size_cm: float = 20.0,
        hfov_deg: float = DEFAULT_HFOV_DEG,
    ) -> None:
        if marker_size_cm <= 0:
            raise ValueError("marker_size_cm must be positive.")
        if not 10.0 < hfov_deg < 170.0:
            raise ValueError("hfov_deg must be a plausible field of view.")
        self._marker_size_m = float(marker_size_cm) / 100.0
        self._hfov_deg = float(hfov_deg)

    # ── Public API ────────────────────────────────────────────────────────

    def estimate(
        self,
        marker_corners: Sequence[Sequence[float]],
        image_shape: tuple[int, int],
        *,
        target_image_point: Sequence[float] | None = None,
    ) -> CameraPose | None:
        """
        Solve camera pose from a marker lying flat on the floor.

        Parameters
        ----------
        marker_corners
            Four ``[x, y]`` image points in cv2.aruco order (TL, TR, BR, BL).
        image_shape
            ``(height, width)`` of the image the corners were found in.
        target_image_point
            Optional ``[x, y]`` pixel where the furniture should stand. It is
            back-projected onto the floor plane to become the orbit target.
            Defaults to the marker centre (the world origin).

        Returns None when the pose cannot be trusted.
        """
        try:
            return self._estimate(marker_corners, image_shape, target_image_point)
        except Exception as exc:
            logger.warning("Camera pose estimation failed (non-fatal): %s", exc)
            return None

    def estimate_assumed(
        self,
        image_shape: tuple[int, int],
        target_image_point: Sequence[float],
        *,
        camera_height_m: float = ASSUMED_CAMERA_HEIGHT_M,
        horizon_y: float | None = None,
    ) -> CameraPose | None:
        """
        Pose for a photo with no marker, from one assumption plus the image.

        The only thing assumed is `camera_height_m`. The viewing angle comes
        from the horizon row: on a flat floor every floor pixel's depression
        below the horizon fixes its distance exactly, as
        ``distance = height * focal / (y - y_horizon)``. So the target pixel
        alone determines how far away that patch of floor is, and its
        horizontal offset the bearing — which is what makes the furniture sit
        at a believable size rather than a constant guessed distance.

        `horizon_y` should be the floor/wall boundary row when the caller knows
        it (the top of the floor mask is a good estimate). Without it a modest
        downward tilt is assumed, because a level camera at chest height cannot
        see floor closer than about 3.5 m — far behind where room photos
        actually frame it.

        The result is a plausible pose, not a measurement: `source` is tagged
        "assumed" so callers never present it as metric truth. Returns None if
        the target sits at or above the horizon, where no floor point exists.
        """
        try:
            image_h, image_w = int(image_shape[0]), int(image_shape[1])
            if image_h <= 0 or image_w <= 0:
                return None
            if camera_height_m <= 0:
                return None

            camera_matrix = self._camera_matrix(image_w, image_h)
            focal = float(camera_matrix[0, 0])
            cx, cy = float(camera_matrix[0, 2]), float(camera_matrix[1, 2])

            px = float(target_image_point[0])
            py = float(target_image_point[1])
            if not (math.isfinite(px) and math.isfinite(py)):
                return None

            if horizon_y is None or not math.isfinite(float(horizon_y)):
                horizon = cy - focal * math.tan(math.radians(ASSUMED_DOWNTILT_DEG))
            else:
                # Never let a bad mask put the horizon below the target.
                horizon = min(float(horizon_y), py - 1.0)

            # Camera coordinates: +X right, +Y down, +Z forward.
            below_horizon = (py - horizon) / focal
            if below_horizon <= 1e-6:
                logger.info("Assumed pose: target pixel is at or above the horizon.")
                return None

            depth = camera_height_m / below_horizon  # along +Z
            depth = max(ASSUMED_MIN_DISTANCE_M, min(depth, ASSUMED_MAX_DISTANCE_M))
            lateral = (px - cx) / focal * depth      # along +X

            # Camera sits opposite the target: negate to get target -> camera.
            offset = np.array([-lateral, camera_height_m, -depth])
            radius = float(np.linalg.norm(offset))
            if radius <= 1e-6:
                return None

            theta = math.degrees(math.atan2(float(offset[0]), float(offset[2])))
            phi = math.degrees(
                math.acos(max(-1.0, min(1.0, float(offset[1]) / radius)))
            )

            # Floor -> image for a level camera: a point at forward
            # distance Z and lateral X images at
            #     u = cx + f*X/Z,   v = horizon + f*height/Z
            # which is exactly this homography applied to [X, Z, 1].
            floor_h = np.array([
                [focal, cx, 0.0],
                [0.0, horizon, focal * camera_height_m],
                [0.0, 1.0, 0.0],
            ])

            return CameraPose(
                position=(float(offset[0]), float(offset[1]), float(offset[2])),
                target=(0.0, 0.0, 0.0),
                target_pixel_pct=(px / image_w, py / image_h),
                floor_homography=floor_h,
                orbit_theta_deg=theta,
                orbit_phi_deg=phi,
                orbit_radius_m=radius,
                fov_deg=self._vertical_fov_deg(image_w, image_h),
                camera_height_m=float(camera_height_m),
                reprojection_error_px=0.0,
                source="assumed",
            )
        except Exception as exc:
            logger.warning("Assumed pose estimation failed (non-fatal): %s", exc)
            return None

    def floor_point_from_pixel(
        self,
        pixel: Sequence[float],
        rvec: np.ndarray,
        tvec: np.ndarray,
        camera_matrix: np.ndarray,
    ) -> tuple[float, float, float] | None:
        """
        Back-project an image pixel onto the floor plane (y = 0).

        Casts the pixel's camera ray into world space and intersects it with
        the floor. Returns None when the ray runs parallel to the floor or
        points away from it — i.e. the pixel is at or above the horizon, where
        no floor intersection exists.
        """
        try:
            rotation, _ = cv2.Rodrigues(rvec)
            cam_pos = _MARKER_TO_WORLD @ (-rotation.T @ tvec).reshape(3)

            px = np.array([float(pixel[0]), float(pixel[1]), 1.0])
            ray_cam = np.linalg.inv(camera_matrix) @ px
            ray_world = _MARKER_TO_WORLD @ (rotation.T @ ray_cam.reshape(3, 1)).reshape(3)

            if abs(ray_world[1]) < 1e-9:
                return None
            t = -cam_pos[1] / ray_world[1]
            if t <= 0:
                return None

            hit = cam_pos + t * ray_world
            return (float(hit[0]), 0.0, float(hit[2]))
        except Exception:
            return None

    # ── Internals ─────────────────────────────────────────────────────────

    def _estimate(
        self,
        marker_corners: Sequence[Sequence[float]],
        image_shape: tuple[int, int],
        target_image_point: Sequence[float] | None,
    ) -> CameraPose | None:
        image_points = self._validate_corners(marker_corners, image_shape)
        if image_points is None:
            return None

        image_h, image_w = int(image_shape[0]), int(image_shape[1])
        camera_matrix = self._camera_matrix(image_w, image_h)
        dist_coeffs = np.zeros((4, 1))

        solved = self._solve_disambiguated(image_points, camera_matrix, dist_coeffs)
        if solved is None:
            return None
        rvec, tvec, cam_pos, error = solved

        target = (0.0, 0.0, 0.0)
        target_pixel_pct = (0.5, 0.5)
        if target_image_point is not None:
            hit = self.floor_point_from_pixel(
                target_image_point, rvec, tvec, camera_matrix
            )
            if hit is not None and self._target_is_plausible(hit, cam_pos):
                target = hit
                target_pixel_pct = (
                    float(target_image_point[0]) / image_w,
                    float(target_image_point[1]) / image_h,
                )

        theta, phi, radius = self._to_orbit(cam_pos, np.array(target))
        if radius <= 0:
            return None

        return CameraPose(
            position=(float(cam_pos[0]), float(cam_pos[1]), float(cam_pos[2])),
            target=target,
            target_pixel_pct=target_pixel_pct,
            floor_homography=self._floor_homography(rvec, tvec, camera_matrix),
            orbit_theta_deg=theta,
            orbit_phi_deg=phi,
            orbit_radius_m=radius,
            fov_deg=self._vertical_fov_deg(image_w, image_h),
            camera_height_m=float(cam_pos[1]),
            reprojection_error_px=error,
        )

    def _solve_disambiguated(
        self,
        image_points: np.ndarray,
        camera_matrix: np.ndarray,
        dist_coeffs: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, float] | None:
        """Solve the marker pose, resolving the planar two-fold ambiguity.

        A square viewed in perspective admits two poses that reproject almost
        identically — mirror twins about the marker plane. Which one OpenCV
        returns is not stable, and for a near-frontal view it often returns the
        twin that places the camera *below* the floor. Physicality decides:
        only one twin puts the camera above the floor plane.
        """
        best = self._best_plausible(
            image_points, camera_matrix, dist_coeffs, cv2.SOLVEPNP_IPPE_SQUARE
        )

        # IPPE becomes ill-conditioned when the marker projects to a near
        # perfectly symmetric quad (camera almost exactly on the marker's
        # centre line): both twins then reproject badly. The iterative solver
        # is slower but stays stable there, so it backstops that case.
        if best is None or best[3] > MAX_ACCEPTABLE_REPROJECTION_PX:
            fallback = self._best_plausible(
                image_points, camera_matrix, dist_coeffs, cv2.SOLVEPNP_ITERATIVE
            )
            if fallback is not None and (best is None or fallback[3] < best[3]):
                best = fallback

        if best is None:
            logger.info("Camera pose: no physically plausible PnP solution.")
            return None
        if best[3] > MAX_ACCEPTABLE_REPROJECTION_PX:
            logger.info(
                "Camera pose: best solution reprojects at %.1f px — too poor to trust.",
                best[3],
            )
            return None
        return best

    def _best_plausible(
        self,
        image_points: np.ndarray,
        camera_matrix: np.ndarray,
        dist_coeffs: np.ndarray,
        flag: int,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, float] | None:
        """Lowest-reprojection solution that puts the camera above the floor."""
        try:
            count, rvecs, tvecs, errors = cv2.solvePnPGeneric(
                self._object_points(),
                image_points,
                camera_matrix,
                dist_coeffs,
                flags=flag,
            )
        except cv2.error as exc:
            logger.info("Camera pose: solvePnPGeneric failed: %s", exc)
            return None

        best: tuple[np.ndarray, np.ndarray, np.ndarray, float] | None = None
        for i in range(count or 0):
            rvec, tvec = rvecs[i], tvecs[i]
            rotation, _ = cv2.Rodrigues(rvec)
            cam_pos = _MARKER_TO_WORLD @ (-rotation.T @ tvec).reshape(3)
            if not self._pose_is_plausible(cam_pos):
                continue
            error = float(np.asarray(errors[i]).ravel()[0])
            if best is None or error < best[3]:
                best = (rvec, tvec, cam_pos, error)
        return best

    def _floor_homography(
        self,
        rvec: np.ndarray,
        tvec: np.ndarray,
        camera_matrix: np.ndarray,
    ) -> np.ndarray | None:
        """Floor plane (world X, Z in metres) to image pixels.

        The solve is in the marker's frame, so a world floor point has to be
        carried back through the basis change first: world (X, 0, Z) is marker
        (X, -Z, 0). Only two of the rotation's columns survive, because the
        third multiplies the marker-frame z that is always zero on the floor.
        """
        try:
            rotation, _ = cv2.Rodrigues(rvec)
            basis = np.column_stack([rotation[:, 0], -rotation[:, 1], tvec.reshape(3)])
            homography = camera_matrix @ basis
            if not np.isfinite(homography).all():
                return None
            return homography
        except Exception:
            return None

    def _object_points(self) -> np.ndarray:
        """Marker corners in the MARKER's own frame, in metres.

        SOLVEPNP_IPPE_SQUARE requires a planar object lying in z = 0, with
        corners ordered counter-clockwise starting top-left as seen face-on.
        That is why the marker is not defined directly in the Y-up world frame:
        `_MARKER_TO_WORLD` converts the solved pose afterwards.
        """
        s = self._marker_size_m / 2.0
        return np.array(
            [
                [-s, +s, 0.0],
                [+s, +s, 0.0],
                [+s, -s, 0.0],
                [-s, -s, 0.0],
            ],
            dtype=np.float32,
        )

    def _camera_matrix(self, width: int, height: int) -> np.ndarray:
        focal = (width / 2.0) / math.tan(math.radians(self._hfov_deg) / 2.0)
        return np.array(
            [
                [focal, 0.0, width / 2.0],
                [0.0, focal, height / 2.0],
                [0.0, 0.0, 1.0],
            ],
            dtype=np.float64,
        )

    def _vertical_fov_deg(self, width: int, height: int) -> float:
        focal = (width / 2.0) / math.tan(math.radians(self._hfov_deg) / 2.0)
        return math.degrees(2.0 * math.atan((height / 2.0) / focal))

    def _validate_corners(
        self,
        marker_corners: Sequence[Sequence[float]],
        image_shape: tuple[int, int],
    ) -> np.ndarray | None:
        try:
            pts = np.asarray(marker_corners, dtype=np.float32).reshape(-1, 2)
        except Exception:
            logger.info("Camera pose: marker_corners were malformed.")
            return None
        if pts.shape[0] != 4 or not np.isfinite(pts).all():
            logger.info("Camera pose: expected 4 finite corners, got %s.", pts.shape)
            return None

        # A marker that is too small in frame makes the solve noise-dominated.
        image_h, image_w = float(image_shape[0]), float(image_shape[1])
        diagonal = math.hypot(image_w, image_h)
        spread = float(np.linalg.norm(pts.max(axis=0) - pts.min(axis=0)))
        if diagonal <= 0 or spread / diagonal < MIN_MARKER_DIAGONAL_RATIO:
            logger.info(
                "Camera pose: marker covers only %.1f%% of the image diagonal — "
                "too small for a stable pose.",
                100.0 * spread / diagonal if diagonal else 0.0,
            )
            return None

        # Degenerate (collinear) corners produce a meaningless solve.
        area = cv2.contourArea(pts.astype(np.float32))
        if area < 1.0:
            logger.info("Camera pose: marker corners are degenerate.")
            return None

        return pts

    def _reprojection_error(
        self,
        image_points: np.ndarray,
        rvec: np.ndarray,
        tvec: np.ndarray,
        camera_matrix: np.ndarray,
        dist_coeffs: np.ndarray,
    ) -> float:
        projected, _ = cv2.projectPoints(
            self._object_points(), rvec, tvec, camera_matrix, dist_coeffs
        )
        projected = projected.reshape(-1, 2)
        return float(np.mean(np.linalg.norm(projected - image_points, axis=1)))

    def _pose_is_plausible(self, cam_pos: np.ndarray) -> bool:
        if not np.isfinite(cam_pos).all():
            return False
        height = float(cam_pos[1])
        if not MIN_CAMERA_HEIGHT_M <= height <= MAX_CAMERA_HEIGHT_M:
            logger.info(
                "Camera pose: implausible camera height %.2f m — rejecting.", height
            )
            return False
        if float(np.linalg.norm(cam_pos)) > MAX_CAMERA_DISTANCE_M:
            logger.info("Camera pose: camera too far from marker — rejecting.")
            return False
        return True

    def _target_is_plausible(
        self, target: tuple[float, float, float], cam_pos: np.ndarray
    ) -> bool:
        """Guard against near-horizon pixels projecting to a distant floor point."""
        dx = target[0] - float(cam_pos[0])
        dz = target[2] - float(cam_pos[2])
        return math.hypot(dx, dz) <= MAX_CAMERA_DISTANCE_M

    def _to_orbit(
        self, cam_pos: np.ndarray, target: np.ndarray
    ) -> tuple[float, float, float]:
        """Convert a world camera position to <model-viewer> orbit angles.

        model-viewer's convention: theta is azimuth about +Y measured from +Z,
        phi is polar measured down from +Y, radius is distance to the target.
        """
        offset = cam_pos - target
        radius = float(np.linalg.norm(offset))
        if radius <= 1e-6:
            return (0.0, 0.0, 0.0)

        theta = math.degrees(math.atan2(float(offset[0]), float(offset[2])))
        phi = math.degrees(math.acos(max(-1.0, min(1.0, float(offset[1]) / radius))))
        return (theta, phi, radius)
