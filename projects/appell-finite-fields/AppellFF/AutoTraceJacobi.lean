import AppellFF.AutoTraceNontrivial
import AppellFF.JacobiComplete

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.manuscript_lemma_2_2 {F : Type*} [Field F] [Fintype F] [Fact (ringChar F).Prime] [Algebra (ZMod (ringChar F)) F] (ζ : ℂ) (hζ : IsPrimitiveRoot ζ (ringChar F)) (A B : Character F) : j A B = g ((AddChar.zmodChar (ringChar F) hζ.pow_eq_one).compAddMonoidHom (Algebra.trace (ZMod (ringChar F)) F).toAddMonoidHom) A * g ((AddChar.zmodChar (ringChar F) hζ.pow_eq_one).compAddMonoidHom (Algebra.trace (ZMod (ringChar F)) F).toAddMonoidHom) B / g ((AddChar.zmodChar (ringChar F) hζ.pow_eq_one).compAddMonoidHom (Algebra.trace (ZMod (ringChar F)) F).toAddMonoidHom) (A * B) + (q F - 1) * B (-1) * charDelta (A * B) := by
  have hn := trace_char_nontrivial (F := F) ζ hζ
  exact jacobi_gauss_complete _ (AddChar.IsPrimitive.of_ne_one hn) hn A B
