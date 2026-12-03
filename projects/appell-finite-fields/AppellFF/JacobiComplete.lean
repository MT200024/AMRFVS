import AppellFF.JacobiBasics

noncomputable section
namespace AppellFF
variable {F : Type*} [Field F] [Fintype F]

theorem jacobi_gauss_complete (θ : AddChar F ℂ) (hθ : θ.IsPrimitive)
    (hθ' : θ ≠ 1) (A B : Character F) :
    j A B = g θ A * g θ B / g θ (A * B) +
      (q F - 1) * B (-1) * charDelta (A * B) := by
  classical
  by_cases hab : A * B = 1
  · have hA : A = B⁻¹ := by
      calc
        A = (A * B) * B⁻¹ := by group
        _ = B⁻¹ := by rw [hab, one_mul]
    subst A
    have hp : B⁻¹ * B = 1 := inv_mul_cancel B
    rw [hp, trivial_gauss θ hθ']
    have hd : charDelta (1 : Character F) = 1 := by simp [charDelta]
    rw [hd, mul_one]
    by_cases hb : B = 1
    · subst B
      have hone : (1 : Character F) (-1) = 1 :=
        MulChar.one_apply (isUnit_iff_ne_zero.mpr (neg_ne_zero.mpr one_ne_zero))
      rw [inv_one, jacobi_one_one, trivial_gauss θ hθ', hone]
      ring
    · have hr := gauss_reflection θ hθ hθ' B
      simp only [charDelta, if_neg hb, mul_zero, sub_zero] at hr
      rw [jacobi_comm, jacobi_inverse B hb, mul_comm (g θ B⁻¹) (g θ B), hr]
      ring
  · rw [jacobi_nontrivial_product θ hθ A B hab]
    simp [charDelta, hab]
end AppellFF
