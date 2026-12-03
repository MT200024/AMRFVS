import AppellFF.JacobiComplete
import AppellFF.CharacterSums

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.gauss_jacobi_product {F : Type*} [Field F] [Fintype F] (θ : AddChar F ℂ) (A B : Character F) (h : A * B ≠ 1) : g θ (A * B) * j A B = g θ A * g θ B := by
  exact jacobiSum_mul_nontrivial h θ
