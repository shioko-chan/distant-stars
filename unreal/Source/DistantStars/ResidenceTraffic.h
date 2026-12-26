#pragma once
#include "CoreMinimal.h"
class UInstancedStaticMeshComponent;
class UResidenceTrafficAsset;
struct FTrafficBinding;
/** Native animation of the migrated timetables and flight paths, independent of
 * simulation time. */
class FResidenceTraffic
{
  public:
    void Initialize(const UResidenceTrafficAsset *Asset, const TArray<FTrafficBinding> &Entries);
    void Bind(const FString &Name, int32 MotionIndex, UInstancedStaticMeshComponent *Mesh,
              int32 InstanceIndex);
    void Tick(double Seconds);

  private:
    struct FBinding
    {
        TWeakObjectPtr<UInstancedStaticMeshComponent> Mesh;
        int32 Index = 0;
    };
    TMap<FString, TArray<FBinding>> Bindings;
    const UResidenceTrafficAsset *Data = nullptr;
    void Place(const FString &Name, int32 Index, double Arc, double Height, double Axial,
               const FVector &Scale, double Heading = 0);
};
