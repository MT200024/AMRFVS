import AppellFF.AutoTraceNontrivial

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.manuscript_lemma_2_1 {F : Type*} [Field F] [Fintype F] [Fact (ringChar F).Prime] [Algebra (ZMod (ringChar F)) F] (ζ : ℂ) (hζ : IsPrimitiveRoot ζ (ringChar F)) (T : Character F) (k : ℤ) : g ((AddChar.zmodChar (ringChar F) hζ.pow_eq_one).compAddMonoidHom (Algebra.trace (ZMod (ringChar F)) F).toAddMonoidHom) (T ^ k) * g ((AddChar.zmodChar (ringChar F) hζ.pow_eq_one).compAddMonoidHom (Algebra.trace (ZMod (ringChar F)) F).toAddMonoidHom) (T ^ (-k)) = q F * (T ^ k) (-1) - (q F - 1) * charDelta (T ^ k) := by
  have hn := trace_char_nontrivial (F := F) ζ hζ
  rw [zpow_neg]
  exact gauss_reflection _ (AddChar.IsPrimitive.of_ne_one hn) hn (T ^ k)
