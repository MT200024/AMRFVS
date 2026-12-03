import AppellFF.AutoGreeneLower
import AppellFF.AutoBinomNonzero
import AppellFF.AutoCharNonzero
import AppellFF.CharacterSums

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.normalized_shifted_binom {F : Type*} [Field F] [Fintype F] (θ : AddChar F ℂ) (hp : θ.IsPrimitive) (ht : θ ≠ 1) (A B χ : Character F) (h : A ≠ B) : binom (A * χ) (B * χ) / binom A B = χ (-1) * (g θ (A * χ) / g θ A) * (g θ (B * χ)⁻¹ / g θ B⁻¹) := by
  have hn : A * B⁻¹ ≠ 1 := by
    intro he
    apply h
    calc
      A = (A * B⁻¹) * B := by group
      _ = B := by rw [he, one_mul]
  rw [shifted_binom_pair θ hp A B χ hn, binom_gauss_nontrivial θ hp A B hn]
  have hb : B (-1) ≠ 0 := character_minus_one_nonzero B
  have hq : q F ≠ 0 := q_ne_zero
  have ha := gauss_nonzero θ hp ht A
  have hi := gauss_nonzero θ hp ht B⁻¹
  have hg := gauss_nonzero θ hp ht (A * B⁻¹)
  have hm : (B * χ) (-1) = B (-1) * χ (-1) := by rfl
  rw [hm]
  field_simp [hb,hq,ha,hi,hg] <;> ring
