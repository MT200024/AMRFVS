import Mathlib

open scoped BigOperators
noncomputable section

namespace AppellFF
variable {F : Type*} [Field F] [Fintype F]
abbrev Character (F : Type*) [Field F] := MulChar F ℂ

def q (F : Type*) [Fintype F] : ℂ := Fintype.card F
def g (θ : AddChar F ℂ) (χ : Character F) : ℂ := gaussSum χ θ
def j (A B : Character F) : ℂ := jacobiSum A B
def binom (A B : Character F) : ℂ := B (-1) / q F * j A B⁻¹

def charDelta (A : Character F) : ℂ := by
  classical
  exact if A = 1 then 1 else 0

def fieldDelta (x : F) : ℂ := by
  classical
  exact if x = 0 then 1 else 0

theorem trivial_gauss (θ : AddChar F ℂ) (hθ : θ ≠ 1) :
    g θ (1 : Character F) = -1 := by
  exact gaussSum_one_left hθ

theorem gauss_nonzero (θ : AddChar F ℂ) (hθ : θ.IsPrimitive)
    (hθ' : θ ≠ 1) (χ : Character F) : g θ χ ≠ 0 := by
  by_cases h : χ = 1
  · rw [h, trivial_gauss θ hθ']
    norm_num
  · exact gaussSum_ne_zero_of_nontrivial
      (by exact_mod_cast (Fintype.card_ne_zero : Fintype.card F ≠ 0)) h hθ

theorem inverse_additive_product (θ : AddChar F ℂ) (hθ : θ.IsPrimitive)
    (χ : Character F) (hχ : χ ≠ 1) :
    g θ χ * g θ⁻¹ χ⁻¹ = q F := by
  exact gaussSum_mul_gaussSum_eq_card hχ hθ

theorem jacobi_comm (A B : Character F) : j A B = j B A := by
  exact jacobiSum_comm A B

section Fourier
variable [Fintype (Character F)]

def mcCarthy2 (θ : AddChar F ℂ) (A B C : Character F) (x : F) : ℂ :=
  (∑ χ : Character F,
    g θ (A * χ) / g θ A * (g θ (B * χ) / g θ B) *
      (g θ (C * χ)⁻¹ / g θ C⁻¹) * g θ χ⁻¹ * χ x) / (q F - 1)

def appell1 (θ : AddChar F ℂ) (A B B' C : Character F) (x y : F) : ℂ :=
  (∑ χ : Character F, ∑ ψ : Character F,
    (g θ (A * χ * ψ) * g θ (B * χ) * g θ (B' * ψ) *
      g θ (C * χ * ψ)⁻¹ * g θ χ⁻¹ * g θ ψ⁻¹) /
      (g θ A * g θ B * g θ B' * g θ C⁻¹) * χ x * ψ y) / (q F - 1)^2

def appell2 (θ : AddChar F ℂ) (A B B' C C' : Character F) (x y : F) : ℂ :=
  (∑ χ : Character F, ∑ ψ : Character F,
    (g θ (A * χ * ψ) * g θ (B * χ) * g θ (B' * ψ) *
      g θ (C * χ)⁻¹ * g θ (C' * ψ)⁻¹ * g θ χ⁻¹ * g θ ψ⁻¹) /
      (g θ A * g θ B * g θ B' * g θ C⁻¹ * g θ C'⁻¹) * χ x * ψ y) / (q F - 1)^2

def appell3 (θ : AddChar F ℂ) (A A' B B' C : Character F) (x y : F) : ℂ :=
  (∑ χ : Character F, ∑ ψ : Character F,
    (g θ (A * χ) * g θ (A' * ψ) * g θ (B * χ) * g θ (B' * ψ) *
      g θ (C * χ * ψ)⁻¹ * g θ χ⁻¹ * g θ ψ⁻¹) /
      (g θ A * g θ A' * g θ B * g θ B' * g θ C⁻¹) * χ x * ψ y) / (q F - 1)^2

def appell4 (θ : AddChar F ℂ) (A B C C' : Character F) (x y : F) : ℂ :=
  (∑ χ : Character F, ∑ ψ : Character F,
    (g θ (A * χ * ψ) * g θ (B * χ * ψ) * g θ (C * χ)⁻¹ *
      g θ (C' * ψ)⁻¹ * g θ χ⁻¹ * g θ ψ⁻¹) /
      (g θ A * g θ B * g θ C⁻¹ * g θ C'⁻¹) * χ x * ψ y) / (q F - 1)^2

theorem appell1_zero_left (θ : AddChar F ℂ) (A B B' C : Character F) (y : F) :
    appell1 θ A B B' C 0 y = 0 := by
  simp [appell1, MulChar.map_zero]

theorem mcCarthy2_zero (θ : AddChar F ℂ) (A B C : Character F) :
    mcCarthy2 θ A B C 0 = 0 := by
  simp [mcCarthy2, MulChar.map_zero]

end Fourier
end AppellFF
