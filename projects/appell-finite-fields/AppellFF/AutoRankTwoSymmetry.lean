import AppellFF

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.mcCarthy2_swap {F : Type*} [Field F] [Fintype F] [Fintype (Character F)] (θ : AddChar F ℂ) (A B C : Character F) (x : F) : mcCarthy2 θ A B C x = mcCarthy2 θ B A C x := by
  classical
  unfold mcCarthy2
  congr 1
  apply Finset.sum_congr rfl
  intro χ hχ
  ring
