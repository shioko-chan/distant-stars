#pragma once
#include "Components/SceneComponent.h"
#include "CoreMinimal.h"
#include "NativeRenderer.generated.h"
class FJsonObject;
class UProceduralMeshComponent;
class UTexture2D;
class UInstancedStaticMeshComponent;
USTRUCT()
struct FNativeStar
{
    GENERATED_BODY()
    FVector Position = FVector::ZeroVector;
    double Radius = 1;
    FLinearColor Colour = FLinearColor::White;
    float Nits = 12;
};
class UMaterialInstanceDynamic;
/** Simulation-driven geometry only. Authored levels never pass through this component. */
UCLASS(ClassGroup = (Rendering), meta = (BlueprintSpawnableComponent))
class DISTANTSTARS_API UNativeRenderer : public USceneComponent
{
    GENERATED_BODY()
  public:
    bool UpdateObjects(const TSharedPtr<FJsonObject> &Data, TConstArrayView<uint8> Bytes, bool Replace,
                       FString &Error);
    void BuildBackground();
    void UpdateView(const FVector &Position, const FVector &Forward, double VerticalFOV, double Height);
    bool bStarfield = false;
    FVector LightDirection = FVector(-.768, .358, .53);
    UPROPERTY(EditAnywhere, Category = "Projection") double Units = 1000;

  private:
    bool PutObject(const TSharedPtr<FJsonObject> &Data, TConstArrayView<uint8> Bytes, FString &Error);
    UMaterialInstanceDynamic *Material(const TSharedPtr<FJsonObject> &Data);
    UInstancedStaticMeshComponent *SpriteBatch(const TCHAR *MaterialPath);
    void AddSprite(UInstancedStaticMeshComponent *Batch, const FNativeStar &Star);
    void RefreshStars();
    UPROPERTY() TObjectPtr<UInstancedStaticMeshComponent> Stars;
    UPROPERTY() TObjectPtr<UInstancedStaticMeshComponent> Background;
    UPROPERTY() TObjectPtr<UInstancedStaticMeshComponent> Nebula;
    TMap<FString, FNativeStar> StarData;
    bool bStarsDirty = false;
    FVector ViewPosition = FVector::ZeroVector;
    FVector ViewForward = FVector::ForwardVector;
    float PixelScale = .001f;
    UPROPERTY() TMap<FString, TObjectPtr<UMaterialInstanceDynamic>> LineMaterials;
    TMap<FString, uint32> ObjectSignatures;
    UPROPERTY() TMap<FString, TObjectPtr<UProceduralMeshComponent>> Objects;
    UPROPERTY() TMap<FString, TObjectPtr<UTexture2D>> Textures;
};
