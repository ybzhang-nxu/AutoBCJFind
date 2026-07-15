(* Independent FIRE 6.5.2 definition of the adjacent massless five-point family.
   This file generates its IBP system directly from propagators and momenta.
   It does not load Kira masters, equations, or reduction coefficients. *)

projectDirectory = DirectoryName[ExpandFileName[$InputFileName]];
firePrefix = Environment["FIRE6_PREFIX"];
If[firePrefix === $Failed || firePrefix === "",
  firePrefix = FileNameJoin[{$HomeDirectory, ".local", "opt", "fire-6.5.2"}]
];

Get[FileNameJoin[{firePrefix, "FIRE6.m"}]];

Internal = {ell};
External = {p1, p2, p3, p4};
Propagators = {
  -ell^2,
  -(ell + p1)^2,
  -(ell + p1 + p2)^2,
  -(ell + p1 + p2 + p3)^2,
  -(ell + p1 + p2 + p3 + p4)^2
};

(* p5 = -(p1+p2+p3+p4), all pi^2=0.  The five adjacent Mandelstam
   variables remain algebraically independent and are never assigned a
   numerical value during the symbolic production run. *)
Replacements = {
  p1^2 -> 0,
  p2^2 -> 0,
  p3^2 -> 0,
  p4^2 -> 0,
  p1 p2 -> s12/2,
  p2 p3 -> s23/2,
  p3 p4 -> s34/2,
  p1 p3 -> (s45 - s12 - s23)/2,
  p2 p4 -> (s51 - s23 - s34)/2,
  p1 p4 -> (s23 - s45 - s51)/2
};

PrepareIBP[];
SYMMETRIES = {};
Prepare[
  AutoDetectRestrictions -> True,
  LI -> True,
  PositiveIndices -> 5,
  Parallel -> True
];
SaveStart[FileNameJoin[{projectDirectory, "pentagon5"}]];

Put[
  <|
    "family" -> "pentagon_adjacent_5pt",
    "internal" -> Internal,
    "external" -> External,
    "propagators" -> Propagators,
    "replacements" -> Replacements,
    "positive_indices" -> 5,
    "source" -> "direct_FIRE_PrepareIBP"
  |>,
  FileNameJoin[{projectDirectory, "family_definition.m"}]
];

Print["FIRE5PT_PREPARE_OK"];
Quit[0];
