#include "ApplyResidenceSurfacesCommandlet.h"
#include "ResidenceSurfaces.h"
UApplyResidenceSurfacesCommandlet::UApplyResidenceSurfacesCommandlet()
{
    IsClient = false;
    IsServer = false;
    IsEditor = true;
    LogToConsole = true;
}
int32 UApplyResidenceSurfacesCommandlet::Main(const FString &Params)
{
    FString Error;
    if (!ApplyResidenceSurfaces(Error))
    {
        UE_LOG(LogTemp, Error, TEXT("RESIDENCE_SURFACES: %s"), *Error);
        return 1;
    }
    return 0;
}
