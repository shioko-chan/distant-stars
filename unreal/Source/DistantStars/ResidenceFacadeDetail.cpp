#include "ResidenceFacadeDetail.h"
#include "Components/InstancedStaticMeshComponent.h"
AResidenceFacadeDetail::AResidenceFacadeDetail()
{
    Frames = CreateDefaultSubobject<UInstancedStaticMeshComponent>(TEXT("WindowFrames"));
    SetRootComponent(Frames);
    Frames->SetMobility(EComponentMobility::Static);
    Frames->SetCollisionEnabled(ECollisionEnabled::NoCollision);
    Frames->SetCastShadow(true);
    Frames->SetCullDistances(35000, 50000);
}
