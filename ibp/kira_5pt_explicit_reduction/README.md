# Kira five-point explicit same-D reduction

This Kira 3.1 project reduces the 21 unit-power same-dimensional scalar
integrals (one pentagon, five boxes, ten triangles, and five non-scaleless
bubbles) in the adjacent massless five-point family.  The pentagon target is
named `P5_sameD` by the certificate builder and must not be identified with
the canonical proposal's shifted-dimensional `P5_Dplus2` without a separate
dimension-recurrence certificate.

`jobs.yaml` runs initiation, triangular reduction, back substitution, and a
Mathematica-format export.  The repository verifier parses the exported
rules rather than inferring that a non-master triangle vanishes.
The export reconstructs the scale `s12` that Kira temporarily sets to one,
so every published coefficient is a generic homogeneous rational function
of all five adjacent invariants.
