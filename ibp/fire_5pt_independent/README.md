# Independent FIRE five-point reduction

This project defines the adjacent massless one-loop five-point family directly
in `prepare.m`. It generates FIRE's IBP system from the five propagators and
the massless five-point scalar products. It never reads Kira equations,
master lists, or reduction coefficients during generation or reduction.

`targets.m` contains the 21 unit-power same-dimensional scalar candidates:
one pentagon, five boxes, ten triangles, and five non-scaleless bubbles.
`fire.config` asks FIRE 6.5.2 with the FLINT simplifier to reduce all of them.
The same-dimensional pentagon in this project is not the shifted-dimensional
pentagon in the proposed canonical exact-in-epsilon basis.

The generated `pentagon5.start` and `family_definition.m` are raw Wolfram/FIRE
outputs. The strict Python certificate builder hashes them and the raw FIRE
table before parsing any rank or reduction claim.
