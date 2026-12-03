import AppellFF

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.trace_char_nontrivial {F : Type*} [Field F] [Fintype F] [Fact (ringChar F).Prime] [Algebra (ZMod (ringChar F)) F] (ζ : ℂ) (hζ : IsPrimitiveRoot ζ (ringChar F)) : ((AddChar.zmodChar (ringChar F) hζ.pow_eq_one).compAddMonoidHom (Algebra.trace (ZMod (ringChar F)) F).toAddMonoidHom) ≠ 1 := by
  classical
  obtain ⟨a, ha⟩ := FiniteField.trace_to_zmod_nondegenerate F (one_ne_zero : (1 : F) ≠ 0)
  rw [one_mul] at ha
  exact AddChar.ne_one_iff.2 ⟨a, fun hf => ha <| (AddChar.IsPrimitive.zmod_char_eq_one_iff (ringChar F) (AddChar.zmodChar_primitive_of_primitive_root (ringChar F) hζ) (Algebra.trace (ZMod (ringChar F)) F a)).mp hf⟩
