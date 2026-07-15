---
name: rational-lift
description: Lift modular BCJ solutions and sparse operator data to exact rational numbers using multiple primes, CRT, and rational reconstruction. Use when exact characteristic-zero solving is too costly, when coefficients are first discovered over finite fields, or when a reconstructed result needs independent-prime validation.
---

# Rational Lift

## Procedure

1. Use primes that avoid all declared denominators and known exceptional loci.
2. Freeze basis and pivot order; compare pivot profiles across primes before combining residues.
3. Accumulate Chinese-remainder moduli incrementally.
4. Apply rational reconstruction only when numerator and denominator bounds are supported by the modulus.
5. Require stabilization across additional primes not used in the reconstruction.
6. Substitute the lifted result into the original characteristic-zero equations whenever feasible.

## Certificates

Record prime list, skipped primes and reasons, pivot fingerprints, modulus size, reconstructed coefficients, stabilization history, and fresh-prime residuals.

Prime agreement is evidence, not by itself a theorem. Mark a result as reconstructed, validated, or fully verified according to the strongest check actually completed.
