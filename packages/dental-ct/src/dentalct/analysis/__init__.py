"""Measurements on top of the segmentation (all geometry, no extra models).

``analyze_case`` is the entry point; the modules hold the pieces:

* ``context``    - the volume, the label map and cached masks / distance maps;
* ``frame``      - occlusal planes, dental arches, midline, per-tooth local frames;
* ``teeth``      - axis, apices, crown tip, alveolar crest, CEJ estimate, lengths, angulation/torque,
                   root proximity and parallelism;
* ``bone``       - buccal/lingual bone thickness profiles, dehiscence/fenestration, movement envelope,
                   interdental crest and contact (black-triangle risk), bone level;
* ``structures`` - sinus and canal distances, third molars and impacted teeth, implant sites,
                   mini-screw sites, transverse widths, airway;
* ``findings``   - inventory, restorations, root-canal fillings, bone loss, review flags.
"""

from .pipeline import analyze_case  # noqa: F401
