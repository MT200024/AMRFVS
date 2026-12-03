import AppellFF.JacobiComplete
import AppellFF.CharacterSums

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.binom_trivial_trivial {F : Type*} [Field F] [Fintype F] : binom (1 : Character F) 1 = (q F - 2) / q F := by
  have hone : (1 : Character F) (-1) = 1 :=
    MulChar.one_apply (isUnit_iff_ne_zero.mpr (neg_ne_zero.mpr one_ne_zero))
  unfold binom
  rw [inv_one, hone, jacobi_one_one] <;> ring
