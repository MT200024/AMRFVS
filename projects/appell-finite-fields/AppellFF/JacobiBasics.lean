import AppellFF

noncomputable section
namespace AppellFF
variable {F : Type*} [Field F] [Fintype F]

theorem jacobi_one_one : j (1 : Character F) 1 = q F - 2 := by
  exact jacobiSum_one_one

theorem jacobi_one_nontrivial (B : Character F) (h : B ≠ 1) :
    j 1 B = -1 := by
  exact jacobiSum_one_nontrivial h

theorem jacobi_inverse (B : Character F) (h : B ≠ 1) :
    j B B⁻¹ = -B (-1) := by
  exact jacobiSum_nontrivial_inv h

theorem jacobi_nontrivial_product (θ : AddChar F ℂ) (hθ : θ.IsPrimitive)
    (A B : Character F) (h : A * B ≠ 1) :
    j A B = g θ A * g θ B / g θ (A * B) := by
  exact jacobiSum_eq_gaussSum_mul_gaussSum_div_gaussSum
    (by exact_mod_cast (Fintype.card_ne_zero : Fintype.card F ≠ 0)) h hθ

end AppellFF
