# Coordinate frames — read before touching pose, free space or placement

Four frames are in play. Most geometry bugs in this project came from mixing them.

## 1. Image pixels
The **analysed** image: the upload resized to ≤ 1280 px wide. Every pixel coordinate from the backend
(`point_px`, `target_pixel_pct × image_size`, `/api/occlusion` x/y) is in this frame — never the
original upload's resolution, never screen pixels. The frontend converts pointer → fraction of the
stage → × `placement.image_size`.

## 2. Floor frame (what `floor_homography` maps)
`CameraPose.floor_homography`: floor `[X, Z, 1]` (metres) → image pixels. **It differs by pose source:**

| Pose | Floor frame | Camera position (`camera_floor_xyz`) | Handedness vs glTF |
|------|-------------|--------------------------------------|--------------------|
| `marker` | Marker world: origin at the marker, +Y up, axes follow how the marker was laid | solved `cam_pos` | right-handed (same) |
| `assumed` | Camera's own: origin under the camera, X right, Z ahead | `(0, h, 0)` | **left-handed (mirrored)** |

Re-aiming the camera at any floor point: `orbit = camera_floor_xyz - (X, 0, Z)`;
`theta = atan2(ox, oz)`, `phi = acos(oy / r)` — this reproduces the server's orbit exactly (tested).

## 3. View frame (what the free-space grid uses)
X across the picture, Z straight ahead, **measured from where the camera stands**.
`CameraPose.view_to_floor` (2×3 affine) maps view → floor; `None` means identity (assumed poses).
`view_to_pixels()` = floor homography after that affine.

Why it exists: the grid walks a fixed window "X ±4 m, Z 0.5–8 m". Measured from the *marker*,
that window began past the marker and skipped all floor between camera and marker (fixed 2026-10).
`FreeSpace.point_xz`, the debug grid and the exported `placement.grid` are all in the view frame.

## 4. glTF / `<model-viewer>` frame
Right-handed, +Y up; models face **+Z**. The camera orbits `camera-target` (the model origin = the floor
point the piece stands on): theta = azimuth from +Z, phi = from +Y, radius. A model's front shows at theta 0.

### Yaw
The stage turns the piece by adding `yawDeg` to the displayed theta (the photo does not move, so
turning the camera about the piece is indistinguishable from turning the piece).
- **Facing the camera:** start at `yaw = -theta` → displayed theta 0 → front on (`facingYawDeg`).
- **On the floor:** the footprint turns by `handedness × yaw` in the floor frame
  (`floorFrame.js` detects handedness from the homography). Get this sign wrong and collision is
  checked for a mirror-image of what is drawn.

## Units and tolerances
Metres in geometry, centimetres in the catalog (`width_cm` = across, `depth_cm` = away from camera),
grid cells 5 cm, safety margin 10 cm (client uses margin − half a cell because it samples cell centres).
`floor_to_pixels` returns NaN for points at/behind the camera plane (w ≤ 0).

## Placement data contract (`scene_analysis.placement`)
```
homography[3][3]   floor → pixels           view_to_floor[2][3]   view → floor
camera_xyz[3]      camera in floor frame    image_size [w, h]     analysed image
grid { origin_x, origin_z, cell_m, cols, rows, free_bits }   view frame, row = Z, col = X,
                                                             base64 np.packbits, MSB first
margin_m           clearance every footprint keeps
```
Null whenever `free_space` is null. Built by `free_space.placement_frame()`; read by `createFloorFrame()`.
