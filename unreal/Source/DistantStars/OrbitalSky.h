#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "OrbitalSky.generated.h"
class UStaticMeshComponent;
class USkyAtmosphereComponent;
class ADirectionalLight;
class UMaterialParameterCollection;
USTRUCT()
struct DISTANTSTARS_API FOrbitalBody
{
    GENERATED_BODY()
    UPROPERTY(EditAnywhere) FName Name;
    UPROPERTY(EditAnywhere) FVector PositionKm = FVector::ZeroVector;
    UPROPERTY(EditAnywhere) double RadiusKm = 1;
    UPROPERTY(EditAnywhere) bool bStationary = false;
    UPROPERTY(EditAnywhere) bool bMoon = false;
    UPROPERTY(EditAnywhere) TObjectPtr<UStaticMeshComponent> Mesh;
};
UCLASS()
class DISTANTSTARS_API AOrbitalSky : public AActor
{
    GENERATED_BODY()
  public:
    AOrbitalSky();
    void Update(double Seconds);
    // Source Y-up coordinates. Mirror elevation is a design parameter; orbital azimuth and spin remain physical.
    static FVector GuidedSunDirection(const FVector &SunBeforeSpin, double ElevationDegrees, double SpinRadians);
    UPROPERTY(EditAnywhere, Category = "Orbit") FVector EarthKm;
    UPROPERTY(EditAnywhere, Category = "Orbit") double OrbitPeriod = 1;
    UPROPERTY(EditAnywhere, Category = "Orbit") double HabitatAngularSpeed = 0;
    UPROPERTY(EditAnywhere, Category = "Orbit") TArray<FOrbitalBody> Bodies;
    UPROPERTY(EditAnywhere, Category = "Lighting") TObjectPtr<ADirectionalLight> Sun;
    UPROPERTY(EditAnywhere, Category = "Lighting") TObjectPtr<ADirectionalLight> HabitatSun;
    UPROPERTY(EditAnywhere, Category = "Lighting", meta = (ClampMin = "1", ClampMax = "89")) double HabitatSunElevationDegrees = 38;
    UPROPERTY(EditAnywhere, Category = "Lighting") TObjectPtr<UMaterialParameterCollection> HabitatDaylight;
    UPROPERTY(VisibleAnywhere, Category = "Lighting") TObjectPtr<USkyAtmosphereComponent> Atmosphere;
};
