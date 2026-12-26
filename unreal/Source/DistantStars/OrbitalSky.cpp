#include "OrbitalSky.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/DirectionalLight.h"
#include "NativeSceneAssets.h"
#include "Engine/World.h"
#include "Materials/MaterialParameterCollection.h"
#include "Materials/MaterialParameterCollectionInstance.h"

FVector AOrbitalSky::GuidedSunDirection(const FVector &SunBeforeSpin, double ElevationDegrees, double SpinRadians)
{
    const double Azimuth = FMath::Atan2(SunBeforeSpin.X, SunBeforeSpin.Z);
    const double Elevation = FMath::DegreesToRadians(ElevationDegrees);
    const FVector Direction(FMath::Sin(Azimuth) * FMath::Cos(Elevation), FMath::Sin(Elevation),
                            FMath::Cos(Azimuth) * FMath::Cos(Elevation));
    return FQuat(FVector(0, 0, 1), -SpinRadians).RotateVector(Direction);
}

AOrbitalSky::AOrbitalSky()
{
    SetRootComponent(CreateDefaultSubobject<USceneComponent>(TEXT("Root")));
    Atmosphere = CreateDefaultSubobject<USkyAtmosphereComponent>(TEXT("Atmosphere"));
    Atmosphere->SetupAttachment(RootComponent);
    Atmosphere->TransformMode = ESkyAtmosphereTransformMode::PlanetCenterAtComponentTransform;
}
void AOrbitalSky::Update(double Seconds)
{
    const FQuat Orbit(FVector(0, 1, 0), -Seconds / OrbitPeriod * 2 * PI);
    const FQuat Habitat(FVector(0, 0, 1), -Seconds * HabitatAngularSpeed);
    for (const auto &Body : Bodies)
    {
        if (!Body.Mesh)
            continue;
        FVector Offset = Body.PositionKm;
        if (Body.bMoon)
        {
            const double Phase = .46 + Seconds / (27.321661 * 86400) * 2 * PI;
            Offset = FVector(FMath::Sin(Phase), .12 * FMath::Cos(Phase), -FMath::Cos(Phase)).GetSafeNormal() *
                     384400;
        }
        const FVector Position =
            Body.bStationary ? Offset : EarthKm + Habitat.RotateVector(Orbit.RotateVector(Offset));
        const double Units = DistantStars::OrbitalDisplayUnits(Position, Body.RadiusKm, false);
        Body.Mesh->SetRelativeLocation(DistantStars::ToNative(Position, Units));
        Body.Mesh->SetRelativeScale3D(FVector(Body.RadiusKm * Units));
        if (Body.Name == TEXT("sun") && Sun)
        {
            Sun->SetActorRotation((-DistantStars::ToNative(Position, 1)).Rotation());
            Cast<UDirectionalLightComponent>(Sun->GetLightComponent())
                ->SetLightSourceAngle(
                    FMath::RadiansToDegrees(2 * FMath::Asin(Body.RadiusKm / Position.Size())));
            if (HabitatSun)
            {
                const FVector Guided = DistantStars::ToNative(GuidedSunDirection(
                    EarthKm + Orbit.RotateVector(Offset), HabitatSunElevationDegrees,
                    Seconds * HabitatAngularSpeed), 1);
                HabitatSun->SetActorRotation((-Guided).Rotation());
                if (HabitatDaylight)
                {
                    GetWorld()->GetParameterCollectionInstance(HabitatDaylight)->SetVectorParameterValue(
                        TEXT("SunDirection"), FLinearColor(Guided.X, Guided.Y, Guided.Z));
                    const FVector Solar = DistantStars::ToNative(Position.GetSafeNormal(), 1);
                    GetWorld()->GetParameterCollectionInstance(HabitatDaylight)->SetVectorParameterValue(
                        TEXT("SolarDirection"), FLinearColor(Solar.X, Solar.Y, Solar.Z));
                }
            }
        }
    }
}
