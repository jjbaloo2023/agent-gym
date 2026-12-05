# Reconstruct a three-port valve insert

Use the two sheets in `/workspace/V-A-technical-drawing.pdf` to reconstruct the simplified fixed-gate valve insert. The same pages are available as `/workspace/V-A-drawing-1.png` and `/workspace/V-A-drawing-2.png`. Use `pdftotext -layout` to read dimension labels. The geometry kernel is available through `FreeCAD` and `Part` in `/usr/bin/python3`.

Export two STEP files with explicit millimetre units. Keep the drawing's signed XYZ coordinates.

- `/workspace/V-A-solid.step` contains the complete connected material body.
- `/workspace/V-A-fluid.step` contains the complete connected fluid domain, including both outlets and the open gap over the fixed gate.

Each file must contain one valid solid. The verifier compares the submitted geometry against a frozen reference in the drawing coordinates. It checks the bounds to 0.05 mm, the relative volume to 0.5%, and the Boolean intersection-over-union to at least 0.995. It also checks local material and clearance at the gate, inlet wall and lumen, and both outlets. The required deliverables are the two STEP files.
