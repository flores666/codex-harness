---
name: reference-to-3d
description: Reconstruct or refine a 3D model from reference images, turnarounds, or drawings in Blender via MCP. Use for image-to-3D modeling, matching proportions across views, or checking a GLB against references with orthographic renders and 50% overlays.
---

# Reference to 3D

Build one consistent model across all views. Follow the user's style, priorities, dimensions and format. Default to an editable Blender source and a self-contained GLB.
**Keep inaccessible interiors extremely low-poly**. Use simple shapes and basic materials to suggest visible features. Omit fine details, functional components, and geometry never visible from the gameplay camera.

## Reconstruct

1. Inspect each image at full size. Split sheets into labeled views. Record crop coordinates, orientation, ground line and shared landmarks. Use known dimensions to set scale in meters. Disclose assumptions about scale and unseen surfaces.
2. Connect through Blender MCP and verify with a Blender operation. Work in a fresh scene or a copy. Preserve the user's open scene, source images and unrelated files.
3. Block out the silhouette and major volumes. Check projections early, then refine openings, joints, thickness, small features and materials. Inspect a three-quarter view for gaps, floating parts and intersections.

## Compare and correct

- Match each reference with an orthographic camera. Align orientation, uniform scale and position using fixed landmarks. Save camera settings. For cutaways, hide only the obstructing components and record which ones.
- If the source shows perspective, retain the orthographic comparison and add a labeled perspective view when useful to distinguish projection differences from geometry errors. If drawings conflict, prioritize known dimensions and consistent views. Show the uniform-scale result and label any separately fitted aspect ratio.
- Overlay each render on its original reference at 50% opacity. Inspect both the clean render and the overlay at reference resolution. Compare dimensions, proportions, openings and structural details. Measure landmark offsets and, with reliable masks, silhouette overlap and contour error. Inspect internal features separately.
- Correct camera errors first. Then hold alignment fixed, revise geometry and re-render every affected view. Repeat until the visual comparison and requested tolerances pass. Identify unresolved discrepancies without claiming an unverified match.

## Verify and deliver

Exclude preview lights, cameras and references from the asset. Check the GLB for external buffer or image URIs. Validate it and re-import it in a clean scene. Check dimensions, axes, pivot, triangle count including instances, textures, materials and mesh integrity.

Render final comparisons from the re-imported export. Show the 50% overlays and link the model, clean renders and source. Report per-view measurements, validator results, assumptions and remaining differences.

## Local helpers

Set `S` to this skill's directory. Run jobs in a task-specific working directory.

If no Blender MCP tool is connected, [blender_mcp.py](scripts/blender_mcp.py) runs one reviewed, task-authored Blender Python script over private stdio MCP. Each call starts headless Blender with factory settings. Save and reopen the model between calls.

```bash
PY="${XDG_CACHE_HOME:-$HOME/.cache}/reference-to-3d/mcp/bin/python"
"$PY" "$S/scripts/blender_mcp.py" build.py
```

If the cached interpreter is missing, use an isolated Python environment with `mcp>=1.30,<2`. Set `BLENDER_BIN` to the Blender executable if neither PATH nor the environment contains it.

[compare.py](scripts/compare.py) blends aligned, equal-size images into a new PNG using Pillow. Match the background for transparent images. Omit `--masks` for overlay only.

```bash
python3 "$S/scripts/compare.py" ref.png render.png pass-01.png --background '#ffffff' --masks ref-mask.png render-mask.png
```

Use opaque grayscale masks with white foreground and black background. Export render alpha as grayscale. Inspect masks for shadows and missing parts. With NumPy and SciPy, the helper reports mask intersection over union, filled outer silhouette overlap, and symmetric mean and 95th-percentile edge gaps in pixels.
