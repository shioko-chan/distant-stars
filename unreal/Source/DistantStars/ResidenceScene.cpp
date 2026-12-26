#include "ResidenceScene.h"
#include "Camera/CameraComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "Curves/CurveFloat.h"
#include "Curves/CurveVector.h"
#include "Dom/JsonObject.h"
#include "GameFramework/PawnMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "OrbitalSky.h"
#include "ResidenceCat.h"
#include "ResidencePawn.h"
#include "Components/SkeletalMeshComponent.h"

void AResidenceScene::SetReviewTime(double Time)
{
    SetActorTickEnabled(false);
    if (PlayerPawn) PlayerPawn->SetControlsEnabled(false);
    Traffic.Initialize(TrafficAsset, TrafficBindings);
    Traffic.Tick(Time);
    if (Sky) Sky->Update(Time);
    if (Companion)
    {
        Companion->SetWalking(false);
        for (auto Mesh : {Companion->Body, Companion->Fur})
        {
            Mesh->SetPosition(0, false);
            Mesh->TickAnimation(0, false);
            Mesh->RefreshBoneTransforms();
            Mesh->bPauseAnims = true;
        }
    }
}

void AResidenceScene::Activate(APlayerController *Player)
{
    Super::Activate(Player);
    if (PlayerPawn)
    {
        Controller->Possess(PlayerPawn);
        Controller->SetControlRotation(Camera->GetComponentRotation());
        Controller->PlayerCameraManager->ViewPitchMin = -75;
        Controller->PlayerCameraManager->ViewPitchMax = 75;
        PlayerPawn->OnReleaseMouse.BindUObject(this, &AResidenceScene::ReleaseMouse);
        AddTickPrerequisiteActor(Controller);
        AddTickPrerequisiteComponent(PlayerPawn->GetMovementComponent());
    }
    Traffic.Initialize(TrafficAsset, TrafficBindings);
    if (Companion)
        Companion->SetWalking(false);
    if (Sky)
        Sky->Update(Seconds);
    CaptureMouse(true);
}
void AResidenceScene::Deactivate()
{
    CaptureMouse(false);
    Super::Deactivate();
}
void AResidenceScene::CaptureMouse(bool bCapture)
{
    bMouseLook = bCapture && ArrivalTime < 0;
    if (PlayerPawn)
        PlayerPawn->SetControlsEnabled(bMouseLook);
    OnMouseCapture.Broadcast(bMouseLook);
    auto Event = MakeShared<FJsonObject>();
    Event->SetBoolField(TEXT("captured"), bMouseLook);
    Emit(TEXT("mouse-capture"), Event);
}
void AResidenceScene::ReleaseMouse()
{
    CaptureMouse(false);
}
void AResidenceScene::FinishArrival()
{
    CaptureMouse(false);
    SetActorTickEnabled(false);
    Emit(TEXT("entered-console"));
}
void AResidenceScene::HandleMessage(const TSharedPtr<FJsonObject> &Message)
{
    FString Type;
    Message->TryGetStringField(TEXT("type"), Type);
    if (Type == TEXT("game-state"))
    {
        Message->TryGetBoolField(TEXT("reducedMotion"), bReducedMotion);
        return;
    }
    if (Type != TEXT("scene-action"))
        return;
    const FString Action = Message->GetStringField(TEXT("action"));
    if (Action == TEXT("resume"))
        CaptureMouse(true);
    else if (Action == TEXT("skip"))
        FinishArrival();
    else if (Action == TEXT("depart") && ArrivalTime < 0)
    {
        CaptureMouse(false);
        if (bReducedMotion)
        {
            FinishArrival();
            return;
        }
        ArrivalTime = 0;
        ArrivalPositionOffset = FVector::ZeroVector;
        ArrivalRotationOffset = FQuat::Identity;
        bHasArrivalCameraPath = ArrivalPosition && ArrivalTarget;
        for (int32 Axis = 0; bHasArrivalCameraPath && Axis < 3; ++Axis)
            bHasArrivalCameraPath = ArrivalPosition->FloatCurves[Axis].GetNumKeys() > 0 &&
                                    ArrivalTarget->FloatCurves[Axis].GetNumKeys() > 0;
        if (bHasArrivalCameraPath)
        {
            const FVector Start = ArrivalPosition->GetVectorValue(0);
            const FVector Look = ArrivalTarget->GetVectorValue(0) - Start;
            ArrivalPositionOffset = Camera->GetComponentLocation() - Start;
            if (!Look.IsNearlyZero())
                ArrivalRotationOffset =
                    (Camera->GetComponentQuat() * Look.Rotation().Quaternion().Inverse()).GetNormalized();
        }
        if (Companion)
        {
            Companion->SetWalking(false);
            Companion->SetActorHiddenInGame(true);
        }
    }
}
void AResidenceScene::Tick(float Delta)
{
    Super::Tick(Delta);
    if (!Controller)
        return;
    if (!bReducedMotion)
    {
        Seconds += Delta;
        Traffic.Tick(Seconds);
        if (Sky)
            Sky->Update(Seconds);
    }
    if (ArrivalTime < 0)
    {
        if (PlayerPawn)
            Camera->SetWorldLocationAndRotation(PlayerPawn->GetActorLocation(),
                                                Controller->GetControlRotation());
        if (Companion && !bReducedMotion)
            Companion->UpdateWander(FMath::Min(Delta, .05f));
        return;
    }
    ArrivalTime = FMath::Min(ArrivalTime + Delta, ArrivalDuration);
    if (bHasArrivalCameraPath && ArrivalPosition && ArrivalTarget)
    {
        const FVector Position = ArrivalPosition->GetVectorValue(ArrivalTime);
        const FVector Look = ArrivalTarget->GetVectorValue(ArrivalTime) - Position;
        const float Progress = PhaseTimes.X > 0
                                   ? FMath::Clamp(ArrivalTime / PhaseTimes.X, 0.f, 1.f)
                                   : 1.f;
        const float Blend = Progress * Progress * (3.f - 2.f * Progress);
        // Rejoin the authored route from the player's actual pose before seating begins.
        FQuat Rotation = Camera->GetComponentQuat();
        if (!Look.IsNearlyZero())
            Rotation = (FQuat::Slerp(ArrivalRotationOffset, FQuat::Identity, Blend) *
                        Look.Rotation().Quaternion()).GetNormalized();
        Camera->SetWorldLocationAndRotation(Position + ArrivalPositionOffset * (1.f - Blend), Rotation);
    }
    if (ArrivalFade)
        Controller->PlayerCameraManager->SetManualCameraFade(ArrivalFade->GetFloatValue(ArrivalTime),
                                                             FLinearColor::Black, false);
    const FName NextPhase = ArrivalTime < PhaseTimes.X   ? TEXT("approaching")
                            : ArrivalTime < PhaseTimes.Y ? TEXT("seating")
                                                         : TEXT("companion");
    if (NextPhase != Phase)
    {
        Phase = NextPhase;
        auto Event = MakeShared<FJsonObject>();
        Event->SetStringField(TEXT("phase"), Phase.ToString());
        Emit(TEXT("arrival-phase"), Event);
    }
    if (Companion && ArrivalTime >= PhaseTimes.Z)
    {
        Companion->SetActorTransform(CatLanding);
        Companion->SetActorHiddenInGame(false);
    }
    if (ArrivalTime >= ArrivalDuration)
        FinishArrival();
}
