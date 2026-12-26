#pragma once
#include "CoreMinimal.h"
#include "Engine/DataAsset.h"
#include "ResidenceTrafficAsset.generated.h"
class UInstancedStaticMeshComponent;
USTRUCT()
struct DISTANTSTARS_API FTrafficLine
{
    GENERATED_BODY()
    UPROPERTY() bool Ring = false;
    UPROPERTY() double At = 0;
};
USTRUCT()
struct DISTANTSTARS_API FTrafficRun
{
    GENERATED_BODY()
    UPROPERTY() uint8 Kind = 0;
    UPROPERTY() double Start = 0;
    UPROPERTY() double From = 0;
    UPROPERTY() double To = 0;
    UPROPERTY() double Duration = 0;
    UPROPERTY() double Before = 0;
    UPROPERTY() double After = 0;
};
USTRUCT()
struct DISTANTSTARS_API FTrafficTrain
{
    GENERATED_BODY()
    UPROPERTY() FTrafficLine Line;
    UPROPERTY() double Period = 0;
    UPROPERTY() double Loop = 0;
    UPROPERTY() double Offset = 0;
    UPROPERTY() TArray<FTrafficRun> Runs;
};
USTRUCT()
struct DISTANTSTARS_API FTrafficFlyer
{
    GENERATED_BODY()
    UPROPERTY() FTrafficLine Line;
    UPROPERTY() double Direction = 0;
    UPROPERTY() double Offset = 0;
    UPROPERTY() double Height = 0;
    UPROPERTY() double Speed = 0;
    UPROPERTY() double Phase = 0;
    UPROPERTY() double Weave = 0;
    UPROPERTY() double Jitter = 0;
    UPROPERTY() double Size = 0;
};
USTRUCT()
struct DISTANTSTARS_API FTrafficKeyframe
{
    GENERATED_BODY()
    UPROPERTY() double Time = 0;
    UPROPERTY() double Arc = 0;
    UPROPERTY() double Height = 0;
    UPROPERTY() double Axial = 0;
    UPROPERTY() double Heading = 0;
};
USTRUCT()
struct DISTANTSTARS_API FTrafficRoute
{
    GENERATED_BODY()
    UPROPERTY() double Period = 0;
    UPROPERTY() TArray<FTrafficKeyframe> Frames;
};
USTRUCT()
struct DISTANTSTARS_API FTrafficBinding
{
    GENERATED_BODY()
    UPROPERTY() FName Group;
    UPROPERTY() int32 MotionIndex = 0;
    UPROPERTY() TObjectPtr<UInstancedStaticMeshComponent> Mesh;
    UPROPERTY() int32 InstanceIndex = 0;
};
UCLASS()
class DISTANTSTARS_API UResidenceTrafficAsset : public UDataAsset
{
    GENERATED_BODY()
  public:
    UPROPERTY() TArray<FTrafficTrain> Trains;
    UPROPERTY() TArray<FTrafficFlyer> Flyers;
    UPROPERTY() TArray<FTrafficRoute> Routes;
};
