#pragma once
#include "CoreMinimal.h"
#include "Engine/DataAsset.h"
#include "SceneCatalog.generated.h"
class UWorld;

/** Add authored scenes here; the host has no per-scene loading branches. */
UCLASS()
class DISTANTSTARS_API USceneCatalog : public UDataAsset
{
    GENERATED_BODY()
  public:
    UPROPERTY(EditAnywhere, Category = "Scenes") TMap<FName, TSoftObjectPtr<UWorld>> Levels;
};
