#include "ProceduralScene.h"
#include "Camera/CameraComponent.h"
#include "Components/PointLightComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/PointLight.h"
#include "Engine/DirectionalLight.h"
#include "EngineUtils.h"
#include "NativeRenderer.h"
#include "NativeSceneAssets.h"
AProceduralScene::AProceduralScene()
{
    Renderer = CreateDefaultSubobject<UNativeRenderer>(TEXT("Geometry"));
    Renderer->SetupAttachment(RootComponent);
}
void AProceduralScene::Activate(APlayerController *Player)
{
    Super::Activate(Player);
    OnMouseCapture.Broadcast(false);
    Renderer->bStarfield = bStarBackground;
    for (TActorIterator<ADirectionalLight> It(GetWorld()); It; ++It)
        Renderer->LightDirection = -It->GetActorForwardVector();
    if (bStarBackground)
        Renderer->BuildBackground();
}
void AProceduralScene::HandleMessage(const TSharedPtr<FJsonObject> &Message)
{
    if (Message->GetStringField(TEXT("type")) != TEXT("camera"))
        return;
    const auto Vector = [&](const TCHAR *Key) {
        const auto &A = Message->GetArrayField(Key);
        return DistantStars::ToNative(FVector(A[0]->AsNumber(), A[1]->AsNumber(), A[2]->AsNumber()),
                                      Renderer->Units);
    };
    const FVector Position = Vector(TEXT("position")), Target = Vector(TEXT("target"));
    Camera->SetWorldLocationAndRotation(Position, (Target - Position).Rotation());
    Renderer->UpdateView(Position, (Target - Position).GetSafeNormal(), Message->GetNumberField(TEXT("fov")), Message->GetNumberField(TEXT("height")));
    const double Aspect =
        Message->GetNumberField(TEXT("width")) / FMath::Max(1.0, Message->GetNumberField(TEXT("height")));
    Camera->SetFieldOfView(FMath::RadiansToDegrees(
        2 * FMath::Atan(FMath::Tan(FMath::DegreesToRadians(Message->GetNumberField(TEXT("fov")) * .5)) *
                        Aspect)));
}
bool AProceduralScene::ApplyGeometry(const TSharedPtr<FJsonObject> &Message, TConstArrayView<uint8> Bytes,
                                     FString &Error)
{
    if (!Renderer->UpdateObjects(Message, Bytes,
                                 Message->GetStringField(TEXT("type")) == TEXT("replace-objects"), Error))
        return false;
    const TArray<TSharedPtr<FJsonValue>> *Objects = nullptr;
    if (StarLight && Message->TryGetArrayField(TEXT("objects"), Objects))
        for (const auto &V : *Objects)
        {
            auto O = V->AsObject();
            if (O->GetStringField(TEXT("id")) != TEXT("sun"))
                continue;
            const auto &P = O->GetArrayField(TEXT("position"));
            StarLight->SetActorLocation(DistantStars::ToNative(
                FVector(P[0]->AsNumber(), P[1]->AsNumber(), P[2]->AsNumber()), Renderer->Units));
            StarLight->GetLightComponent()->SetLightColor(
                FLinearColor(FColor::FromHex(O->GetStringField(TEXT("color")))));
        }
    return true;
}
