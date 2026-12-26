#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ResidenceCat.generated.h"
class USkeletalMeshComponent;
class UAnimSequence;
UCLASS()
class DISTANTSTARS_API AResidenceCat : public AActor
{
    GENERATED_BODY()
  public:
    AResidenceCat();
    virtual void PostInitializeComponents() override;
    void UpdateWander(float Delta);
    void SetWalking(bool bWalking);
    UPROPERTY(VisibleAnywhere, Category = "Cat") TObjectPtr<USkeletalMeshComponent> Body;
    UPROPERTY(VisibleAnywhere, Category = "Cat") TObjectPtr<USkeletalMeshComponent> Fur;
    UPROPERTY(EditAnywhere, Category = "Cat") TObjectPtr<UAnimSequence> Idle;
    UPROPERTY(EditAnywhere, Category = "Cat") TObjectPtr<UAnimSequence> Walk;
    UPROPERTY(EditAnywhere, Category = "Cat") FBox WanderBounds;
    UPROPERTY(EditAnywhere, Category = "Cat") float WalkSpeed = 10;

  private:
    FVector Goal;
    float Pause = 1.5f;
    bool bHasGoal = false;
    bool bMoving = false;
    bool bAnimationStarted = false;
};
