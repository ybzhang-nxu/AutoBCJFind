<|"family" -> "pentagon_adjacent_5pt", "internal" -> {ell},
 "external" -> {p1, p2, p3, p4}, "propagators" ->
  {-ell^2, -ell^2 - 2*ell*p1 - p1^2, -ell^2 - 2*ell*p1 - p1^2 - 2*ell*p2 -
    2*p1*p2 - p2^2, -ell^2 - 2*ell*p1 - p1^2 - 2*ell*p2 - 2*p1*p2 - p2^2 -
    2*ell*p3 - 2*p1*p3 - 2*p2*p3 - p3^2, -ell^2 - 2*ell*p1 - p1^2 -
    2*ell*p2 - 2*p1*p2 - p2^2 - 2*ell*p3 - 2*p1*p3 - 2*p2*p3 - p3^2 -
    2*ell*p4 - 2*p1*p4 - 2*p2*p4 - 2*p3*p4 - p4^2},
 "replacements" -> {p1^2 -> 0, p2^2 -> 0, p3^2 -> 0, p4^2 -> 0,
   p1*p2 -> s12/2, p2*p3 -> s23/2, p3*p4 -> s34/2,
   p1*p3 -> (-s12 - s23 + s45)/2, p2*p4 -> (-s23 - s34 + s51)/2,
   p1*p4 -> (s23 - s45 - s51)/2}, "positive_indices" -> 5,
 "source" -> "direct_FIRE_PrepareIBP"|>
