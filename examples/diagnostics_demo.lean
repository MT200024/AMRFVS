-- Deliberately invalid public example for diagnostic testing only.
-- This is not an accepted mathematical proof or a library module.
theorem amrfvs_diagnostic_type_mismatch (n : Nat) : n + 0 = n := by
  exact Nat.succ_ne_zero n

theorem amrfvs_diagnostic_unknown : True := by
  exact amrfvs_missing_lemma
