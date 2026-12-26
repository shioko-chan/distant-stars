#pragma once
#include "NativeScene.h"
#include "ProceduralScene.generated.h"
class UNativeRenderer;
class APointLight;
UCLASS()
class DISTANTSTARS_API AProceduralScene : public ANativeScene
{
    GENERATED_BODY()
  public:
    AProceduralScene();
    virtual void Activate(APlayerController *Player) override;
    virtual void HandleMessage(const TSharedPtr<FJsonObject> &Message) override;
    virtual bool ApplyGeometry(const TSharedPtr<FJsonObject> &Message, TConstArrayView<uint8> Bytes,
                               FString &Error) override;
    UPROPERTY(VisibleAnywhere, Category = "Scene") TObjectPtr<UNativeRenderer> Renderer;
    UPROPERTY(EditAnywhere, Category = "Scene") bool bStarBackground = false;
    UPROPERTY(EditAnywhere, Category = "Scene") bool bCentralStar = false;
    UPROPERTY(EditAnywhere, Category = "Lighting") TObjectPtr<APointLight> StarLight;
};
