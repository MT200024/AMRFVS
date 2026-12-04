import AppellFF.AutoTraceNontrivial
import Mathlib.FieldTheory.Finite.Trace

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.prime_field_trace_formula {F : Type*} [Field F] [Fintype F] [Fact (ringChar F).Prime] [Algebra (ZMod (ringChar F)) F] (a : F) : algebraMap (ZMod (ringChar F)) F (Algebra.trace (ZMod (ringChar F)) F a) = ∑ i ∈ Finset.range (Module.finrank (ZMod (ringChar F)) F), a ^ ((ringChar F) ^ i) := by
  simpa only [Nat.card_zmod] using FiniteField.algebraMap_trace_eq_sum_pow (ZMod (ringChar F)) F a
