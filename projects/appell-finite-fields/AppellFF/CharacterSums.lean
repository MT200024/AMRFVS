import AppellFF

open scoped BigOperators
noncomputable section
namespace AppellFF
variable {F : Type*} [Field F] [Fintype F]

theorem sum_nontrivial_character (A : Character F) (hA : A ≠ 1) :
    (∑ x : F, A x) = 0 := by
  exact MulChar.sum_eq_zero_of_ne_one hA

theorem character_neg_one_sq (A : Character F) :
    A (-1) * A (-1) = 1 := by
  rw [← map_mul]
  simp

theorem q_ne_zero : q F ≠ 0 := by
  unfold q
  exact_mod_cast (Fintype.card_ne_zero : Fintype.card F ≠ 0)

end AppellFF
