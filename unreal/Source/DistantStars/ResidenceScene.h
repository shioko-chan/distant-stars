#pragma once
#include "NativeScene.h"
#include "ResidenceTraffic.h"
#include "ResidenceTrafficAsset.h"
#include "ResidenceScene.generated.h"
class AResidencePawn;
class AResidenceCat;
class AOrbitalSky;
class UCurveVector;
class UCurveFloat;
UCLASS()
class DISTANTSTARS_API AResidenceScene : public ANativeScene
{
    GENERATED_BODY()
  public:
    virtual void Activate(APlayerController *Player) override;
    virtual void Deactivate() override;
    virtual void Tick(float Delta) override;
    virtual void HandleMessage(const TSharedPtr<FJsonObject> &Message) override;
    void SetReviewTime(double Time);
    UPROPERTY(EditAnywhere, Category = "Scene") TObjectPtr<AResidencePawn> PlayerPawn;
    UPROPERTY(EditAnywhere, Category = "Scene") TObjectPtr<AResidenceCat> Companion;
    UPROPERTY(EditAnywhere, Category = "Scene") TObjectPtr<AOrbitalSky> Sky;
    UPROPERTY(EditAnywhere, Category = "Traffic") TObjectPtr<UResidenceTrafficAsset> TrafficAsset;
    UPROPERTY() TArray<FTrafficBinding> TrafficBindings;
    UPROPERTY(EditAnywhere, Category = "Arrival") TObjectPtr<UCurveVector> ArrivalPosition;
    UPROPERTY(EditAnywhere, Category = "Arrival") TObjectPtr<UCurveVector> ArrivalTarget;
    UPROPERTY(EditAnywhere, Category = "Arrival") TObjectPtr<UCurveFloat> ArrivalFade;
    UPROPERTY(EditAnywhere, Category = "Arrival") float ArrivalDuration = 5.3;
    UPROPERTY(EditAnywhere, Category = "Arrival") FVector PhaseTimes = FVector(2.4, 3.3, 3.45);
    UPROPERTY(EditAnywhere, Category = "Arrival") FTransform CatLanding;

  private:
    FResidenceTraffic Traffic;
    double Seconds = 0;
    float ArrivalTime = -1;
    FVector ArrivalPositionOffset = FVector::ZeroVector;
    FQuat ArrivalRotationOffset = FQuat::Identity;
    FName Phase;
    bool bHasArrivalCameraPath = false;
    bool bReducedMotion = false;
    bool bMouseLook = false;
    void CaptureMouse(bool bCapture);
    void ReleaseMouse();
    void FinishArrival();
};
