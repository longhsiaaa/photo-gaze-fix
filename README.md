# photo-gaze-fix

An AI Agent Skill (compatible with Antigravity, Claude Code, Codex, and Cursor) for **zero-distortion eye-gaze and head-orientation correction** on portraits and multi-person group photos.

Instead of asking a generative image model to regenerate an entire group photo (which typically warps facial identity, distorts glasses, alters untouched people, and garbles background banner text), **`photo-gaze-fix`** follows a surgical **Crop -> High-Res Per-Face Edit -> Feathered Mask Composite -> Visual QA** pipeline.

---

## Demo (Before vs After)

### Close-up Comparison (4 faces edited independently — 0% face distortion)

![Close-up before and after comparison](assets/demo_closeup_before_after.jpg)

### Surgical Eye-Only Mask Placement

Only the pixels inside the two soft Gaussian-feathered eye ellipses are composited back onto the untouched original photo. Jawlines, smiles, teeth, noses, eyeglasses frames, hair, clothing, background text, and untouched people remain **100% original pixels**.

![Surgical eye-only mask check](assets/demo_mask_check.jpg)

### Full Group Photo (Before vs After)

| Before (Original) | After (`photo-gaze-fix`) |
|---|---|
| ![Before full group photo](assets/demo_before.jpg) | ![After full group photo](assets/demo_after.jpg) |

*Demo stock photo credit: Free to use under the [Pexels License](https://www.pexels.com/license/) — Photo by [fauxels on Pexels](https://www.pexels.com/photo/photo-of-people-standing-beside-blackboard-3184398/).*

---

## Key Features

- **Zero face morphing (`eye-only` mode):** When head yaw is within ~15 degrees and only the pupils look away, locks the entire face and composites only two feathered eye ellipses with local skin-ring tone matching.
- **Frontal-reference head turn (`head-turn` mode):** When a person's head is rotated 20–30 degrees off-axis, automatically looks for a real front-facing frame of the same person from sibling burst shots to ground facial proportions, blends a clean silhouette-covering head/neck mask (zero hair/chin ghosting), and performs skin-only RGB matching so colored walls never tint skin tones.
- **Glasses-safe & banner-safe:** Eyeglass frames, reflections, background signs, and untouched people stay 100% crisp and unaltered.
- **Lightweight pure-Python helper:** `scripts/gaze_composite.py` uses only `Pillow` and `numpy` (no OpenCV required) and works cleanly on Windows PowerShell, macOS, and Linux (UTF-8 BOM safe).

---

## Installation

Clone this skill into your agent's global skills folder:

### Antigravity / Codex / Cross-Agent (`~/.agents/skills`)
```bash
git clone https://github.com/longhsiaaa/photo-gaze-fix.git ~/.agents/skills/photo-gaze-fix
pip install -r ~/.agents/skills/photo-gaze-fix/requirements.txt
```

### Windows PowerShell
```powershell
git clone https://github.com/longhsiaaa/photo-gaze-fix.git "$HOME\.agents\skills\photo-gaze-fix"
pip install -r "$HOME\.agents\skills\photo-gaze-fix\requirements.txt"
```

### Antigravity Global Config (`~/.gemini/config/skills`)
```bash
git clone https://github.com/longhsiaaa/photo-gaze-fix.git ~/.gemini/config/skills/photo-gaze-fix
pip install -r ~/.gemini/config/skills/photo-gaze-fix/requirements.txt
```

---

## Usage

### 1. Trigger in Chat
Attach your photo(s) in Antigravity / Claude / Codex and ask:
- *"Use `/photo-gaze-fix` to make the two people on the far left and far right look straight at the camera without distorting their faces."*
- *"Dùng skill `photo-gaze-fix` chỉnh ánh mắt cho 2 người ngoài cùng 2 bên nhìn thẳng vào camera."*

If you have multiple burst shots from the same moment, upload them together — the agent will automatically use any front-facing frame as a ground-truth identity reference for `head-turn` cases.

### 2. Standalone CLI Helper (`scripts/gaze_composite.py`)

```bash
# Step 1: Crop high-res 1:1 face patches (840x840) and save boxes.json
python scripts/gaze_composite.py crop \
  --base path/to/group.jpg \
  --out scratch/ \
  --boxes scratch/in_boxes.json \
  --size 840

# Step 2: Check sub-pixel alignment (dx, dy) & eye diff clusters after AI edit
python scripts/gaze_composite.py detect \
  --scratch scratch/ \
  --edits scratch/edits.json

# Step 3: Surgically composite edited eyes/heads back onto untouched base photo
python scripts/gaze_composite.py composite \
  --base path/to/group.jpg \
  --scratch scratch/ \
  --config scratch/composite_config.json \
  --output output/group_gaze_fixed.jpg \
  --compare output/before_after_faces.jpg
```

---

## Repository Structure

```text
photo-gaze-fix/
├── SKILL.md                             # Agent workflow instructions (5-step pipeline)
├── scripts/
│   └── gaze_composite.py                # Crop, alignment detect, eye-only & head-turn compositor
├── assets/
│   ├── demo_before.jpg                  # Public Pexels sample (before)
│   ├── demo_after.jpg                   # Public Pexels sample (after)
│   ├── demo_closeup_before_after.jpg    # 4-face close-up comparison
│   └── demo_mask_check.jpg              # Eye-only elliptical mask visualization
├── requirements.txt                     # pillow, numpy
├── LICENSE                              # MIT License
└── README.md
```

---

## License

MIT License — see [LICENSE](LICENSE).
