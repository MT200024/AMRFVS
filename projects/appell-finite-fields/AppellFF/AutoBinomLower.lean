import AppellFF.JacobiComplete
import AppellFF.CharacterSums

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.binom_trivial_lower {F : Type*} [Field F] [Fintype F] (A : Character F) (hA : A ≠ 1) : binom A 1 = -(q F)⁻¹ := by
  have hone : (1 : Character F) (-1) = 1 :=
    MulChar.one_apply (isUnit_iff_ne_zero.mpr (neg_ne_zero.mpr one_ne_zero))
  unfold binom
  rw [inv_one, hone, jacobi_comm A 1, jacobi_one_nontrivial A hA] <;> ring
