#pragma once

#include "CoreMinimal.h"
#include "GameFramework/DefaultPawn.h"
#include "ResidencePawn.generated.h"


/** Native first-person controls, constrained to the residence floor. */
UCLASS()
class DISTANTSTARS_API AResidencePawn : public ADefaultPawn
{
    GENERATED_BODY()

  public:
    AResidencePawn(const FObjectInitializer& ObjectInitializer);
    virtual void SetupPlayerInputComponent(UInputComponent* Input) override;
    virtual void MoveForward(float Value) override;
    virtual void MoveRight(float Value) override;
    void SetControlsEnabled(bool bEnabled);
    FSimpleDelegate OnReleaseMouse;

  private:
    void LookRight(float Value);
    void LookUp(float Value);
    void ReleaseMouse();
    bool bControlsEnabled = false;
};
