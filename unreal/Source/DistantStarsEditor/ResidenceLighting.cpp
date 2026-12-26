#include "ResidenceLighting.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/LocalFogVolumeComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/RectLightComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/PrimitiveComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/ExponentialHeightFog.h"
#include "Engine/PointLight.h"
#include "Engine/PostProcessVolume.h"
#include "Engine/RectLight.h"
#include "Engine/SkyLight.h"
#include "EngineUtils.h"
#include "NativeSceneAssets.h"
#include "OrbitalSky.h"
#include "Materials/Material.h"
#include "Materials/MaterialParameterCollection.h"

namespace
{
template <typename T>
T *LightingActor(UWorld *World, const TCHAR *Role, const TCHAR *LegacyLabel, TSet<UObject *> &Dirty,
                 FString &Error)
{
    const FName Tag(*(FString(TEXT("DistantStars.Lighting.")) + Role));
    TArray<T *> Matches;
    for (TActorIterator<T> It(World); It; ++It)
        if (It->ActorHasTag(Tag))
            Matches.Add(*It);
    // Adopt the original import once. Later updates address tags, so labels may be edited freely.
    if (Matches.IsEmpty() && LegacyLabel)
        for (TActorIterator<T> It(World); It; ++It)
            if (It->GetFolderPath() == TEXT("Lighting") &&
                (!*LegacyLabel || It->GetActorLabel() == LegacyLabel))
                Matches.Add(*It);
    if (Matches.Num() > 1)
    {
        Error = TEXT("Ambiguous lighting actor: ") + Tag.ToString();
        return nullptr;
    }
    T *Actor = Matches.IsEmpty() ? World->SpawnActor<T>() : Matches[0];
    if (Matches.IsEmpty())
    {
        Actor->SetActorLabel(Role);
        Actor->SetFolderPath(TEXT("Lighting"));
        Dirty.Add(Actor);
    }
    if (!Actor->ActorHasTag(Tag))
    {
        Actor->Modify();
        Actor->Tags.Add(Tag);
        Dirty.Add(Actor);
    }
    return Actor;
}
void Position(AActor *Actor, const FVector &Metres, const FRotator &Rotation, TSet<UObject *> &Dirty)
{
    const FVector Location = DistantStars::ToNative(Metres);
    if (!Actor->GetActorLocation().Equals(Location, .001) ||
        !Actor->GetActorRotation().Equals(Rotation, .001))
    {
        Actor->Modify();
        Actor->SetActorLocationAndRotation(Location, Rotation);
        Dirty.Add(Actor);
    }
}
} // namespace

bool ApplyResidenceLighting(UWorld *World, bool &bChanged, FString &Error)
{
    TSet<UObject *> Dirty;
    AOrbitalSky *Orbital = nullptr;
    for (TActorIterator<AOrbitalSky> It(World); It; ++It)
        Orbital = *It;
    if (!Orbital)
    {
        Error = TEXT("Residence has no OrbitalSky");
        return false;
    }
    auto Sun = LightingActor<ADirectionalLight>(World, TEXT("Sun"), TEXT("Sunlight"), Dirty, Error);
    auto HabitatSun = LightingActor<ADirectionalLight>(World, TEXT("HabitatSun"), nullptr, Dirty, Error);
    auto Sky = LightingActor<ASkyLight>(World, TEXT("Sky"), TEXT("Ambient sky"), Dirty, Error);
    auto Post = LightingActor<APostProcessVolume>(World, TEXT("PostProcess"), TEXT(""), Dirty, Error);
    auto Key = LightingActor<ARectLight>(World, TEXT("LoungeCove"), TEXT("Interior key"), Dirty, Error);
    auto Fill = LightingActor<ARectLight>(World, TEXT("RearCove"), TEXT("Interior fill"), Dirty, Error);
    auto Reading = LightingActor<APointLight>(World, TEXT("ReadingLamp"), nullptr, Dirty, Error);
    auto Fog = LightingActor<AExponentialHeightFog>(World, TEXT("HabitatFog"), nullptr, Dirty, Error);
    if (!Sun || !HabitatSun || !Sky || !Post || !Key || !Fill || !Reading || !Fog)
        return false;

    // Compare before writing: repeated authoring leaves the saved level byte-for-byte unchanged.
#define SET(Object, Field, Value)                                                                            \
    do                                                                                                       \
    {                                                                                                        \
        const auto Desired = (Value);                                                                        \
        if ((Object)->Field != Desired)                                                                      \
        {                                                                                                    \
            (Object)->Modify();                                                                              \
            (Object)->Field = Desired;                                                                       \
            Dirty.Add(Object);                                                                               \
        }                                                                                                    \
    } while (false)
    auto Directional = Cast<UDirectionalLightComponent>(Sun->GetLightComponent());
    SET(Directional, Mobility, EComponentMobility::Movable);
    SET(Directional, Intensity, 100000.f); // Illuminance normal to the Sun's rays, in lux.
    SET(Directional, LightColor, FColor::White);
    SET(Directional, bUseTemperature, true);
    SET(Directional, Temperature, 5778.f);
    SET(Directional, bAtmosphereSunLight, true);
    SET(Directional, AtmosphereSunDiskColorScale, FLinearColor::Black); // Separate physical solar disk mesh.
    SET(Directional, bPerPixelAtmosphereTransmittance, true);
    SET(Directional, bCastVolumetricShadow, true);
    SET(Orbital, Sun, Sun);
    SET(Directional, LightingChannels.bChannel0, false);
    SET(Directional, LightingChannels.bChannel1, true);

    auto Guided = Cast<UDirectionalLightComponent>(HabitatSun->GetLightComponent());
    SET(Guided, Mobility, EComponentMobility::Movable);
    // A0: physical sun reaches the ring bottom at 13.098 degrees; fixed EV12 remains dark.
    // Redirected daylight: 100000 lux * .78 assumed mirror reflectance/occlusion throughput.
    SET(Guided, Intensity, 78000.f);
    SET(Guided, LightColor, FColor::White);
    SET(Guided, bUseTemperature, true);
    SET(Guided, Temperature, 5778.f);
    SET(Guided, bAtmosphereSunLight, false);
    SET(Guided, bPerPixelAtmosphereTransmittance, false);
    SET(Guided, bAffectTranslucentLighting, false); // Lighting channels do not isolate translucent orbital clouds.
    SET(Guided, CastShadows, true);
    SET(Guided, bCastVolumetricShadow, false); // Analytic air; no new volume/shadow integration cost.
    SET(Guided, LightSourceAngle, .535f);
    SET(Guided, LightingChannels.bChannel0, true);
    SET(Guided, LightingChannels.bChannel1, false);
    SET(Orbital, HabitatSun, HabitatSun);
    auto Collection = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/Materials/MPC_HabitatDaylight"));
    const bool bAnalyticAtmosphere = Orbital->ActorHasTag(TEXT("DistantStars.CinematicAtmosphere"));
    if (!Collection && bAnalyticAtmosphere)
    {
        Error = TEXT("Missing MPC_HabitatDaylight; run the daylight material authoring step first.");
        return false;
    }
    SET(Orbital, HabitatDaylight, Collection);
    // Channel 0 is the inhabited interior; channel 1 is the orbital exterior.
    // The enclosing pressure shell/endcaps are transmissive mirror receivers in this
    // lighting approximation (channel 2), otherwise a directional source outside the
    // closed cylinder can never illuminate its interior. Trusses/buildings still cast shadows.
    for (TActorIterator<AActor> It(World); It; ++It)
    {
        TInlineComponentArray<UPrimitiveComponent *> Primitives(*It);
        for (auto Primitive : Primitives)
        {
            bool bShell = false;
            for (int32 Index = 0; Index < Primitive->GetNumMaterials(); ++Index)
                if (auto Material = Primitive->GetMaterial(Index))
                {
                    const FName Name = Material->GetMaterial()->GetFName();
                    bShell |= Name == TEXT("M_HabitatCapInner") || Name == TEXT("M_HabitatHull");
                }
            const bool bExterior = *It == Orbital;
            if (bExterior || bShell)
            {
                SET(Primitive, LightingChannels.bChannel0, false);
                SET(Primitive, LightingChannels.bChannel1, bExterior);
                SET(Primitive, LightingChannels.bChannel2, bShell && !bExterior);
            }
        }
    }

    auto Ambient = Sky->GetLightComponent();
    SET(Ambient, Mobility, EComponentMobility::Movable);
    SET(Ambient, SourceType, SLS_CapturedScene);
    SET(Ambient, Cubemap, static_cast<UTextureCube *>(nullptr));
    SET(Ambient, bRealTimeCapture, true);
    SET(Ambient, Intensity, 1.f);
    SET(Ambient, CubemapResolution, 128);
    SET(Ambient, bLowerHemisphereIsBlack, false);
    SET(Ambient, SkyDistanceThreshold, 2000000.f);

    Position(Key, FVector(-1, 5.25, -6.8), FRotator(-90, 0, 0), Dirty);
    Position(Fill, FVector(0, 5.25, 4), FRotator(-90, 0, 0), Dirty);
    for (auto Lamp : {Key, Fill})
    {
        auto L = Cast<URectLightComponent>(Lamp->GetLightComponent());
        SET(L, Mobility, EComponentMobility::Movable);
        SET(L, IntensityUnits, ELightUnits::Lumens);
        SET(L, Intensity, Lamp == Key ? 12000.f : 8000.f);
        SET(L, SourceWidth, 600.f);
        SET(L, SourceHeight, 80.f);
        SET(L, AttenuationRadius, 1500.f);
        SET(L, LightColor, FColor::White);
        SET(L, bUseTemperature, true);
        SET(L, Temperature, 3500.f);
        SET(L, CastShadows, true);
        SET(L, IndirectLightingIntensity, 1.f);
    }
    Position(Reading, FVector(-3.5, 1.5, -7.4), FRotator::ZeroRotator, Dirty);
    auto Lamp = Cast<UPointLightComponent>(Reading->GetLightComponent());
    SET(Lamp, Mobility, EComponentMobility::Movable);
    SET(Lamp, IntensityUnits, ELightUnits::Lumens);
    SET(Lamp, Intensity, 800.f);
    SET(Lamp, bUseInverseSquaredFalloff, true);
    SET(Lamp, SourceRadius, 8.f);
    SET(Lamp, AttenuationRadius, 600.f);
    SET(Lamp, LightColor, FColor::White);
    SET(Lamp, bUseTemperature, true);
    SET(Lamp, Temperature, 2700.f);
    SET(Lamp, CastShadows, true);
    SET(Lamp, VolumetricScatteringIntensity, 0.f); // This lamp is outside the pressurised city's haze.

    SET(Post, bUnbound, true);
    SET(Post, Priority, 10.f);
#define PP(Field, Value)                                                                                     \
    SET(Post, Settings.bOverride_##Field, true);                                                             \
    SET(Post, Settings.Field, Value)
    PP(AutoExposureMethod, EAutoExposureMethod::AEM_Histogram);
    PP(AutoExposureApplyPhysicalCameraExposure, true);
    PP(AutoExposureBias, .45f); // Metering calibration after restoring 78 klux; no light-intensity compensation.
    PP(AutoExposureMinBrightness, 11.f); // EV100; daylight, bounded against bright endcaps.
    PP(AutoExposureMaxBrightness, 14.f);
    PP(AutoExposureLowPercent, 60.f);
    PP(AutoExposureHighPercent, 90.f);
    PP(HistogramLogMin, -4.f);
    PP(HistogramLogMax, 20.f);
    PP(AutoExposureSpeedUp, 3.f);
    PP(AutoExposureSpeedDown, 2.f);
    PP(LocalExposureMethod, ELocalExposureMethod::Bilateral);
    PP(LocalExposureHighlightContrastScale, .65f);
    PP(LocalExposureShadowContrastScale, .35f);
    PP(LocalExposureDetailStrength, 1.f);
    PP(LocalExposureBlurredLuminanceBlend, .6f);
    PP(LocalExposureBlurredLuminanceKernelSizePercent, 50.f);
    PP(LocalExposureMiddleGreyBias, 0.f);
    PP(FilmSlope, .88f);
    PP(FilmToe, .55f);
    PP(FilmShoulder, .26f);
    PP(FilmBlackClip, 0.f);
    PP(FilmWhiteClip, .04f);
    PP(ToneCurveAmount, 1.f);
    PP(WhiteTemp, 6000.f);
    PP(WhiteTint, 0.f);
    PP(ColorSaturation, FVector4(1, 1, 1, .95));
    PP(ColorContrast, FVector4(1, 1, 1, 1));
    PP(BloomMethod, EBloomMethod::BM_SOG);
    PP(BloomIntensity, .15f);
    PP(BloomThreshold, 7.f);
    PP(LensFlareIntensity, .08f);
    PP(LensFlareThreshold, 8.f);
    PP(VignetteIntensity, .15f);
    PP(MotionBlurAmount, 0.f);
    PP(SceneFringeIntensity, 0.f);
    PP(DynamicGlobalIlluminationMethod, EDynamicGlobalIlluminationMethod::Lumen);
    PP(ReflectionMethod, EReflectionMethod::Lumen);
    PP(LumenSceneLightingQuality, 1.f);
    PP(LumenSceneDetail, 1.5f);
    PP(LumenFinalGatherQuality, 2.f);
    PP(LumenSceneViewDistance, 20000.f);
    PP(LumenMaxTraceDistance, 20000.f);
    PP(LumenReflectionQuality, 1.f);
    PP(LumenAmbientOcclusionIntensity, .8f);
    PP(AmbientOcclusionIntensity, .5f);
    PP(AmbientOcclusionRadius, 80.f);
    PP(AmbientOcclusionRadiusInWS, true);
#undef PP

    auto HeightFog = Fog->GetComponent();
    // UE skips registration at zero density, which also disables local-volume voxelisation.
    // GlobalExtinctionScale only affects the global medium in VolumetricFog.usf;
    // local volumes add their own extinction afterwards. Keep vacuum outside them.
    Position(Fog, FVector::ZeroVector, FRotator::ZeroRotator, Dirty);
    SET(HeightFog, FogDensity, .000001f);
    SET(HeightFog, FogHeightFalloff, 0.f);
    SET(HeightFog, FogMaxOpacity, .0002f);
    SET(HeightFog, SkyAtmosphereAmbientContributionColorScale, FLinearColor::Black);
    SET(HeightFog, FogCutoffDistance, 3000000.f);
    // The analytic cylinder has no participating medium for the volumetric grid.
    SET(HeightFog, bEnableVolumetricFog, !bAnalyticAtmosphere);
    SET(HeightFog, VolumetricFogDistance, 1200000.f);
    SET(HeightFog, VolumetricFogStartDistance, 1000.f);
    SET(HeightFog, VolumetricFogScatteringDistribution, .2f);
    SET(HeightFog, VolumetricFogAlbedo, FColor(220, 230, 240));
    SET(HeightFog, VolumetricFogEmissive, FLinearColor::Black);
    SET(HeightFog, VolumetricFogExtinctionScale, 0.f);
    TInlineComponentArray<ULocalFogVolumeComponent *> Haze(Orbital);
    for (auto Volume : Haze)
    {
        const FVector Location = DistantStars::ToNative(FVector(0, 15000, 12000));
        const FVector Scale(11500. * 100 / ULocalFogVolumeComponent::GetBaseVolumeSize());
        if (!Volume->GetRelativeLocation().Equals(Location, .001) ||
            !Volume->GetRelativeScale3D().Equals(Scale, .001))
        {
            Volume->Modify();
            Volume->SetRelativeLocation(Location);
            Volume->SetRelativeScale3D(Scale);
            Dirty.Add(Volume);
        }
        // The explicit cinematic authoring pass integrates a bounded cylinder in HDR.
        // Do not restore the old central sphere when the baseline lighting is reapplied.
        SET(Volume, RadialFogExtinction, bAnalyticAtmosphere ? 0.f : .18f);
        SET(Volume, HeightFogExtinction, 0.f);
        SET(Volume, FogAlbedo, FLinearColor(.65, .72, .8));
    }
#undef SET
    bChanged = !Dirty.IsEmpty();
    for (auto Object : Dirty)
        Object->PostEditChange();
    if (bChanged)
        World->MarkPackageDirty();
    return true;
}
