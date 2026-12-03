import AppellFF.CharacterSums

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.character_minus_one_nonzero {F : Type*} [Field F] [Fintype F] (A : Character F) : A (-1) ≠ 0 := by
  intro h
  have hs := character_neg_one_sq A
  rw [h, zero_mul] at hs
  exact zero_ne_one hs
