#include "ApplyResidenceLightingCommandlet.h"
#include "ResidenceLighting.h"
#include "FileHelpers.h"

UApplyResidenceLightingCommandlet::UApplyResidenceLightingCommandlet()
{
    IsClient = false;
    IsServer = false;
    IsEditor = true;
    LogToConsole = true;
}
int32 UApplyResidenceLightingCommandlet::Main(const FString &Params)
{
    auto World = UEditorLoadingAndSavingUtils::LoadMap(TEXT("/Game/Maps/Residence"));
    if (!World)
        return 1;
    bool bChanged = false;
    FString Error;
    if (!ApplyResidenceLighting(World, bChanged, Error))
    {
        UE_LOG(LogTemp, Error, TEXT("RESIDENCE_LIGHTING: %s"), *Error);
        return 1;
    }
    if (bChanged && !UEditorLoadingAndSavingUtils::SaveMap(World, TEXT("/Game/Maps/Residence")))
        return 1;
    UE_LOG(LogTemp, Display, TEXT("RESIDENCE_LIGHTING: %s"), bChanged ? TEXT("updated") : TEXT("unchanged"));
    return 0;
}
