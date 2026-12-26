#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ResidenceFacadeDetail.generated.h"
class UInstancedStaticMeshComponent;
/** Editable near-field window frames, authored offline into the Residence level. */
UCLASS()
class DISTANTSTARS_API AResidenceFacadeDetail : public AActor
{
    GENERATED_BODY()
public:
    AResidenceFacadeDetail();
    UPROPERTY(VisibleAnywhere, Category = "Architecture") TObjectPtr<UInstancedStaticMeshComponent> Frames;
};
