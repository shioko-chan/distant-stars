#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "NativeScene.generated.h"
class UCameraComponent;
class APlayerController;
class FJsonObject;
DECLARE_MULTICAST_DELEGATE_TwoParams(FNativeSceneEvent, FName, const TSharedPtr<FJsonObject> &);
DECLARE_MULTICAST_DELEGATE_OneParam(FNativeMouseCapture, bool);

/** A controller placed in an authored level. Gameplay remains in the level's actors. */
UCLASS(Blueprintable)
class DISTANTSTARS_API ANativeScene : public AActor
{
    GENERATED_BODY()
  public:
    ANativeScene();
    virtual void Activate(APlayerController *Player);
    virtual void Deactivate();
    /** Level Blueprint and interactive actors report intent through one event envelope. */
    UFUNCTION(BlueprintCallable, Category = "Scene")
    void ReportPlayerAction(FName Action, FName Target);
    virtual void HandleMessage(const TSharedPtr<FJsonObject> &Message)
    {
    }
    virtual bool ApplyGeometry(const TSharedPtr<FJsonObject> &Message, TConstArrayView<uint8> Bytes,
                               FString &Error)
    {
        return false;
    }
    UPROPERTY(VisibleAnywhere, Category = "Scene") TObjectPtr<UCameraComponent> Camera;
    FNativeSceneEvent OnPlayerAction;
    FNativeMouseCapture OnMouseCapture;

  protected:
    UPROPERTY(Transient) TObjectPtr<APlayerController> Controller;
    void Emit(FName Action, const TSharedPtr<FJsonObject> &Data = nullptr);
};
