import AppellFF.AutoGreeneMcCarthy
import AppellFF.CharacterSums

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.mcCarthy2_greene_comparison {F : Type*} [Field F] [Fintype F] [Fintype (Character F)] (θ : AddChar F ℂ) (hp : θ.IsPrimitive) (ht : θ ≠ 1) (A B C : Character F) (hA : A ≠ 1) (hBC : B ≠ C) (x : F) : mcCarthy2 θ A B C x = (binom B C)⁻¹ * (q F / (q F - 1) * ∑ χ : Character F, binom (A * χ) χ * binom (B * χ) (C * χ) * χ x) := by
  classical
  have h := greene_mccarthy_general θ hp ht 1 A (fun _ : Fin 1 => B) (fun _ : Fin 1 => C) hA (fun _ => hBC) x
  simp only [Fin.prod_univ_one] at h
  rw [h]
  unfold mcCarthy2
  simp_rw [show (1 + 1 : ℕ) = 2 by decide, pow_two, character_neg_one_sq, mul_one]
  simp_rw [mul_assoc]
  ring
