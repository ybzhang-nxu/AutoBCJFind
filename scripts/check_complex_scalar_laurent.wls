(* Independent Wolfram checker for the no-store complex scalar Laurent smoke. *)

ClearAll[parseInteger, parseRational, parseGaussian, numberString, complexPayload];

parseInteger[value_String] := Which[
  StringStartsQ[value, "-"], -FromDigits[StringDrop[value, 1]],
  StringStartsQ[value, "+"], FromDigits[StringDrop[value, 1]],
  True, FromDigits[value]
];

parseRational[value_Integer] := value;
parseRational[value_String] := Module[{pieces},
  pieces = StringSplit[value, "/"];
  If[Length[pieces] == 1,
    parseInteger[First[pieces]],
    If[Length[pieces] == 2,
      parseInteger[pieces[[1]]]/parseInteger[pieces[[2]]],
      $Failed
    ]
  ]
];

parseGaussian[value_String] := parseRational[value];
parseGaussian[value_Integer] := value;
parseGaussian[value_Association] :=
  parseRational[value["re"]] + I parseRational[value["im"]];

If[Length[$ScriptCommandLine] < 1, Exit[64]];
requestPath = Last[$ScriptCommandLine];
request = Quiet[Check[Import[requestPath, "RawJSON"], $Failed]];
If[request === $Failed || !AssociationQ[request], Exit[2]];

wp = request["working_precision"];
accuracyGoal = request["accuracy_goal"];
path = request["path"];
order = path["invariant_order"];
origin = AssociationThread[order, parseGaussian /@ path["euclidean_origin"]];
endpoint = AssociationThread[order, parseGaussian /@ path["endpoint"]];
eta = AssociationThread[order, parseRational /@ path["imaginary_lift_eta"]];

ClearAll[v, vp, continuedLog, z, zp, transportedDilog];
v[name_, x_] := (1 - x) origin[name] + x endpoint[name] +
  I eta[name] x (1 - x);
vp[name_, x_] := endpoint[name] - origin[name] + I eta[name] (1 - 2 x);
continuedLog[name_, x_, mu2_] := Log[I (-v[name, x])/mu2] - I Pi/2;
z[channel_, mass_, x_] := 1 - v[mass, x]/v[channel, x];
zp[channel_, mass_, x_] := -(
  vp[mass, x] v[channel, x] - v[mass, x] vp[channel, x]
  )/v[channel, x]^2;

integrationMesh = Range[0, 1, 1/16];
transportedDilog[channel_, mass_, mu2_] :=
  transportedDilog[channel, mass, mu2] = Module[{x, integrand, xspec},
    integrand = -(continuedLog[mass, x, mu2] -
        continuedLog[channel, x, mu2]) zp[channel, mass, x]/
      z[channel, mass, x];
    xspec = Prepend[integrationMesh, x];
    N[PolyLog[2, z[channel, mass, 0]], wp] +
      Quiet[NIntegrate[
        Evaluate[integrand], Evaluate[xspec],
        WorkingPrecision -> wp,
        AccuracyGoal -> accuracyGoal,
        PrecisionGoal -> accuracyGoal,
        MaxRecursion -> 40,
        Method -> "GlobalAdaptive"
      ]]
  ];

outputDigits = Min[60, Floor[wp/2]];
numberString[value_] := ToString[InputForm[N[value, outputDigits]]];
complexPayload[value_] := <|
  "re" -> numberString[Re[value]],
  "im" -> numberString[Im[value]]
|>;

evaluateJob[job_Association] := Module[
  {topology, names, mu2, coefficients, sName, tName, massName,
   s, t, mass, ls, lt, lm, scale, finite},
  topology = job["topology"];
  names = job["invariant_names"];
  mu2 = parseRational[job["mu_squared"]];
  If[topology === "bubble",
    sName = names[[1]];
    ls = continuedLog[sName, 1, mu2];
    coefficients = <|
      "-1" -> complexPayload[1],
      "0" -> complexPayload[2 - ls],
      "1" -> complexPayload[4 - 2 ls + ls^2/2]
    |>,
    If[topology === "one_mass_box",
      sName = names[[1]];
      tName = names[[2]];
      massName = names[[3]];
      s = v[sName, 1];
      t = v[tName, 1];
      mass = v[massName, 1];
      ls = continuedLog[sName, 1, mu2];
      lt = continuedLog[tName, 1, mu2];
      lm = continuedLog[massName, 1, mu2];
      scale = 2/(s t);
      finite = scale (ls lt - lm^2/2 -
          transportedDilog[sName, massName, mu2] -
          transportedDilog[tName, massName, mu2] - Pi^2/6);
      coefficients = <|
        "-2" -> complexPayload[scale],
        "-1" -> complexPayload[scale (lm - ls - lt)],
        "0" -> complexPayload[finite]
      |>,
      Return[$Failed]
    ]
  ];
  <|
    "ordinal" -> job["ordinal"],
    "job_id" -> job["job_id"],
    "topology" -> topology,
    "laurent_coefficients" -> coefficients
  |>
];

jobResults = Quiet[Check[evaluateJob /@ request["jobs"], $Failed]];
If[jobResults === $Failed || MemberQ[jobResults, $Failed], Exit[2]];
jobResults = SortBy[jobResults, #["ordinal"] &];

result = <|
  "ok" -> True,
  "backend" -> "WolframKernel",
  "backend_version" -> $Version,
  "working_precision" -> wp,
  "accuracy_goal" -> accuracyGoal,
  "process_limit" -> 2,
  "parallel_subkernels_started" -> 0,
  "canonical_output_order" -> "ascending_job_ordinal",
  "jobs" -> jobResults,
  "amplitude_target_read" -> False,
  "amplitude_assembled" -> False,
  "P5_claimed" -> False
|>;

Print[ExportString[result, "RawJSON", "Compact" -> True]];
Exit[0];
