import AppellFF.AutoCharacterCardinality

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.character_cardinality_complex {F : Type*} [Field F] [Fintype F] [Fintype (Character F)] : (Fintype.card (Character F) : ℂ) = q F - 1 := by
  rw [character_cardinality, Nat.cast_sub (Nat.one_le_iff_ne_zero.mpr Fintype.card_ne_zero)]
  simp [q]
