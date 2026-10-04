# Glossary — plain-English definitions

Grouped by topic. Each entry says what it is **and where it appears in this project**.

## Camera & geometry
| Term | Meaning | In this project |
|------|---------|-----------------|
| **ArUco marker** | A square black-and-white pattern designed to be detected quickly and give accurate corner positions | The 20 cm printed marker on the floor; dictionary `DICT_4X4_50`; `aruco_detector.py` |
| **Pose** | Where the camera is and which way it points (position + rotation) | `CameraPose` in `camera_pose.py` |
| **PnP (Perspective-n-Point)** | Solve the camera pose from known 3-D points and their 2-D image positions | `cv2.solvePnPGeneric` with the marker's 4 corners |
| **IPPE** | A PnP method specialised for flat (planar) objects; returns two candidate solutions | `SOLVEPNP_IPPE_SQUARE` |
| **Planar ambiguity** | A flat square seen in perspective has two near-identical camera poses (mirror twins) | Resolved by "camera must be above the floor" + lowest error |
| **Reprojection error** | Distance (px) between where the marker corners *appear* and where the solved pose says they should | Must be ≤ 4 px |
| **Intrinsics / focal length** | Camera internals: focal length in pixels and the image centre | Focal derived from field of view |
| **FOV (field of view)** | The angle the camera sees | EXIF-derived, else 65° across the long side |
| **EXIF** | Metadata in photos, including focal length | `lens_hfov_deg` reads `FocalLengthIn35mmFilm` |
| **35 mm-equivalent focal length** | Focal length normalised to a full-frame sensor so different phones are comparable | Converted using the 43.27 mm frame diagonal |
| **Homography** | A 3×3 matrix that maps points on one plane to another under perspective | Floor (X, Z) metres ↔ image pixels |
| **Horizon (row)** | The image row where the floor plane meets infinity; eye-level in the picture | From vanishing points; sets distances |
| **Vanishing point** | Where parallel lines in the room converge in the photo | RANSAC on line segments |
| **Metrology** | The science of measurement | `metrology.py`: tiered measurement of floor space |
| **Rectification** | Warping a perspective view into a true top-down view | Free mask → top-down raster |
| **World frame (glTF)** | Coordinates with +Y up, floor at y = 0, metres | Used so results drop straight into `<model-viewer>` |

## Classical vision
| Term | Meaning | In this project |
|------|---------|-----------------|
| **LSD / Hough** | Algorithms that detect straight line segments | Horizon-from-lines |
| **RANSAC** | Robust fitting: try random minimal guesses, keep the one most data agree with | Vanishing point; ignores clutter |
| **Canny / Sobel** | Edge detectors | `RoomAnalyser` |
| **Morphological open/close** | Erode-then-dilate (remove specks) / dilate-then-erode (fill pinholes) | Cleaning segmentation masks |
| **Connected components** | Grouping touching pixels into regions | Dropping tiny specks |
| **k-means** | Clustering into *k* groups | Room palette, product colour |
| **CIE Lab** | A colour space where distance ≈ perceived difference | Colour harmony and clash rules |
| **Distance transform** | For each free cell, distance to the nearest obstacle | Finds the most open point & clearance |
| **Occupancy grid** | A grid marking each cell free or blocked | 5 cm top-down floor grid |
| **Largest empty rectangle** | The biggest all-free axis-aligned rectangle | Decides what size fits |
| **Occlusion** | One object hiding another | Nearer objects drawn over the 3-D model |

## Machine learning
| Term | Meaning | In this project |
|------|---------|-----------------|
| **CNN** | Convolutional neural network | YOLO, MiDaS, ResNet |
| **Transformer** | Attention-based network | SegFormer, CLIP |
| **Object detection** | Find objects and their boxes | YOLOv8 |
| **Instance segmentation** | Pixel outline of each object | YOLOv8-seg polygons |
| **Semantic segmentation** | A class label for every pixel | SegFormer on ADE20K |
| **COCO** | Dataset of 80 everyday object classes | YOLO's vocabulary (no coffee table!) |
| **ADE20K** | Scene-parsing dataset with 150 classes incl. floor, rug, coffee table | SegFormer's vocabulary |
| **Monocular depth** | Depth from a single image | MiDaS (relative only) |
| **Inverse depth / disparity** | 1/depth; larger = nearer | MiDaS output |
| **Embedding** | A vector summarising an item's meaning/appearance | CLIP 512-d vectors |
| **Cosine similarity** | How aligned two vectors are (1 = same direction) | Style score |
| **CLIP** | Model trained on image-text pairs; shared image/text embedding space | Style similarity |
| **Zero-shot** | Using a model for a task without training it on that task | CLIP |
| **Transfer learning** | Reusing knowledge from a large pretrained model | All pretrained models |
| **Fine-tuning** | Further training a pretrained model on your data | ResNet18 classifier |
| **ResNet** | Residual network architecture | Furniture classifier (18 layers) |
| **Softmax** | Turns scores into probabilities | Classifier output |
| **LLM** | Large language model | Llama-4-Scout, gpt-oss-120b, Gemini |
| **Prompt / JSON mode** | Instructions to an LLM and a demand for structured output | Scene steps |
| **Preference learning** | Adapting rankings from user votes | Feedback loop |

## 3D & web
| Term | Meaning | In this project |
|------|---------|-----------------|
| **glTF / GLB** | Standard 3-D file format (binary single-file = GLB) | The 153 furniture models |
| **`<model-viewer>`** | Google web component that displays glTF | Scanner stage, View in 3D, thumbnails |
| **PBR / IBL** | Physically-based rendering / image-based lighting | Why thumbnails are viewer screenshots |
| **Orbit (theta/phi/radius)** | Spherical camera position around a target | `camera_pose` |
| **ES modules** | Native JavaScript `import`/`export` | Frontend structure |
| **CORS** | Browser rule on cross-origin requests | Frontend :5500 → backend :8000 |
| **sendBeacon** | Fire-and-forget request that survives page unload | Analytics events |
| **localStorage** | Per-browser key-value storage | Cart, theme |

## Backend & data
| Term | Meaning | In this project |
|------|---------|-----------------|
| **REST / JSON** | Resource-style HTTP API with JSON bodies | All `/api/*` |
| **ASGI / Uvicorn** | Python async web interface / its server | Runs FastAPI |
| **FastAPI / Pydantic** | Web framework / data-validation library | Routes and schemas |
| **Dependency injection (`Depends`)** | Framework supplies required objects to functions | Injecting `ImageProcessor` |
| **Lifespan** | Start-up/shutdown hook | Builds models once |
| **App factory** | Function that builds the app | `create_app()` |
| **ORM / SQLAlchemy** | Maps tables to Python classes | `db/models.py` |
| **JSONB / ARRAY** | PostgreSQL JSON and array column types | Order items, tags |
| **Transaction / row lock (`FOR UPDATE`)** | All-or-nothing DB change / block others editing a row | Stock safety |
| **State machine** | Allowed transitions between states | Order and payment status |
| **HMAC** | Keyed hash proving a message wasn't tampered with | Admin token |
| **Bearer token** | Credential sent in the `Authorization` header | Admin routes |
| **Constant-time comparison** | Compare secrets without timing leaks | `hmac.compare_digest` |
| **Graceful degradation / non-fatal** | Keep working at reduced quality instead of failing | Every ML step |
| **Lazy loading** | Load a heavy resource on first use | CLIP, SegFormer, MiDaS, YOLO |
| **COD** | Cash on delivery | Payment option |
| **NayaPay** | Pakistani digital wallet; payments verified manually by admin | Payment option |
