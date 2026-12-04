import AppellFF
import Mathlib.NumberTheory.MulChar.Duality

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.character_cardinality {F : Type*} [Field F] [Fintype F] [Fintype (Character F)] : Fintype.card (Character F) = Fintype.card F - 1 := by
  classical
  simpa only [Nat.card_eq_fintype_card, Fintype.card_units] using MulChar.card_eq_card_units_of_hasEnoughRootsOfUnity F ℂ
