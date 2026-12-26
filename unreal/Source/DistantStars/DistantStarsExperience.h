#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "DistantStarsExperience.generated.h"
class SWebBrowser;
class IHttpRouter;
class FJsonObject;
class USceneCatalog;
class ULevelStreamingDynamic;
class ANativeScene;
class ADistantStarsExperience;
UCLASS()
class UDistantStarsInterface : public UObject
{
    GENERATED_BODY()
  public:
    UFUNCTION() void Submit(const FString &Message);
    TWeakObjectPtr<ADistantStarsExperience> Experience;
};
/** Browser hosting and scene routing only; scene actors own rendering and gameplay. */
UCLASS()
class DISTANTSTARS_API ADistantStarsExperience : public AActor
{
    GENERATED_BODY()
  public:
    virtual void BeginPlay() override;
    virtual void EndPlay(const EEndPlayReason::Type Reason) override;
    void Submit(const FString &Message);

  private:
    void OpenInterface();
    void SendEvent(const TSharedRef<FJsonObject> &Event);
    void EnterScene(FName Id);
    void UnloadScene();
    UFUNCTION() void SceneShown();
    void CaptureMouse(bool bCapture);
    int32 ReceiveGeometry(const TArray<uint8> &Bytes, FString &Error);
    UPROPERTY() TObjectPtr<USceneCatalog> Catalog;
    UPROPERTY() TObjectPtr<ULevelStreamingDynamic> Level;
    UPROPERTY() TObjectPtr<ANativeScene> Scene;
    UPROPERTY() TObjectPtr<UDistantStarsInterface> Interface;
    FName SceneId;
    uint32 Generation = 0;
    TSharedPtr<SWebBrowser> Browser;
    TSharedPtr<IHttpRouter> Router;
    FDelegateHandle RequestHandler;
};
