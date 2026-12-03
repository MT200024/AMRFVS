import AppellFF

noncomputable section
namespace AppellFF
variable {F : Type*} [Field F] [Fintype F] [Fintype (Character F)]

theorem appell1_zero_right (θ : AddChar F ℂ) (A B B' C : Character F) (x : F) :
    appell1 θ A B B' C x 0 = 0 := by
  simp [appell1, MulChar.map_zero]

theorem appell2_zero_left (θ : AddChar F ℂ) (A B B' C C' : Character F) (y : F) :
    appell2 θ A B B' C C' 0 y = 0 := by
  simp [appell2, MulChar.map_zero]

theorem appell2_zero_right (θ : AddChar F ℂ) (A B B' C C' : Character F) (x : F) :
    appell2 θ A B B' C C' x 0 = 0 := by
  simp [appell2, MulChar.map_zero]

theorem appell3_zero_left (θ : AddChar F ℂ) (A A' B B' C : Character F) (y : F) :
    appell3 θ A A' B B' C 0 y = 0 := by
  simp [appell3, MulChar.map_zero]

theorem appell3_zero_right (θ : AddChar F ℂ) (A A' B B' C : Character F) (x : F) :
    appell3 θ A A' B B' C x 0 = 0 := by
  simp [appell3, MulChar.map_zero]

theorem appell4_zero_left (θ : AddChar F ℂ) (A B C C' : Character F) (y : F) :
    appell4 θ A B C C' 0 y = 0 := by
  simp [appell4, MulChar.map_zero]

theorem appell4_zero_right (θ : AddChar F ℂ) (A B C C' : Character F) (x : F) :
    appell4 θ A B C C' x 0 = 0 := by
  simp [appell4, MulChar.map_zero]
end AppellFF
